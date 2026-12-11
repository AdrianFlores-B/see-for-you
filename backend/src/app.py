"""Lambda entry point.

API Gateway receives the HTTP request from the browser and passes it to
`lambda_handler` as a Python dict called `event`. We return another dict,
and API Gateway turns it into the HTTP response.

Request (JSON body):
    {
      "command":  "identify" | "read_date" | "check_fruit",   # the voice command
      "language": "es" | "en",               # language of the spoken answer
      "image":    "<base64 JPEG/PNG>",       # the photo from the camera
      "today":    "2026-12-07"               # optional: the user's local date
    }

Response (JSON body):
    {
      "command": "identify",
      "language": "es",
      "text": "Creo que esto es un platano.",
      "labels": [{"name": "Banana", "confidence": 98.7}],
      "audio": {"format": "mp3", "base64": "<MP3 file in base64>"}
    }
"""

import base64
import binascii
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone

from botocore.exceptions import ClientError

import dates
import freshness
import fruit
import identify
import pixels
import services

logger = logging.getLogger()
logger.setLevel(logging.INFO)

LANGUAGES = {"es", "en"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # Rekognition's limit for images sent as bytes

# Rekognition error codes that mean "the photo is the problem, not the server".
BAD_IMAGE_ERRORS = {
    "InvalidImageFormatException",
    "ImageTooLargeException",
    "InvalidParameterException",
}


class BadRequest(Exception):
    """The client sent something we cannot process (HTTP 400)."""


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------

def run_identify(image_bytes, language, today):
    """Command 1: "What is this?" """
    labels = services.detect_labels(image_bytes)        # Rekognition
    picked = identify.pick_labels(labels)               # our logic
    text = identify.build_sentence(picked)              # English sentence
    if language == "es":
        text = services.translate_to_spanish(text)      # Bedrock
    return {
        "text": text,
        "labels": [
            {"name": label["name"], "confidence": round(label["confidence"], 1)}
            for label in picked
        ],
    }


def run_read_date(image_bytes, language, today):
    """Command 2: "Read the date"

    A cascade, from the fastest and most predictable tool to the most flexible:
      1. Rekognition reads the text and OUR RULES look for a date.
      2. Only if the rules find nothing, a Bedrock vision model looks at the photo.
    """
    lines = services.detect_text(image_bytes)                    # Rekognition
    found = dates.find_expiration_date(lines, today)             # our rules
    source = "text"

    if found is None:
        try:
            answer = services.read_date_with_vision(image_bytes, lines, today)   # Bedrock
        except ClientError:
            # The fallback is optional: if it fails, we simply found no date.
            logger.exception("Vision fallback failed")
            answer = None
        found = dates.parse_model_answer(answer, today, lines)
        source = "vision"

    if found is None:
        return {"text": dates.NOT_FOUND[language], "date": None,
                "days_left": None, "source": None, "read_text": lines}

    return {
        # When we are not certain (the vision model read it, or the label has
        # several dates and none says "EXP"), the answer is spoken with a
        # warning: "I am not completely sure...".
        "text": dates.build_sentence(found["date"], found["has_day"], today,
                                     language, sure=found["certain"]),
        "date": found["date"].isoformat(),
        "days_left": (found["date"] - today).days,
        "source": source,
        "certain": found["certain"],
        "read_text": lines,
    }


def run_check_fruit(image_bytes, language, today):
    """Command 3: "Is this fruit good?"

    Perception (four sources) -> fuzzy logic (one decision).
    """
    # The two AWS calls do not depend on each other, so they run AT THE SAME
    # TIME: Rekognition (half a second) finishes while Bedrock is still thinking.
    with ThreadPoolExecutor(max_workers=1) as pool:
        labels_job = pool.submit(services.detect_labels, image_bytes)

        # 1. Bedrock vision ESTIMATES ripeness and damage.
        ratings = fruit.parse_ratings(services.rate_produce(image_bytes))
        if ratings is None:
            # An unusable answer: ask the backup model once before giving up.
            ratings = fruit.parse_ratings(services.rate_produce(image_bytes, backup=True))
        if ratings is None:
            return {"text": fruit.FAILED[language], "condition": None}
        if ratings["kind"] == "other":
            return {"text": fruit.NOT_PRODUCE[language], "condition": None}

        # 2. Rekognition finds WHERE the fruit is, and our own code MEASURES
        #    the dark area there. Skipped for produce that is naturally dark.
        dark_area = None
        if not ratings["dark_skin"]:
            try:
                box = fruit.pick_box(labels_job.result())
                dark_area = pixels.dark_area_percent(image_bytes, box)
            except Exception:
                # The measurement is extra evidence, not essential: if it fails,
                # the fuzzy system still works with the other two inputs.
                logger.exception("Dark-area measurement failed")

    # 3. Our own trained network gives a SECOND OPINION: how sure it is that
    #    the produce is rotten. It runs here, inside Lambda, in milliseconds.
    rot_signs = None
    try:
        rot_signs = freshness.rotten_percent(image_bytes)
    except Exception:
        # Without it the fuzzy system stays on the careful side (see fruit.judge).
        logger.exception("The trained network failed")

    # 4. The fuzzy system combines everything into one verdict.
    verdict = fruit.judge(ratings["ripeness"], ratings["damage"], dark_area, ratings["mold"], rot_signs)

    return {
        "text": fruit.build_sentence(ratings, verdict, language),
        "name": ratings[f"name_{language}"],
        "condition": verdict["condition"],
        "score": verdict["score"],
        # Everything below explains the decision (shown in the app's "why" panel).
        "observed": ratings["observed"],
        "inputs": {"ripeness": ratings["ripeness"], "damage": ratings["damage"],
                   "dark_area": dark_area, "mold": ratings["mold"], "rot_signs": rot_signs},
        "rules": verdict["rules"],
    }


COMMANDS = {
    "identify": run_identify,
    "read_date": run_read_date,
    "check_fruit": run_check_fruit,
}


# --------------------------------------------------------------------------
# HTTP handling
# --------------------------------------------------------------------------

def parse_request(event):
    """Read and validate the HTTP request. Raises BadRequest if it is invalid."""
    raw_body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw_body = base64.b64decode(raw_body).decode("utf-8")

    try:
        body = json.loads(raw_body)
    except json.JSONDecodeError:
        raise BadRequest("The request body must be valid JSON.")
    if not isinstance(body, dict):
        raise BadRequest("The request body must be a JSON object.")

    command = body.get("command", "identify")
    if command not in COMMANDS:
        raise BadRequest(f"Unknown command. Use one of: {sorted(COMMANDS)}.")

    language = body.get("language", "es")
    if language not in LANGUAGES:
        raise BadRequest("Unknown language. Use 'es' or 'en'.")

    image_b64 = body.get("image")
    if not isinstance(image_b64, str) or not image_b64:
        raise BadRequest("The 'image' field (base64) is required.")
    # Browsers produce "data:image/jpeg;base64,AAAA..."; keep only the data.
    if image_b64.startswith("data:") and "," in image_b64:
        image_b64 = image_b64.split(",", 1)[1]
    try:
        image_bytes = base64.b64decode(image_b64, validate=True)
    except (binascii.Error, ValueError):
        raise BadRequest("The 'image' field is not valid base64.")
    if not image_bytes:
        raise BadRequest("The image is empty.")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise BadRequest("The image is too large. The limit is 5 MB.")

    return command, language, image_bytes, parse_today(body.get("today"))


def parse_today(value):
    """The user's local date, sent by the browser as "YYYY-MM-DD".

    Lambda's clock is in UTC. At 9 pm in Mexico it is already "tomorrow" in
    UTC, which would make "expires today" wrong, so the browser tells us its
    date. We accept it only if it is within one day of the server's date.
    """
    utc_today = datetime.now(timezone.utc).date()
    try:
        client_today = date.fromisoformat(value)
    except (TypeError, ValueError):
        return utc_today
    if abs((client_today - utc_today).days) > 1:
        return utc_today
    return client_today


def respond(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {"Content-Type": "application/json; charset=utf-8"},
        "body": json.dumps(body, ensure_ascii=False),
    }


def lambda_handler(event, context):
    try:
        command, language, image_bytes, today = parse_request(event)
    except BadRequest as error:
        return respond(400, {"error": str(error)})

    logger.info("command=%s language=%s image_kb=%d",
                command, language, len(image_bytes) // 1024)

    try:
        result = COMMANDS[command](image_bytes, language, today)
        audio = services.synthesize_speech(result["text"], language)   # Polly
    except ClientError as error:
        code = error.response["Error"]["Code"]
        if code in BAD_IMAGE_ERRORS:
            return respond(400, {"error": "The image could not be read. Send a JPEG or PNG photo."})
        logger.exception("AWS call failed")
        return respond(502, {"error": "An AWS service failed. Please try again."})
    except Exception:
        logger.exception("Unexpected error")
        return respond(500, {"error": "Internal error. Please try again."})

    return respond(200, {
        "command": command,
        "language": language,
        **result,
        "audio": {"format": "mp3", "base64": base64.b64encode(audio).decode("ascii")},
    })
