"""Download a small sample of three public datasets to test the app.

    python -I scripts/fetch_test_images.py

Fruit and vegetables (photos/dataset_fruit/)
    Hugging Face dataset "Densu341/Fresh-rotten-fruit": 30,357 photos in
    22 classes such as "freshbanana" and "rottenbanana". We take 4 photos
    from each of 16 classes = 64 photos (32 fresh, 32 rotten).

Phone photos of fruit (photos/dataset_phone/)
    Hugging Face dataset "marwan3637/fruit-16k-fresh-spoiled": 16,000 phone
    photos of fruit on tables and notebooks. We take 10 photos from each of
    16 classes = 160 photos (80 fresh, 80 spoiled).

Expiration dates (photos/dataset_dates/)
    Hugging Face dataset "dimun/ExpirationDate", the "Products-Real" set from
    Seker & Ahn (2022), "A generalized framework for recognition of
    expiration dates on product packages". Real product photos; every
    expiration date is transcribed by hand. We take 60 of the 665 photos
    in the evaluation set.

The date photos live inside a 630 MB zip file. Instead of downloading all of
it, `HttpFile` reads only the parts of the zip we need, using HTTP "Range"
requests (about 30 MB in total).

Each folder gets a labels.json file with the correct answer for every photo.
"""

import io
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

PHOTOS = Path(__file__).resolve().parent.parent / "photos"
HEADERS = {"User-Agent": "python-urllib"}

FRUIT_DATASET = "Densu341/Fresh-rotten-fruit"
FRUIT_KINDS = ["apples", "banana", "oranges", "tomato", "capsicum", "cucumber", "potato", "okra"]
PER_CLASS = 4
BATCH = 100   # rows per request (the API's maximum)

PHONE_ZIP = "https://huggingface.co/datasets/marwan3637/fruit-16k-fresh-spoiled/resolve/main/FRUIT-16K.zip"
PHONE_KINDS = ["Banana", "Lemon", "Lulo", "Mango", "Orange", "Strawberry", "Tamarillo", "Tomato"]

DATES_ZIP ="https://huggingface.co/datasets/dimun/ExpirationDate/resolve/main/Products-Real.zip"
DATES_COUNT = 60


def open_url(url, **headers):
    """Open a URL. If the server says "too many requests" (429), wait and retry."""
    request = urllib.request.Request(url, headers={**HEADERS, **headers})
    for attempt in range(6):
        try:
            return urllib.request.urlopen(request, timeout=120)
        except urllib.error.HTTPError as error:
            if error.code != 429 or attempt == 5:
                raise
            wait = int(error.headers.get("Retry-After") or 20 * (attempt + 1))
            print(f"  server busy, waiting {wait} s...")
            time.sleep(wait)


# --------------------------------------------------------------------------
# Fruit
# --------------------------------------------------------------------------

def server(endpoint, **params):
    """Call the Hugging Face dataset viewer API and return its JSON."""
    query = urllib.parse.urlencode({"dataset": FRUIT_DATASET, **params})
    with open_url(f"https://datasets-server.huggingface.co/{endpoint}?{query}") as response:
        return json.load(response)


def fetch_fruit():
    folder = PHOTOS / "dataset_fruit"
    folder.mkdir(parents=True, exist_ok=True)

    names = server("info")["dataset_info"]["default"]["features"]["label"]["names"]
    statistics = server("statistics", config="default", split="train")["statistics"]
    counts = next(column["column_statistics"]["frequencies"]
                  for column in statistics if column["column_name"] == "label")

    # The rows are stored class after class, so each class is a block of rows.
    first_row, position = {}, 0
    for name in names:
        first_row[name] = position
        position += counts[name]

    labels = {}
    for state in ("fresh", "rotten"):
        for kind in FRUIT_KINDS:
            class_name = state + kind
            # One request returns 100 rows from the middle of the class;
            # we keep 4 of them, evenly spread (fewer requests = no rate limit).
            start = first_row[class_name] + (counts[class_name] - BATCH) // 2
            rows = server("rows", config="default", split="train",
                          offset=start, length=BATCH)["rows"]
            for index in range(PER_CLASS):
                picked = rows[index * (BATCH - 1) // (PER_CLASS - 1)]
                row = picked["row"]
                true_class = names[row["label"]]          # trust the row, not our arithmetic
                file_name = f"{true_class}_{picked['row_idx']}.jpg"
                with open_url(row["image"]["src"]) as response:
                    (folder / file_name).write_bytes(response.read())
                labels[file_name] = {
                    "class": true_class,
                    "state": "fresh" if true_class.startswith("fresh") else "rotten",
                }
                print(f"fruit {len(labels):>2}: {file_name}")

    (folder / "labels.json").write_text(json.dumps(labels, indent=1))


# --------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------

class HttpFile(io.RawIOBase):
    """A file on a web server that can be read at any position.

    `zipfile` only needs the index at the end of a zip plus the files we ask
    for, so with this class we never download the whole archive.
    """

    BLOCK = 1 << 20  # download in 1 MB pieces

    def __init__(self, url):
        with open_url(url, Range="bytes=0-0") as response:
            self.url = response.geturl()   # the address after redirects
            self.size = int(response.headers["Content-Range"].split("/")[1])
        self.position = 0
        self.blocks = {}

    def seekable(self):
        return True

    def readable(self):
        return True

    def tell(self):
        return self.position

    def seek(self, offset, whence=0):
        start = {0: 0, 1: self.position, 2: self.size}[whence]
        self.position = start + offset
        return self.position

    def _block(self, number):
        if number not in self.blocks:
            first = number * self.BLOCK
            last = min(first + self.BLOCK, self.size) - 1
            with open_url(self.url, Range=f"bytes={first}-{last}") as response:
                self.blocks[number] = response.read()
        return self.blocks[number]

    def read(self, size=-1):
        if size < 0:
            size = self.size - self.position
        data = bytearray()
        while size > 0 and self.position < self.size:
            number, start = divmod(self.position, self.BLOCK)
            piece = self._block(number)[start:start + size]
            data += piece
            self.position += len(piece)
            size -= len(piece)
        return bytes(data)

    def readinto(self, buffer):
        data = self.read(len(buffer))
        buffer[:len(data)] = data
        return len(data)


def fetch_dates():
    folder = PHOTOS / "dataset_dates"
    folder.mkdir(parents=True, exist_ok=True)

    archive = zipfile.ZipFile(HttpFile(DATES_ZIP))
    annotations = json.loads(archive.read("Products-Real/evaluation/annotations.json"))

    file_names = sorted(annotations)
    step = len(file_names) // DATES_COUNT
    labels = {}
    for file_name in file_names[::step][:DATES_COUNT]:
        # Take the name only from our own list, never a path from the zip.
        data = archive.read(f"Products-Real/evaluation/images/{file_name}")
        (folder / file_name).write_bytes(data)

        expiration = next(item for item in annotations[file_name]["ann"] if item["cls"] == "exp")
        parts = {part["cls"]: part["transcription"] for part in expiration.get("dmy_ann", [])}
        labels[file_name] = {
            "text": expiration.get("transcription"),      # exactly as printed
            "day": parts.get("day"),
            "month": parts.get("month"),
            "year": parts.get("year"),
        }
        print(f"date {len(labels):>2}: {file_name}  {labels[file_name]['text']}")

    (folder / "labels.json").write_text(json.dumps(labels, indent=1, ensure_ascii=False))


def fetch_phone():
    """160 phone photos of fruit on tables: 10 from each of the 16 classes.

    They come from the last 100 photos of every class, the part that
    training/prepare_data.py never uses, so the trained network has not
    seen them.
    """
    folder = PHOTOS / "dataset_phone"
    folder.mkdir(parents=True, exist_ok=True)

    archive = zipfile.ZipFile(HttpFile(PHONE_ZIP))
    labels = {}
    for state, letter in (("fresh", "F"), ("rotten", "S")):       # S = spoiled
        for kind in PHONE_KINDS:
            for number in range(905, 1000, 10):                   # 905, 915, ... 995
                file_name = f"{letter}_{kind}_{number}.jpg"
                data = archive.read(f"FRUIT-16K/{letter}_{kind}/{number}.jpg")
                (folder / file_name).write_bytes(data)
                labels[file_name] = {"class": f"{letter}_{kind}", "state": state}
        print(f"phone: {len(labels)} photos")

    (folder / "labels.json").write_text(json.dumps(labels, indent=1))


if __name__ == "__main__":
    fetch_fruit()
    fetch_phone()
    fetch_dates()
