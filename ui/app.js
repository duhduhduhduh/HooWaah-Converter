const $ = (s) => document.querySelector(s);
const ICON = { image: 'img/cat-image.png', audio: 'img/cat-audio.png', video: 'img/cat-video.png' };

let files = [];
let outDir = null;
let running = false;

const humanSize = (n) => {
  const u = ['B', 'KB', 'MB', 'GB'];
  let i = 0;
  while (n >= 1024 && i < u.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(i ? 1 : 0)} ${u[i]}`;
};

function add(incoming) {
  const known = new Set(files.map((f) => f.path));
  incoming.forEach((f) => {
    if (known.has(f.path)) return;
    files.push({ ...f, out: f.targets[0], status: 'idle', percent: 0, msg: '' });
  });
  render();
}

function render() {
  const has = files.length > 0;
  $('#queue').classList.toggle('hidden', !has);
  $('#controls').classList.toggle('hidden', !has);
  $('#count').textContent = files.length;

  $('#list').innerHTML = files.map((f) => `
    <li class="${f.status === 'done' ? 'ok' : f.status === 'error' ? 'err' : ''}">
      <img class="chip" src="${ICON[f.kind]}" alt="">
      <span class="meta">
        <b title="${esc(f.path)}">${esc(f.name)}</b>
        <small class="${f.status === 'error' ? 'err' : ''}">${status(f)}</small>
        ${f.status === 'working' || f.status === 'done' ? `<span class="bar"><i style="width:${f.percent}%"></i></span>` : ''}
      </span>
      <select data-id="${f.id}" ${running ? 'disabled' : ''}>
        ${f.targets.map((t) => `<option value="${t}" ${t === f.out ? 'selected' : ''}>${t.toUpperCase()}</option>`).join('')}
      </select>
      <button class="remove" data-id="${f.id}" ${running ? 'disabled' : ''} title="Hapus">&times;</button>
    </li>`).join('');

  renderBulk();
  $('#go').disabled = running;
}

function status(f) {
  if (f.status === 'error') return f.msg;
  if (f.status === 'done') return `Selesai &rarr; ${esc(f.out.toUpperCase())}`;
  if (f.status === 'working') return `Mengonversi... ${f.percent}%`;
  return `${f.ext.toUpperCase()} &middot; ${humanSize(f.size)}`;
}

function renderBulk() {
  const common = files.length
    ? files.map((f) => f.targets).reduce((a, b) => a.filter((t) => b.includes(t)))
    : [];
  const keep = $('#bulk').value;
  $('#bulk').innerHTML = '<option value="">— pilih per file —</option>'
    + common.map((t) => `<option value="${t}">${t.toUpperCase()}</option>`).join('');
  $('#bulk').value = common.includes(keep) ? keep : '';
  $('#bulk').disabled = running;
}

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

function info(text, bad) {
  const box = $('#result');
  box.classList.remove('hidden');
  box.classList.toggle('bad', !!bad);
  $('#result-text').innerHTML = text;
  $('#open').classList.toggle('hidden', bad === true);
}

/* --- events from Python --- */
window.ui = {
  on(event, data) {
    if (event === 'dropped') { add(data); return; }
    if (event === 'queued') {
      add(data.files);
      const started = new Set(data.started || []);
      data.files.forEach((d) => {
        const f = files.find((x) => x.path === d.path);
        if (!f) return;
        f.id = d.id;  // same file queued again: follow Python's new job id
        if (!data.out_ext || !f.targets.includes(data.out_ext)) return;
        f.out = data.out_ext;
        // Same file asked for again, in another format: show it as fresh work.
        f.status = started.has(d.id) ? 'working' : 'idle';
        f.percent = 0;
        f.msg = '';
      });
      if (started.size) {
        running = true;
        $('#result').classList.add('hidden');
        $('#go').classList.add('hidden');
        $('#stop').classList.remove('hidden');
      }
      render();
      return;
    }
    const f = files.find((x) => x.id === data.id);
    if (event === 'progress' && f) { f.status = 'working'; f.percent = data.percent; }
    if (event === 'done' && f) { f.status = 'done'; f.percent = 100; f.output = data.output; }
    if (event === 'failed' && f) { f.status = 'error'; f.msg = esc(data.error); }
    if (event === 'finished') {
      running = false;
      $('#stop').classList.add('hidden');
      $('#go').classList.remove('hidden');
      const failed = data.total - data.done;
      if (data.cancelled) info('Dibatalkan.', true);
      else if (failed) info(`${data.done} berhasil, ${failed} gagal.`, true);
      else info(`${data.done} file selesai dikonversi.`);
    }
    render();
  },
};

/* --- UI wiring --- */
$('#pick').addEventListener('click', async () => add(await pywebview.api.pick_files()));

$('#clear').addEventListener('click', () => { files = []; $('#result').classList.add('hidden'); render(); });

$('#list').addEventListener('change', (e) => {
  const f = files.find((x) => x.id === +e.target.dataset.id);
  if (f) f.out = e.target.value;
});

$('#list').addEventListener('click', (e) => {
  if (!e.target.classList.contains('remove')) return;
  files = files.filter((f) => f.id !== +e.target.dataset.id);
  render();
});

$('#bulk').addEventListener('change', (e) => {
  if (!e.target.value) return;
  files.forEach((f) => { if (f.targets.includes(e.target.value)) f.out = e.target.value; });
  render();
});

$('#outdir').addEventListener('click', async () => {
  const dir = await pywebview.api.pick_output_dir();
  if (dir) { outDir = dir; $('#outdir').textContent = dir; }
});

async function convert() {
  const jobs = files.filter((f) => f.status !== 'done')
    .map((f) => ({ id: f.id, path: f.path, out_ext: f.out }));
  if (!jobs.length) return info('Semua file sudah dikonversi.', true);
  jobs.forEach((j) => {
    const f = files.find((x) => x.id === j.id);
    f.status = 'working'; f.percent = 0; f.msg = '';
  });
  running = true;
  $('#result').classList.add('hidden');
  $('#go').classList.add('hidden');
  $('#stop').classList.remove('hidden');
  render();
  await pywebview.api.start(jobs, outDir);
}

$('#go').addEventListener('click', convert);

$('#stop').addEventListener('click', () => pywebview.api.cancel());

$('#open').addEventListener('click', () => {
  const target = outDir || (files.find((f) => f.output) || {}).output;
  if (target) pywebview.api.open_folder(target);
});

/* --- drag & drop: Python reads the real paths, JS only handles the visuals --- */
const zone = $('#dropzone');
['dragenter', 'dragover'].forEach((ev) => zone.addEventListener(ev, (e) => {
  e.preventDefault();
  zone.classList.add('over');
}));
['dragleave', 'drop'].forEach((ev) => zone.addEventListener(ev, () => zone.classList.remove('over')));
zone.addEventListener('drop', (e) => e.preventDefault());
document.addEventListener('dragover', (e) => e.preventDefault());
document.addEventListener('drop', (e) => e.preventDefault());

/* Python cannot reliably push into this page (see Api._emit), so we pull.
   One request in flight at a time: pywebview runs every api call on its own
   thread and marshals the reply back through the UI thread, so a setInterval
   that does not wait piles calls up until the window stops responding. */
function startBridge() {
  pywebview.api.ready();
  (async function poll() {
    try {
      const events = await pywebview.api.drain();
      events.forEach(([event, data]) => ui.on(event, data));
    } catch (err) {
      return; // window is closing
    }
    setTimeout(poll, running ? 250 : 1000);
  })();
}

if (window.pywebview && pywebview.api) startBridge();
else window.addEventListener('pywebviewready', startBridge);
