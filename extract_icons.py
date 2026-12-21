"""Build ui/img/ from the artwork in Assets/.

The page is inlined into one HTML string at runtime (see app.py page_html), and
WebView2 stops loading it reliably once that string gets large, so every image
is exported at roughly twice its on-screen size and no bigger.

Run: python extract_icons.py
"""

import os

from PIL import Image

BASE = os.path.dirname(os.path.abspath(__file__))
SHEET = os.path.join(BASE, "Assets", "ChatGPT Image Dec 15, 2026, 06_17_14 PM-1.png")
OUT = os.path.join(BASE, "ui", "img")

# Rough search boxes on the sheet (left, top, right, bottom); the exact icon
# edges are found inside each box, so these only have to be in the ballpark.
BOXES = {
    "cat-image": (20, 955, 100, 1035),
    "cat-audio": (104, 955, 184, 1035),
    "cat-video": (180, 955, 260, 1035),
    "feat-fast": (295, 968, 341, 1012),
    "feat-batch": (397, 968, 448, 1012),
    "feat-offline": (499, 968, 541, 1012),
}
# name -> (source file, width in px). Height follows the aspect ratio.
ART = {
    "mascot": ("ChatGPT Image Dec 15, 2026, 06_17_15 PM-2.png", 220),
    "wordmark": ("ChatGPT Image Dec 15, 2026, 06_17_16 PM-3.png", 300),
    "icon": ("ChatGPT Image Dec 15, 2026, 06_17_17 PM-4.png", 256),
}
CAT_SIZE = 96
FEAT_SIZE = 64


def tight_box(img, box, threshold=18):
    """Shrink `box` to the icon inside it, ignoring the near-white backdrop."""
    region = img.crop(box).convert("RGB")
    w, h = region.size
    px = region.load()
    left, top, right, bottom = w, h, 0, 0
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if 255 - min(r, g, b) > threshold:
                left, top = min(left, x), min(top, y)
                right, bottom = max(right, x), max(bottom, y)
    if right <= left or bottom <= top:
        raise ValueError(f"no icon found in {box}")
    return box[0] + left, box[1] + top, box[0] + right + 1, box[1] + bottom + 1


def square(box):
    """Grow the shorter side so the icon is not squashed when resized."""
    left, top, right, bottom = box
    w, h = right - left, bottom - top
    side = max(w, h)
    cx, cy = (left + right) / 2, (top + bottom) / 2
    return tuple(round(v) for v in
                 (cx - side / 2, cy - side / 2, cx + side / 2, cy + side / 2))


def save(img, name):
    path = os.path.join(OUT, name + ".png")
    img.save(path, optimize=True)
    print(f"{name}.png  {img.size[0]}x{img.size[1]}  {os.path.getsize(path) // 1024} KB")


def main():
    os.makedirs(OUT, exist_ok=True)
    sheet = Image.open(SHEET)
    for name, box in BOXES.items():
        size = CAT_SIZE if name.startswith("cat-") else FEAT_SIZE
        crop = sheet.crop(square(tight_box(sheet, box)))
        save(crop.resize((size, size), Image.LANCZOS), name)

    for name, (src, width) in ART.items():
        img = Image.open(os.path.join(BASE, "Assets", src))
        height = round(img.size[1] * width / img.size[0])
        save(img.resize((width, height), Image.LANCZOS), name)

    # Window and taskbar icon: Windows picks the size it needs out of the file.
    icon = Image.open(os.path.join(BASE, "Assets", ART["icon"][0])).convert("RGBA")
    ico = os.path.join(OUT, "hoowaah.ico")
    # No 256px entry: Pillow stores that one PNG-compressed, and System.Drawing
    # (which WinForms uses for the window icon) refuses such files.
    icon.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64)])
    print(f"hoowaah.ico  {os.path.getsize(ico) // 1024} KB")


if __name__ == "__main__":
    main()
