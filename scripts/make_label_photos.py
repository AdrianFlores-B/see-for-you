"""Create simple fake product labels in photos/ to try the "read_date" command.

    python scripts/make_label_photos.py

These are clean, flat images: the EASY case. Real photos of real products
(curved, shiny, small print) are the real test.
"""

from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

PHOTOS = Path(__file__).resolve().parent.parent / "photos"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"

MONTHS_ES = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]


def cad(day):
    """Format a date the way Mexican packages do: 15 ENE 27."""
    return f"{day.day:02d} {MONTHS_ES[day.month - 1]} {day:%y}"


def make(name, lines):
    image = Image.new("RGB", (1000, 140 + 90 * len(lines)), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT, 54)
    for index, line in enumerate(lines):
        draw.text((60, 70 + 90 * index), line, fill="black", font=font)
    PHOTOS.mkdir(exist_ok=True)
    image.save(PHOTOS / name, quality=90)
    print(f"created photos/{name}: {lines}")


today = date.today()
make("label_cad.jpg", ["YOGUR NATURAL 1 kg", "LOTE 4521",
                       f"ELAB {cad(today - timedelta(days=20))}",
                       f"CAD {cad(today + timedelta(days=8))}"])
make("label_best_before.jpg", ["CHOCOLATE COOKIES", "BEST BEFORE 03/2027"])
make("label_expired.jpg", ["LECHE ENTERA 1 L",
                           f"CAD {today - timedelta(days=6):%d/%m/%Y}"])
make("label_no_date.jpg", ["AGUA NATURAL", "600 ml"])
# A format our rules do not know (year first, month name): tests the vision fallback.
make("label_year_first.jpg", ["GRANOLA 400 g", "EXP 2027 JAN 15"])
