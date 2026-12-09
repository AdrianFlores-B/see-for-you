"""Command 1 - "What is this?"

This file contains only PURE LOGIC: it receives the labels that Amazon
Rekognition found and decides what the app should say. It does not call AWS,
so it can be unit-tested without an internet connection or credentials.

The problem it solves
---------------------
For a photo of a banana held in a hand, Rekognition returns something like:

    Banana 99%, Food 99%, Fruit 99%, Plant 99%, Produce 99%,
    Person 97%, Hand 95%, Finger 93%

A blind user wants to hear "banana", not "food", "plant" or "finger".
So we:
  1. ignore labels that describe the person holding the object,
  2. keep the most SPECIFIC labels (Banana) and drop their generic
     parents (Food, Fruit, Plant, Produce),
  3. sort what is left by confidence.
"""

# Labels about the person holding the object. The user already knows they
# have a hand, so these are noise.
IGNORED_NAMES = {
    "Person", "Human", "Adult", "Male", "Female", "Man", "Woman", "Boy",
    "Girl", "Child", "Baby", "Teen", "Face", "Head", "Hand", "Finger",
    "Thumb", "Nail", "Arm", "Wrist", "Skin", "Body Part", "Neck",
    "Photography", "Portrait", "Selfie",
}

# Rekognition groups every label into categories. These ones never describe
# "the object in front of me".
IGNORED_CATEGORIES = {
    "Person Description",
    "Actions",
    "Expressions and Emotions",
    "Profession and Role",
    "Colors and Visual Composition",
    "Patterns and Shapes",
}

# Confidence thresholds (in %) that choose how sure the sentence sounds.
# NOTE: these are "crisp" (hard) limits: 89.9 and 90.1 are treated very
# differently. On Day 2 we replace this kind of rule with fuzzy logic.
SURE = 90.0
FAIRLY_SURE = 75.0
MIN_ALTERNATIVE = 60.0


def pick_labels(labels, limit=3):
    """Return the most useful labels, best first.

    `labels` is a list of dicts: {"name", "confidence", "parents", "categories"}.
    """
    # Step 1: remove labels about the person.
    candidates = [
        label for label in labels
        if label["name"] not in IGNORED_NAMES
        and not (set(label.get("categories", [])) & IGNORED_CATEGORIES)
    ]

    # Step 2: remove generic labels. If "Fruit" is a parent of "Banana" and
    # both are present, "Banana" already says everything "Fruit" says.
    parent_names = set()
    for label in candidates:
        parent_names.update(label.get("parents", []))
    specific = [label for label in candidates if label["name"] not in parent_names]

    # Step 3: highest confidence first.
    specific.sort(key=lambda label: label["confidence"], reverse=True)
    return specific[:limit]


def _with_article(name):
    """'banana' -> 'a banana', 'apple' -> 'an apple'."""
    word = name.lower()
    article = "an" if word[0] in "aeiou" else "a"
    return f"{article} {word}"


def build_sentence(picked):
    """Turn the picked labels into one short English sentence to be spoken.

    We always write the sentence in English first. If the user wants Spanish,
    the whole sentence is translated later (translating a full sentence gives
    better results than translating single words: "can" alone could become
    "poder" instead of "lata").
    """
    if not picked:
        return (
            "I could not recognize anything. "
            "Try moving the object closer to the camera, with more light."
        )

    best = picked[0]
    thing = _with_article(best["name"])

    if best["confidence"] >= SURE:
        sentence = f"This is {thing}."
    elif best["confidence"] >= FAIRLY_SURE:
        sentence = f"I think this is {thing}."
    else:
        sentence = f"I am not sure, but this might be {thing}."

    alternatives = [
        _with_article(label["name"])
        for label in picked[1:]
        if label["confidence"] >= MIN_ALTERNATIVE
    ]
    if alternatives:
        sentence += " It could also be " + " or ".join(alternatives) + "."

    return sentence
