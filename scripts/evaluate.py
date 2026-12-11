"""Run the app on the downloaded test photos and measure how often it is right.

    python -I scripts/evaluate.py fruit     # 64 photos, fruit on white backgrounds
    python -I scripts/evaluate.py phone     # 160 phone photos on tables: a different dataset
    python -I scripts/evaluate.py dates

It runs the same code as the Lambda function (without Polly: we only need
the decision, not the audio) and calls the real AWS services, so it needs
your AWS credentials. Details for every photo are saved in out/.

How we count
------------
Fruit   The dataset says "fresh" or "rotten". Our app answers good / fair /
        doubtful / bad. We count good+fair as "fresh" and doubtful+bad as
        "rotten". The dangerous mistake is calling a rotten fruit fresh.

Dates   The dataset gives the real date. An answer is:
          correct    the app said that date
          not found  the app said it could not find a date (a SAFE failure)
          wrong      the app said a different date (the DANGEROUS failure)
        The photos are from 2020-2023, so we pretend today is 2021-01-01;
        otherwise every date would be "impossible" for the app.
"""

import calendar
import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / "backend" / "src"))

import app      # noqa: E402  (must come after the sys.path line)
import dates    # noqa: E402

PRETEND_TODAY = date(2021, 1, 1)
WORKERS = 3     # photos processed at the same time


def run_all(folder_name, run_one):
    folder = PROJECT / "photos" / folder_name
    labels = json.loads((folder / "labels.json").read_text())

    def safe(name):
        try:
            return run_one((folder / name).read_bytes(), labels[name])
        except Exception as error:      # one bad photo must not stop the run
            return {"outcome": "error", "truth": labels[name].get("state"), "said": None,
                    "error": f"{type(error).__name__}: {error}"}

    names = sorted(labels)
    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(safe, names))
    results = {name: result for name, result in zip(names, results)}

    out_file = PROJECT / "out" / f"eval_{folder_name}.json"
    out_file.parent.mkdir(exist_ok=True)
    out_file.write_text(json.dumps(results, indent=1, ensure_ascii=False, default=str))
    return results, out_file


# --------------------------------------------------------------------------
# Fruit
# --------------------------------------------------------------------------

def run_fruit(image_bytes, label):
    answer = app.run_check_fruit(image_bytes, "en", date.today())
    if answer["condition"] is None:
        outcome, said = "no answer", None
    else:
        said = "fresh" if answer["condition"] in ("good", "fair") else "rotten"
        outcome = "correct" if said == label["state"] else "wrong"
    return {"outcome": outcome, "truth": label["state"], "class": label["class"],
            "said": said, **answer}


def report_fruit(folder_name):
    results, out_file = run_all(folder_name, run_fruit)
    total = len(results)
    outcomes = Counter(result["outcome"] for result in results.values())
    print(f"\nFRUIT ({folder_name}): {total} photos")
    for outcome, count in outcomes.most_common():
        print(f"  {outcome:<10} {count:>3}  ({100 * count / total:.0f} %)")

    print("\n  truth -> app said        photos")
    table = Counter((r["truth"], r.get("condition") or "no answer") for r in results.values())
    for truth in ("fresh", "rotten"):
        for condition in ("good", "fair", "doubtful", "bad", "no answer"):
            if table[(truth, condition)]:
                print(f"  {truth:<6} -> {condition:<12} {table[(truth, condition)]:>3}")

    dangerous = [n for n, r in results.items() if r["truth"] == "rotten" and r["said"] == "fresh"]
    print(f"\n  DANGEROUS (rotten, but the app said good or fair): {len(dangerous)}")
    print("\n  Every photo that was not correct:")
    for name, result in results.items():
        if result["outcome"] != "correct":
            print(f"    {name:<28} {result['outcome']:<9} said={result.get('condition')} "
                  f"score={result.get('score')} inputs={result.get('inputs')} "
                  f"{result.get('error', '')}")
    print(f"\n  details: {out_file.relative_to(PROJECT)}")


# --------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------

def true_date(label):
    """The dataset's answer as (date, has_day), or None if it has no year."""
    if not label["year"] or not label["month"]:
        return None
    year = int(label["year"])
    year += 2000 if year < 100 else 0
    month_text = label["month"].strip(". ").upper()
    month = int(month_text) if month_text.isdigit() else dates.MONTHS.get(month_text)
    if month is None:
        return None
    if label["day"]:
        return date(year, month, int(label["day"])), True
    return date(year, month, calendar.monthrange(year, month)[1]), False


def run_dates(image_bytes, label):
    answer = app.run_read_date(image_bytes, "en", PRETEND_TODAY)
    truth = true_date(label)
    result = {"printed": label["text"], "truth": truth and truth[0].isoformat(), **answer}
    if truth is None:
        result["outcome"] = "no year printed"
    elif answer["date"] is None:
        result["outcome"] = "not found"
    else:
        said = date.fromisoformat(answer["date"])
        same = said == truth[0] if truth[1] else (said.year, said.month) == (truth[0].year, truth[0].month)
        result["outcome"] = "correct" if same else "wrong"
    return result


def report_dates():
    results, out_file = run_all("dataset_dates", run_dates)
    total = len(results)
    outcomes = Counter(result["outcome"] for result in results.values())
    print(f"\nDATES: {total} photos (pretending today is {PRETEND_TODAY})")
    for outcome, count in outcomes.most_common():
        print(f"  {outcome:<16} {count:>3}  ({100 * count / total:.0f} %)")

    print("\n  found by     correct  wrong")
    for source in ("text", "vision"):
        correct = sum(r["outcome"] == "correct" and r.get("source") == source for r in results.values())
        wrong = sum(r["outcome"] == "wrong" and r.get("source") == source for r in results.values())
        print(f"  {source:<12} {correct:>7}  {wrong:>5}")

    warned = Counter((r["outcome"], bool(r.get("certain"))) for r in results.values()
                     if r["outcome"] in ("correct", "wrong"))
    print('\n  The app adds "I am not completely sure" when it is not certain:')
    print(f"  correct answers: {warned[('correct', True)]} certain, "
          f"{warned[('correct', False)]} with the warning")
    print(f"  wrong answers:   {warned[('wrong', True)]} certain (DANGEROUS), "
          f"{warned[('wrong', False)]} with the warning")

    print("\n  Every photo that was not correct:")
    for name, result in results.items():
        if result["outcome"] != "correct":
            print(f"    {name}  {result['outcome']:<15} printed={result.get('printed')!r} "
                  f"said={result.get('date')} via={result.get('source')} certain={result.get('certain')} "
                  f"read={result.get('read_text')} {result.get('error', '')}")
    print(f"\n  details: {out_file.relative_to(PROJECT)}")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    if which == "fruit":
        report_fruit("dataset_fruit")
    elif which == "phone":
        report_fruit("dataset_phone")
    elif which == "dates":
        report_dates()
    else:
        print(__doc__)
