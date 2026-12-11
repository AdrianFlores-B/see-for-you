"""Step 1 of training: turn two public datasets into one clean training set.

    python -I training/prepare_data.py ~/datasets/fresh_rotten/dataset ~/datasets/fruit16k/all ~/datasets/prepared

Dataset 1: "Densu341/Fresh-rotten-fruit" (Hugging Face), 30,357 photos, mostly
fruit on a white background. It is full of copies: each original photo also
appears rotated, flipped, shifted or with noise added. If one copy is used for
training and another for checking the model, the model is checked on photos it
has practically seen. That is called data leakage, and it makes a model look
better than it is. So:

1. Every photo gets a GROUP: the name of its original photo. Copies share it.
2. The ready-made copies are dropped (training makes its own, see train.py).
3. A whole group goes to training or to validation, never to both.
4. The groups of the app's own 64 test photos are left out completely.

Dataset 2: "marwan3637/fruit-16k-fresh-spoiled" (Hugging Face), 16,000 phone
photos of fruit on tables and notebooks: much closer to what our users take.
The last 100 photos of every class are never touched here: they are the
independent test (see test_model.py).

Result: <output>/train/{fresh,rotten}/*.jpg and <output>/val/{fresh,rotten}/*.jpg
"""

import hashlib
import re
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

TEST_PHOTOS = Path(__file__).resolve().parent.parent / "photos" / "dataset_fruit"
SIZE = 256                     # pixels on the long side; training crops 224 from it
VALIDATION_SHARE = 10          # percent of the groups

COPY_MARK = re.compile(r"^(rotated_by_\d+_|translation_|saltandpepper_|vertical_flip_)")
GENERATED_MARK = re.compile(r"\.(jpe?g|png)_\d+_\d+$", re.IGNORECASE)   # "photo.jpg_0_4775"


def describe(path):
    """Return (state, group, is_copy) for a path like rottenbanana/rotated_by_15_Screen Shot.png."""
    state = "rotten" if path.parent.name.startswith("rotten") else "fresh"
    name = path.stem
    is_copy = bool(COPY_MARK.match(name))
    original = GENERATED_MARK.sub("", COPY_MARK.sub("", name))
    return state, f"{state}/{original}", is_copy


def open_photo(path):
    """Open a photo as RGB. Transparent areas become white, like in the dataset viewer."""
    photo = Image.open(path)
    if photo.mode != "RGB":
        photo = photo.convert("RGBA")
        white = Image.new("RGBA", photo.size, "white")
        photo = Image.alpha_composite(white, photo).convert("RGB")
    return photo


def fingerprint(photo):
    """64 numbers that describe a photo roughly. The same photo saved twice gives nearly the same numbers."""
    return np.asarray(photo.convert("L").resize((8, 8)), dtype=np.float32).ravel()


def process(job):
    """Fingerprint one photo and, unless it is a ready-made copy, save a small version of it."""
    path, small_path, is_copy = job
    try:
        photo = open_photo(path)
    except OSError:
        return None                                   # a broken file: skip it
    print_of_photo = fingerprint(photo)
    if not is_copy:
        photo.thumbnail((SIZE, SIZE))
        photo.save(small_path, quality=90)
    return print_of_photo


def groups_of_test_photos(prints, groups):
    """Find which dataset photo each of the app's test photos is, and return their groups."""
    all_prints = np.stack(prints)
    found = set()
    for path in sorted(TEST_PHOTOS.glob("*.jpg")):
        distances = np.abs(all_prints - fingerprint(open_photo(path))).mean(axis=1)
        nearest = int(distances.argmin())
        if distances[nearest] < 6:                    # same photo, saved in another format
            found.add(groups[nearest])
        else:
            print(f"  no match in the dataset for {path.name} (closest differs by {distances[nearest]:.0f})")
    return found


def prepare_first_dataset(source, output):
    work = output / "work"
    work.mkdir(parents=True)        # stops here if the output folder is not new

    paths = sorted(p for p in source.rglob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
    described = [describe(path) for path in paths]
    jobs = [(path, work / f"{number}.jpg", is_copy)
            for number, (path, (_, _, is_copy)) in enumerate(zip(paths, described))]
    with ProcessPoolExecutor() as pool:
        prints = list(pool.map(process, jobs, chunksize=64))

    readable = [number for number, print_of_photo in enumerate(prints) if print_of_photo is not None]
    test_groups = groups_of_test_photos([prints[n] for n in readable], [described[n][1] for n in readable])

    counts = {}
    for number in readable:
        state, group, is_copy = described[number]
        if is_copy:
            continue
        small_path = work / f"{number}.jpg"
        if group in test_groups:
            split = "left out (app test photos)"
            small_path.unlink()
        else:
            # The same group always gets the same number, so the split never changes between runs.
            lottery = int(hashlib.md5(group.encode()).hexdigest(), 16) % 100
            split = "val" if lottery < VALIDATION_SHARE else "train"
            folder = output / split / state
            folder.mkdir(parents=True, exist_ok=True)
            small_path.rename(folder / small_path.name)
        counts[split, state] = counts.get((split, state), 0) + 1
    work.rmdir()

    print(f"{len(paths)} photos in the dataset, {sum(d[2] for d in described)} of them ready-made copies")
    print(f"{len(test_groups)} groups belong to the app's test photos")
    for (split, state), count in sorted(counts.items()):
        print(f"  {split:<28} {state:<7} {count}")


def add_second_dataset(source, output):
    """Copy FRUIT-16K. Its photos are numbered 1 to 1000 in each class.

    Neighbouring numbers are often the same fruit seen from another side, so
    the split is by blocks of numbers, not at random:
    1-800 training, 801-900 validation, 901-1000 left for the independent test.
    """
    counts = {}
    for path in sorted(source.glob("*/*.jpg")):
        number = int(path.stem)
        if number > 900:
            continue
        split = "train" if number <= 800 else "val"
        state = "rotten" if path.parent.name.startswith("S_") else "fresh"      # S_ = spoiled
        shutil.copy(path, output / split / state / f"{path.parent.name}_{path.name}")
        counts[split, state] = counts.get((split, state), 0) + 1
    print("second dataset (phone photos):")
    for (split, state), count in sorted(counts.items()):
        print(f"  {split:<28} {state:<7} {count}")


if __name__ == "__main__":
    first, second, output = (Path(argument).expanduser() for argument in sys.argv[1:4])
    prepare_first_dataset(first, output)
    add_second_dataset(second, output)
