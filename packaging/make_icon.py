"""Draw the app icon (headphones around a book, on the app's dark amber tile) as a 1024 px PNG; PyInstaller turns
it into .icns.

python packaging/make_icon.py packaging/icon.png"""
import sys

from PIL import Image, ImageDraw

SIZE = 1024
SS = 4  # drawn 4x larger, then scaled down, for smooth edges
TILE, AMBER, AMBER_DEEP = (42, 38, 32, 255), (242, 169, 59, 255), (196, 128, 36, 255)
PAGE, PAGE_LINE = (250, 236, 210, 255), (205, 190, 165, 255)
DY = -11.5  # moves the artwork up so it sits in the middle of the tile


def box(*xy):
    """Scale a 1024 px box to the big canvas, moving it by DY."""
    return [v * SS if i % 2 == 0 else (v + DY) * SS for i, v in enumerate(xy)]


def draw(path):
    big = Image.new("RGBA", (SIZE * SS, SIZE * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    margin = 100 * SS  # macOS icons leave room around the tile
    d.rounded_rectangle([margin, margin, SIZE * SS - margin, SIZE * SS - margin], radius=185 * SS, fill=TILE)
    # Headphones: the band, then the two ear cups.
    d.arc(box(262, 310, 762, 810), 180, 360, fill=AMBER, width=46 * SS)
    for x in (262, 762):
        d.rounded_rectangle(box(x - 50, 520, x + 50, 720), radius=40 * SS, fill=AMBER)
    # The book between the cups: cover, spine and three lines of text.
    d.rounded_rectangle(box(372, 430, 652, 760), radius=24 * SS, fill=PAGE)
    d.rectangle(box(372, 430, 420, 760), fill=AMBER_DEEP)
    for y in (520, 570, 620):
        d.rounded_rectangle(box(450, y, 600, y + 18), radius=9 * SS, fill=PAGE_LINE)
    big.resize((SIZE, SIZE), Image.LANCZOS).save(path)


if __name__ == "__main__":
    draw(sys.argv[1] if len(sys.argv) > 1 else "icon.png")
