"""Unit tests for the HTTP layer. AWS calls are replaced with fakes."""

import base64
import json

import app

FAKE_IMAGE = base64.b64encode(b"not-a-real-image").decode("ascii")


def http_event(body):
    return {"body": json.dumps(body), "isBase64Encoded": False}


def body_of(response):
    return json.loads(response["body"])


def test_rejects_a_body_that_is_not_json():
    response = app.lambda_handler({"body": "hello"}, None)
    assert response["statusCode"] == 400


def test_rejects_a_missing_image():
    response = app.lambda_handler(http_event({"command": "identify"}), None)
    assert response["statusCode"] == 400
    assert "image" in body_of(response)["error"]


def test_rejects_an_unknown_command():
    response = app.lambda_handler(http_event({"command": "dance", "image": FAKE_IMAGE}), None)
    assert response["statusCode"] == 400


def test_rejects_an_unknown_language():
    response = app.lambda_handler(http_event({"language": "fr", "image": FAKE_IMAGE}), None)
    assert response["statusCode"] == 400


def test_rejects_invalid_base64():
    response = app.lambda_handler(http_event({"image": "***"}), None)
    assert response["statusCode"] == 400


def test_identify_in_spanish_translates_and_returns_audio(monkeypatch):
    monkeypatch.setattr(app.services, "detect_labels", lambda image: [
        {"name": "Banana", "confidence": 99.0, "parents": ["Fruit"], "categories": []},
        {"name": "Fruit", "confidence": 99.0, "parents": [], "categories": []},
    ])
    monkeypatch.setattr(app.services, "translate_to_spanish", lambda text: f"[es] {text}")
    monkeypatch.setattr(app.services, "synthesize_speech", lambda text, language: b"MP3")

    response = app.lambda_handler(
        http_event({"command": "identify", "language": "es",
                    "image": "data:image/jpeg;base64," + FAKE_IMAGE}),
        None,
    )

    assert response["statusCode"] == 200
    body = body_of(response)
    assert body["text"] == "[es] This is a banana."
    assert body["labels"] == [{"name": "Banana", "confidence": 99.0}]
    assert base64.b64decode(body["audio"]["base64"]) == b"MP3"


def test_check_fruit_combines_the_model_the_measurement_and_the_fuzzy_system(monkeypatch):
    monkeypatch.setattr(app.services, "rate_produce", lambda image: json.dumps({
        "kind": "fruit", "name_en": "a banana", "name_es": "un plátano",
        "observations": "Smooth yellow peel.", "skin": "smooth", "spots": "none",
        "dark_patches": "none", "soft_or_sunken": False,
        "ripeness": 5, "mold": False, "dark_skin": False,
    }))
    monkeypatch.setattr(app.services, "detect_labels", lambda image: [])
    monkeypatch.setattr(app.pixels, "dark_area_percent", lambda image, box: 3.0)
    monkeypatch.setattr(app.freshness, "rotten_percent", lambda image: 4.0)
    monkeypatch.setattr(app.services, "synthesize_speech", lambda text, language: b"MP3")

    response = app.lambda_handler(
        http_event({"command": "check_fruit", "language": "es", "image": FAKE_IMAGE}), None)

    body = body_of(response)
    assert response["statusCode"] == 200
    assert body["text"] == "Esto es un plátano. Está en su punto. Se ve en buen estado."
    assert body["condition"] == "good"
    assert body["inputs"] == {"ripeness": 5.0, "damage": 0.0, "dark_area": 3.0, "mold": False,
                              "rot_signs": 4.0}
    assert body["rules"]            # the explanation is included


def test_check_fruit_listens_to_the_trained_network(monkeypatch):
    # The vision model sees a flawless banana, our own network is sure it is rotten.
    monkeypatch.setattr(app.services, "rate_produce", lambda image: json.dumps({
        "kind": "fruit", "name_en": "a banana", "name_es": "un plátano",
        "observations": "Smooth yellow peel.", "skin": "smooth", "spots": "none",
        "dark_patches": "none", "soft_or_sunken": False,
        "ripeness": 5, "mold": False, "dark_skin": False,
    }))
    monkeypatch.setattr(app.services, "detect_labels", lambda image: [])
    monkeypatch.setattr(app.pixels, "dark_area_percent", lambda image, box: 3.0)
    monkeypatch.setattr(app.freshness, "rotten_percent", lambda image: 96.0)
    monkeypatch.setattr(app.services, "synthesize_speech", lambda text, language: b"MP3")

    body = body_of(app.lambda_handler(
        http_event({"command": "check_fruit", "language": "en", "image": FAKE_IMAGE}), None))

    assert body["condition"] == "doubtful"      # two opinions disagree: ask the user to check


def test_check_fruit_still_answers_when_the_trained_network_fails(monkeypatch):
    def broken(image):
        raise RuntimeError("cannot load the network")

    monkeypatch.setattr(app.services, "rate_produce", lambda image: json.dumps({
        "kind": "fruit", "name_en": "a banana", "name_es": "un plátano",
        "observations": "Smooth yellow peel.", "skin": "smooth", "spots": "none",
        "dark_patches": "none", "soft_or_sunken": False,
        "ripeness": 5, "mold": False, "dark_skin": False,
    }))
    monkeypatch.setattr(app.services, "detect_labels", lambda image: [])
    monkeypatch.setattr(app.pixels, "dark_area_percent", lambda image, box: 3.0)
    monkeypatch.setattr(app.freshness, "rotten_percent", broken)
    monkeypatch.setattr(app.services, "synthesize_speech", lambda text, language: b"MP3")

    body = body_of(app.lambda_handler(
        http_event({"command": "check_fruit", "language": "en", "image": FAKE_IMAGE}), None))

    assert body["condition"] == "good"
    assert body["inputs"]["rot_signs"] is None


def test_check_fruit_still_answers_when_the_measurement_fails(monkeypatch):
    def broken(image, box):
        raise ValueError("cannot open image")

    monkeypatch.setattr(app.services, "rate_produce", lambda image: json.dumps({
        "kind": "fruit", "name_en": "a banana", "name_es": "un plátano",
        "observations": "Smooth yellow peel.", "skin": "smooth", "spots": "none",
        "dark_patches": "none", "soft_or_sunken": False,
        "ripeness": 5, "mold": False, "dark_skin": False,
    }))
    monkeypatch.setattr(app.services, "detect_labels", lambda image: [])
    monkeypatch.setattr(app.pixels, "dark_area_percent", broken)
    monkeypatch.setattr(app.services, "synthesize_speech", lambda text, language: b"MP3")

    body = body_of(app.lambda_handler(
        http_event({"command": "check_fruit", "language": "en", "image": FAKE_IMAGE}), None))

    assert body["condition"] == "good"
    assert body["inputs"]["dark_area"] is None


def test_check_fruit_when_the_photo_is_not_produce(monkeypatch):
    monkeypatch.setattr(app.services, "rate_produce", lambda image: '{"kind": "other"}')
    monkeypatch.setattr(app.services, "detect_labels", lambda image: [])
    monkeypatch.setattr(app.services, "synthesize_speech", lambda text, language: b"MP3")

    body = body_of(app.lambda_handler(
        http_event({"command": "check_fruit", "language": "en", "image": FAKE_IMAGE}), None))

    assert body["text"].startswith("I do not see a fruit or vegetable.")
    assert body["condition"] is None


def test_check_fruit_asks_the_backup_model_after_an_unusable_answer(monkeypatch):
    asked = []

    def rate(image, backup=False):
        asked.append(backup)
        if not backup:
            return "Sorry, I cannot describe this photo."      # not the JSON we need
        return json.dumps({
            "kind": "fruit", "name_en": "a banana", "name_es": "un plátano",
            "observations": "Smooth yellow peel.", "skin": "smooth", "spots": "none",
            "dark_patches": "none", "soft_or_sunken": False,
            "ripeness": 5, "mold": False, "dark_skin": True,
        })

    monkeypatch.setattr(app.services, "rate_produce", rate)
    monkeypatch.setattr(app.services, "detect_labels", lambda image: [])
    monkeypatch.setattr(app.services, "synthesize_speech", lambda text, language: b"MP3")

    body = body_of(app.lambda_handler(
        http_event({"command": "check_fruit", "language": "en", "image": FAKE_IMAGE}), None))

    assert asked == [False, True]
    assert body["condition"] == "good"


def test_identify_in_english_does_not_translate(monkeypatch):
    def fail(text):
        raise AssertionError("English answers must not be translated")

    monkeypatch.setattr(app.services, "detect_labels", lambda image: [])
    monkeypatch.setattr(app.services, "translate_to_spanish", fail)
    monkeypatch.setattr(app.services, "synthesize_speech", lambda text, language: b"MP3")

    response = app.lambda_handler(http_event({"language": "en", "image": FAKE_IMAGE}), None)

    assert response["statusCode"] == 200
    assert body_of(response)["text"].startswith("I could not recognize anything.")
