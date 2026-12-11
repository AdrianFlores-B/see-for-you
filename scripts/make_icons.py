"""Draw the app icons used when VeoPorTi is installed on a phone or computer.

    python scripts/make_icons.py

The icon is the app's logo: an amber eye with a dark pupil on the app's dark
background. The files go to frontend/public/, which Vite copies to the website.
"""

from pathlib import Path

from PIL import Image, ImageDraw

PUBLIC = Path(__file__).resolve().parent.parent / "frontend" / "public"
DARK = (11, 16, 32)       # --bg in styles.css
AMBER = (255, 197, 61)


def draw_icon(size, eye=0.40):
    """`eye` is the radius of the amber circle, as a fraction of the size."""
    big = size * 4                                   # draw 4x larger, then shrink:
    image = Image.new("RGB", (big, big), DARK)       # that smooths the edges
    draw = ImageDraw.Draw(image)
    centre = big / 2
    for radius, colour in ((eye * big, AMBER), (eye * big * 0.43, DARK)):
        draw.ellipse((centre - radius, centre - radius, centre + radius, centre + radius), fill=colour)
    return image.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    PUBLIC.mkdir(exist_ok=True)
    draw_icon(192).save(PUBLIC / "icon-192.png")
    draw_icon(512).save(PUBLIC / "icon-512.png")
    draw_icon(180).save(PUBLIC / "apple-touch-icon.png")
    # "Maskable": Android may crop the icon to a circle or a rounded square,
    # so the drawing stays inside the central 80 %.
    draw_icon(512, eye=0.30).save(PUBLIC / "icon-maskable-512.png")
    print("Icons written to", PUBLIC)
