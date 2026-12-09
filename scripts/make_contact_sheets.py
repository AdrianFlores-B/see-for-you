"""Put the downloaded test photos on a few big pages, to check them by eye.

    python -I scripts/make_contact_sheets.py

The pages are saved in out/sheets/. Under each photo is its correct answer.
"""

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

PROJECT = Path(__file__).resolve().parent.parent
SHEETS = PROJECT / "out" / "sheets"
FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", 15)
CAPTION = 22  # height of the text line under each photo


def make_sheet(files, captions, out_file, columns, cell):
    rows = -(-len(files) // columns)  # round up
    page = Image.new("RGB", (columns * cell, rows * (cell + CAPTION)), "white")
    draw = ImageDraw.Draw(page)
    for index, (file, caption) in enumerate(zip(files, captions)):
        photo = ImageOps.exif_transpose(Image.open(file)).convert("RGB")
        photo.thumbnail((cell - 6, cell - 6))
        x = (index % columns) * cell
        y = (index // columns) * (cell + CAPTION)
        page.paste(photo, (x + (cell - photo.width) // 2, y + (cell - photo.height) // 2))
        draw.text((x + 4, y + cell + 2), caption, fill="black", font=FONT)
    page.save(out_file, quality=85)
    print(f"created {out_file.relative_to(PROJECT)}")


def sheets_for(folder_name, caption_of, per_page, columns, cell):
    folder = PROJECT / "photos" / folder_name
    labels = json.loads((folder / "labels.json").read_text())
    names = sorted(labels)
    for page_number, start in enumerate(range(0, len(names), per_page), 1):
        part = names[start:start + per_page]
        make_sheet([folder / name for name in part],
                   [caption_of(name, labels[name]) for name in part],
                   SHEETS / f"{folder_name}_{page_number}.jpg", columns, cell)


if __name__ == "__main__":
    SHEETS.mkdir(parents=True, exist_ok=True)
    sheets_for("dataset_fruit", lambda name, label: label["class"],
               per_page=32, columns=8, cell=190)
    sheets_for("dataset_dates", lambda name, label: f"{name[5:10]} {label['text']}",
               per_page=15, columns=5, cell=300)
