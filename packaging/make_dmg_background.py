"""Draw the .dmg window's background: an arrow from the app to Applications with "Drag Audiobook Maker to
Applications" above it and, along the bottom, how to open it the first time (macOS blocks unsigned apps). Writes
background.png and background@2x.png into a folder; build_mac.sh joins them into one .tiff
so the picture is sharp on Retina screens. The icon spots match packaging/dmg_layout.applescript.

python packaging/make_dmg_background.py <folder>"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 540, 360  # the window, in points: small, like most Mac installers
ROW_Y = 165  # the app and Applications icons' centres are at x 135 and 405 on this line (128 point icons)
FIRST_TIME = "First time: if macOS blocks it, go to System Settings > Privacy & Security > Open Anyway."
# Light, because Finder writes the icons' names in dark text on a picture; the arrow is the app's amber, deepened.
BG, TEXT, TEXT2, ARROW = (246, 242, 235), (58, 53, 48), (120, 112, 103), (214, 138, 30)
FONT = "/System/Library/Fonts/Helvetica.ttc"


def font(size):
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:  # not on a Mac: Pillow's own font
        return ImageFont.load_default(size)


def draw(scale):
    img = Image.new("RGB", (WIDTH * scale, HEIGHT * scale), BG)
    d = ImageDraw.Draw(img)
    s = lambda v: round(v * scale)  # noqa: E731  points to pixels
    d.text((s(WIDTH / 2), s(50)), "Drag Audiobook Maker to Applications", fill=TEXT, font=font(s(18)), anchor="mm")
    d.text((s(WIDTH / 2), s(HEIGHT - 28)), FIRST_TIME, fill=TEXT2, font=font(s(11)), anchor="mm")
    left, right, half = 218, 322, 9  # the shaft runs between the icons; half is half the shaft's thickness
    d.rectangle([s(left), s(ROW_Y - half / 2), s(right - 22), s(ROW_Y + half / 2)], fill=ARROW)
    d.polygon([(s(right - 30), s(ROW_Y - half * 2)), (s(right), s(ROW_Y)), (s(right - 30), s(ROW_Y + half * 2))],
              fill=ARROW)
    return img


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
    out.mkdir(parents=True, exist_ok=True)
    draw(1).save(out / "background.png", dpi=(72, 72))
    draw(2).save(out / "background@2x.png", dpi=(144, 144))
