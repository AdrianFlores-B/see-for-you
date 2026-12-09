"""Command 3 - "Is this fruit good?"

PURE LOGIC (no AWS calls). This file defines the fuzzy system that judges a
fruit or vegetable, and builds the sentence the app says.

Who does what
-------------
  Rekognition   finds WHERE the fruit is in the photo (a bounding box).
  pixels.py     MEASURES how much of that area is dark or brown (our own
                image processing).
  Bedrock       a vision model DESCRIBES the fruit: ripeness (0 to 10) and a
                checklist (wrinkles, spots, dark patches, soft areas).
  this file     turns the checklist into a damage score (0 to 10), then the
                fuzzy system COMBINES ripeness, damage and dark area into
                one condition score, using rules a person can read.

Why fuzzy logic? Because freshness has no sharp limits. A banana is not
"ripe" at 5.9 and "overripe" at 6.1: it is a bit of both. And our inputs are
imprecise estimates, which fuzzy rules tolerate well.
"""

import json
import re

from fuzzy import Rule, System, Variable, trapezoid, triangle

# --------------------------------------------------------------------------
# The fuzzy system
# --------------------------------------------------------------------------

# Input 1 - ripeness, estimated by the vision model.
# 0 = very unripe (green, hard) ... 5 = perfectly ripe ... 10 = far past ripe.
RIPENESS = Variable("ripeness", 0, 10, {
    "unripe":   trapezoid(0, 0, 2, 4.5),
    "ripe":     trapezoid(3, 4.5, 5.5, 7),
    "overripe": trapezoid(6, 8, 10, 10),
})

# Input 2 - damage, computed by `damage_from` from what the vision model saw.
# 0 = flawless ... 3 = a few small spots ... 6 = big bruises ... 10 = rotten.
DAMAGE = Variable("damage", 0, 10, {
    "low":      trapezoid(0, 0, 1.5, 4),
    "moderate": triangle(2.5, 5, 7.5),
    "severe":   trapezoid(6, 8, 10, 10),
})

# Input 3 - dark area, MEASURED by our own code: the percentage of the fruit
# that is dark or brown. Not used for fruit that is naturally dark (avocado).
DARK_AREA = Variable("dark_area", 0, 100, {
    "small":  trapezoid(0, 0, 5, 15),
    "medium": triangle(10, 25, 45),
    "large":  trapezoid(35, 55, 100, 100),
})

# Output - condition, 0 (spoiled) to 100 (perfect).
CONDITION = Variable("condition", 0, 100, {
    "bad":      trapezoid(0, 0, 10, 30),
    "doubtful": triangle(20, 40, 60),
    "fair":     triangle(45, 62.5, 80),
    "good":     trapezoid(70, 90, 100, 100),
})

RULES = [
    # What the vision model saw.
    Rule({"ripeness": "ripe",     "damage": "low"},      "good"),
    Rule({"ripeness": "unripe",   "damage": "low"},      "good"),
    Rule({"ripeness": "overripe", "damage": "low"},      "fair"),
    # Moderate damage is "doubtful", not "fair". In a test with 64 photos,
    # "fair" here called 4 rotten items acceptable. "Doubtful" asks the user
    # to check by smell and touch: a false alarm costs little, a missed
    # rotten fruit costs a lot.
    Rule({"damage": "moderate"},                         "doubtful"),
    Rule({"damage": "severe"},                           "bad"),
    # What our own measurement says. It can confirm the model...
    Rule({"dark_area": "small",  "damage": "low"},        "good"),
    # ...or contradict it: a visible dark area pulls the score down even when
    # the model was optimistic.
    Rule({"dark_area": "medium"},                         "fair"),
    Rule({"dark_area": "medium", "ripeness": "overripe"}, "doubtful"),
    Rule({"dark_area": "large"},                          "doubtful"),
]

SYSTEM = System([RIPENESS, DAMAGE, DARK_AREA], CONDITION, RULES)


def judge(ripeness, damage, dark_area=None, mold=False):
    """Run the fuzzy system and return the verdict.

    Returns {"score", "condition", "ripeness_term", "rules"}.
    """
    result = SYSTEM.infer({"ripeness": ripeness, "damage": damage, "dark_area": dark_area})
    score = result["score"]
    if score is None:        # no rule fired (cannot happen with these rules)
        score = 50.0
    condition = CONDITION.best_term(score)

    # SAFETY INTERLOCK (a crisp rule on top of the fuzzy system): visible
    # mold always means "do not eat", whatever the score says. Fuzzy logic
    # handles the grey areas; a hazard must never be averaged away.
    if mold:
        score, condition = min(score, 5.0), "bad"

    return {
        "score": round(score, 1),
        "condition": condition,
        "ripeness_term": RIPENESS.best_term(ripeness),
        "rules": result["fired"],
    }


# --------------------------------------------------------------------------
# Reading the vision model's answer
# --------------------------------------------------------------------------

def _number(value, low, high):
    """Accept only a real number, and force it into [low, high]."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(min(max(value, low), high))


def _name(value):
    """A name to be spoken: letters and spaces only, short."""
    if not isinstance(value, str):
        return None
    value = value.strip().lower()
    if not re.fullmatch(r"[a-záéíóúüñ' -]{2,40}", value):
        return None
    return value


# The vision model reports WHAT IT SEES; this table turns each observation
# into damage points (0 = flawless ... 10 = rotten). Keeping the numbers here,
# in our code, makes the score explainable and easy to tune.
SKIN_POINTS = {"smooth": 0, "slightly wrinkled": 3, "very wrinkled": 7}
SPOT_POINTS = {"none": 0, "few": 2, "many": 4}
PATCH_POINTS = {"none": 0, "small": 3, "large": 7}
SOFT_POINTS = 3


def damage_from(observed):
    """Observations -> damage score from 0 to 10."""
    points = (SKIN_POINTS[observed["skin"]]
              + SPOT_POINTS[observed["spots"]]
              + PATCH_POINTS[observed["dark_patches"]]
              + (SOFT_POINTS if observed["soft_or_sunken"] else 0))
    return float(min(points, 10))


def parse_ratings(answer):
    """Validate the JSON written by the vision model.

    A language model can write anything, so every field is checked.
    Returns None if the answer is unusable, {"kind": "other"} if the photo
    does not show produce, or the full ratings.
    """
    match = re.search(r"\{.*\}", answer or "", re.DOTALL)
    if not match:
        return None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None

    kind = data.get("kind")
    if kind == "other":
        return {"kind": "other"}
    if kind not in ("fruit", "vegetable"):
        return None

    observed = {
        "skin": data.get("skin"),
        "spots": data.get("spots"),
        "dark_patches": data.get("dark_patches"),
        "soft_or_sunken": data.get("soft_or_sunken") is True,
    }
    if (observed["skin"] not in SKIN_POINTS or observed["spots"] not in SPOT_POINTS
            or observed["dark_patches"] not in PATCH_POINTS):
        return None

    ratings = {
        "kind": kind,
        "name_en": _name(data.get("name_en")),
        "name_es": _name(data.get("name_es")),
        "ripeness": _number(data.get("ripeness"), 0, 10),
        "observed": observed,
        "damage": damage_from(observed),
        "mold": data.get("mold") is True,
        "dark_skin": data.get("dark_skin") is True,
    }
    if None in ratings.values():
        return None
    return ratings


# --------------------------------------------------------------------------
# Where is the fruit?
# --------------------------------------------------------------------------

PRODUCE_WORDS = {"Fruit", "Vegetable", "Produce", "Food"}


def pick_box(labels):
    """Choose the bounding box of the fruit among Rekognition's labels.

    Returns {"Left", "Top", "Width", "Height"} (fractions of the image, 0-1)
    or None if Rekognition did not locate any produce.
    """
    best_box, best_area = None, 0.0
    for label in labels:
        if not ({label["name"]} | set(label["parents"])) & PRODUCE_WORDS:
            continue
        for box in label.get("boxes", []):
            area = box["Width"] * box["Height"]
            if area > best_area:
                best_box, best_area = box, area
    return best_box


# --------------------------------------------------------------------------
# Sentences (written here in both languages: safety advice is never
# machine-translated)
# --------------------------------------------------------------------------

NOT_PRODUCE = {
    "en": "I do not see a fruit or vegetable. Hold it in front of the camera and try again.",
    "es": "No veo una fruta o verdura. Sostenla frente a la cámara e inténtalo de nuevo.",
}

FAILED = {
    "en": "I could not analyze the photo. Please try again.",
    "es": "No pude analizar la foto. Inténtalo de nuevo.",
}

THIS_IS = {"en": "This is {name}.", "es": "Esto es {name}."}

RIPENESS_TEXT = {
    "en": {"unripe": "It does not look ripe yet.",
           "ripe": "It looks ripe.",
           "overripe": "It looks overripe."},
    "es": {"unripe": "Todavía le falta madurar.",
           "ripe": "Está en su punto.",
           "overripe": "Su maduración ya está muy avanzada."},
}

CONDITION_TEXT = {
    "en": {
        "good": "It looks in good condition.",
        "fair": "It is still okay, but eat it soon.",
        "doubtful": ("It does not look good. Check it carefully before eating: "
                     "if it smells bad or feels very soft, throw it away."),
        "bad": "It looks spoiled. It is safer not to eat it.",
    },
    "es": {
        "good": "Se ve en buen estado.",
        "fair": "Todavía se puede comer, pero hazlo pronto.",
        "doubtful": ("No se ve bien. Revisa con cuidado antes de comer: "
                     "si huele mal o se siente muy blando, es mejor tirarlo."),
        "bad": "Parece estar en mal estado. Es más seguro no comerlo.",
    },
}

MOLD_TEXT = {
    "en": "I see signs of mold. Do not eat it.",
    "es": "Veo señales de moho. No lo comas.",
}


def build_sentence(ratings, verdict, language):
    parts = [THIS_IS[language].format(name=ratings[f"name_{language}"])]
    if ratings["mold"]:
        parts.append(MOLD_TEXT[language])
    else:
        # "Ripe" only makes sense for fruit: nobody waits for a carrot to ripen.
        if ratings["kind"] == "fruit":
            parts.append(RIPENESS_TEXT[language][verdict["ripeness_term"]])
        parts.append(CONDITION_TEXT[language][verdict["condition"]])
    return " ".join(parts)
