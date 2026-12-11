"""Step 3 of training: check the trained network on photos it has never seen.

    python -I training/test_model.py FOLDER [FOLDER...]

Each FOLDER holds photos of one kind; its name says the truth: it starts
with "rotten" or "S_" (spoiled) for rotten produce, anything else is fresh.
The photos go through backend/src/freshness.py, exactly as in the app.

The honest test is a DIFFERENT dataset from the one used for training
(for example "FRUIT-16K"): other fruit, other cameras, other backgrounds.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend" / "src"))

import freshness   # noqa: E402


def main(folders):
    totals = {"right": 0, "photos": 0, "rotten missed": 0, "false alarms": 0}
    for folder in map(Path, folders):
        rotten = folder.name.startswith(("rotten", "S_"))
        photos = sorted(p for p in folder.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png"))
        said_rotten = sum(freshness.rotten_percent(photo.read_bytes()) > 50 for photo in photos)
        right = said_rotten if rotten else len(photos) - said_rotten
        print(f"{folder.name:<18} {right:>4} of {len(photos)} right")
        totals["right"] += right
        totals["photos"] += len(photos)
        totals["rotten missed" if rotten else "false alarms"] += len(photos) - right
    print(f"TOTAL {totals['right']} of {totals['photos']} right ({totals['right'] / totals['photos']:.1%}), "
          f"{totals['rotten missed']} rotten missed, {totals['false alarms']} false alarms")


if __name__ == "__main__":
    main(sys.argv[1:])
