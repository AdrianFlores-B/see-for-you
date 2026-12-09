"""Unit tests for the label-picking logic. They do not call AWS."""

import identify


def label(name, confidence, parents=(), categories=()):
    return {
        "name": name,
        "confidence": confidence,
        "parents": list(parents),
        "categories": list(categories),
    }


# What Rekognition typically returns for a banana held in a hand.
BANANA_IN_HAND = [
    label("Banana", 99.1, ["Food", "Fruit", "Plant", "Produce"], ["Food and Beverage"]),
    label("Food", 99.1, [], ["Food and Beverage"]),
    label("Fruit", 99.1, ["Food", "Plant", "Produce"], ["Food and Beverage"]),
    label("Plant", 99.1, [], ["Plants and Flowers"]),
    label("Produce", 99.1, ["Food"], ["Food and Beverage"]),
    label("Person", 97.0, [], ["Person Description"]),
    label("Hand", 95.2, ["Body Part", "Person"], ["Person Description"]),
    label("Finger", 93.4, ["Body Part", "Hand", "Person"], ["Person Description"]),
]


def test_keeps_the_specific_label_and_drops_generic_parents_and_the_hand():
    picked = identify.pick_labels(BANANA_IN_HAND)
    assert [item["name"] for item in picked] == ["Banana"]


def test_sorts_by_confidence_and_respects_the_limit():
    labels = [label("Cup", 70), label("Bottle", 88), label("Jar", 65), label("Can", 61)]
    picked = identify.pick_labels(labels, limit=3)
    assert [item["name"] for item in picked] == ["Bottle", "Cup", "Jar"]


def test_a_generic_label_survives_when_nothing_more_specific_exists():
    picked = identify.pick_labels([label("Food", 91, [], ["Food and Beverage"])])
    assert [item["name"] for item in picked] == ["Food"]


def test_sentence_when_very_confident():
    assert identify.build_sentence([label("Banana", 99)]) == "This is a banana."


def test_sentence_uses_an_before_a_vowel():
    assert identify.build_sentence([label("Apple", 95)]) == "This is an apple."


def test_sentence_when_fairly_confident_with_alternatives():
    sentence = identify.build_sentence([label("Bottle", 80), label("Cup", 70), label("Jar", 62)])
    assert sentence == "I think this is a bottle. It could also be a cup or a jar."


def test_sentence_when_not_confident_hides_weak_alternatives():
    sentence = identify.build_sentence([label("Yogurt", 62), label("Cream", 58)])
    assert sentence == "I am not sure, but this might be a yogurt."


def test_sentence_when_nothing_was_recognized():
    assert identify.build_sentence([]).startswith("I could not recognize anything.")
