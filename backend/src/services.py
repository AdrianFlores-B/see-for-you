"""Thin wrappers around the AWS AI services.

Every call to AWS lives in this file. The rest of the code never imports
boto3 directly, which keeps the logic easy to read and easy to test.

boto3 is the official AWS SDK for Python. It is already installed inside the
Lambda runtime, so we do not need to package it.
"""

import logging
import os
from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

logger = logging.getLogger()

# Polly voices. Polly has three generations of voices ("engines"): standard,
# neural and generative. Generative is the newest and sounds the most human,
# so we try it first; if it is not available we fall back to neural.
POLLY_ENGINES = ("generative", "neural")
VOICES = {
    "es": os.environ.get("POLLY_VOICE_ES", "Mia"),      # Mexican Spanish
    "en": os.environ.get("POLLY_VOICE_EN", "Joanna"),   # US English
}


# The Bedrock model. The "us." prefix means it is an inference profile:
# AWS may run the request in any US region that has free capacity.
#
# We use Amazon Nova 2 Lite because it works on every account right away.
# Claude Haiku 4.5 ("us.anthropic.claude-haiku-4-5-20251001-v1:0") is a good
# alternative, but Anthropic models first require a one-time "use case" form
# in the Bedrock console.
BEDROCK_MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.amazon.nova-2-lite-v1:0")

# The fruit command uses its own, stronger vision model. On a test with 64
# photos, Nova 2 Lite described visibly wrinkled peppers as "smooth"; Kimi K3.1
# saw the wrinkles (56 correct instead of 49).
FRUIT_MODEL_ID = os.environ.get("FRUIT_MODEL_ID", "us.moonshotai.kimi-k3.1")

# Kimi can "think" before it answers. Thinking took about 6 seconds per photo
# instead of 1.5 and, once our own trained network gives a second opinion
# (freshness.py), it no longer made the verdicts better. So we switch it off.
FRUIT_MODEL_SETTINGS = {"reasoning_effort": "none"}

# Some models refuse the "temperature" setting. We find out at the first call
# and remember it here, so the next calls do not ask again.
_NO_TEMPERATURE = set()


@lru_cache(maxsize=None)
def _client(service_name, attempts=2):
    """Create each AWS client only once.

    Lambda keeps the Python process alive between requests ("warm start"),
    so a client created for the first request is reused by the next ones.
    That saves 100-300 ms per request.

    `attempts`: when AWS answers "busy, try later" or the connection drops,
    boto3 waits a moment and tries again, up to this many times in total.
    One try may take 15 seconds at most, so a stuck service cannot freeze
    the app.
    """
    config = Config(connect_timeout=3, read_timeout=15,
                    retries={"max_attempts": attempts, "mode": "standard"})
    return boto3.client(service_name, config=config)


def detect_labels(image_bytes, max_labels=20, min_confidence=55.0):
    """Amazon Rekognition: what objects are in this image?

    Returns a simplified list:
    [{"name", "confidence", "parents", "categories", "boxes"}]
    """
    response = _client("rekognition").detect_labels(
        Image={"Bytes": image_bytes},
        MaxLabels=max_labels,
        MinConfidence=min_confidence,
    )
    return [
        {
            "name": label["Name"],
            "confidence": label["Confidence"],
            "parents": [parent["Name"] for parent in label.get("Parents", [])],
            "categories": [cat["Name"] for cat in label.get("Categories", [])],
            # Where each object is: {"Left", "Top", "Width", "Height"} as
            # fractions of the image. Only some labels (objects) have boxes.
            "boxes": [instance["BoundingBox"] for instance in label.get("Instances", [])],
        }
        for label in response["Labels"]
    ]


def detect_text(image_bytes, min_confidence=40.0):
    """Amazon Rekognition: read the text printed on the object.

    Returns the lines of text, top to bottom: ["LOTE 4521", "CAD 15 ENE 27"].
    Rekognition DetectText is designed for text in real-world photos (signs,
    packages), unlike Textract, which is designed for scanned documents.
    """
    response = _client("rekognition").detect_text(Image={"Bytes": image_bytes})
    return [
        item["DetectedText"]
        for item in response["TextDetections"]
        if item["Type"] == "LINE" and item["Confidence"] >= min_confidence
    ]


def _image_format(image_bytes):
    """Bedrock needs to know the image type. Each type starts with known bytes."""
    if image_bytes.startswith(b"\x89PNG"):
        return "png"
    if image_bytes.startswith(b"RIFF") and image_bytes[8:12] == b"WEBP":
        return "webp"
    return "jpeg"


def _ask_model(model_id, content, max_tokens, instructions=None, attempts=2, settings=None):
    """Amazon Bedrock: send one request to a model and return its text answer.

    `converse` is Bedrock's API that works the same way for every model.
    `content` is a list of blocks: {"text": ...} and {"image": ...}.
    `settings` are extra options that only this model understands.
    """
    client = _client("bedrock-runtime", attempts)
    request = {"modelId": model_id, "messages": [{"role": "user", "content": content}]}
    if instructions:
        request["system"] = [{"text": instructions}]
    if settings:
        request["additionalModelRequestFields"] = settings

    # temperature 0 = always pick the most likely words (no creativity), so
    # the same photo gives the same answer.
    config = {"maxTokens": max_tokens}
    if model_id not in _NO_TEMPERATURE:
        config["temperature"] = 0
    try:
        response = client.converse(**request, inferenceConfig=config)
    except client.exceptions.ValidationException as error:
        if "temperature" not in str(error):
            raise
        _NO_TEMPERATURE.add(model_id)
        response = client.converse(**request, inferenceConfig={"maxTokens": max_tokens})

    # A model that "thinks" first returns its reasoning in separate blocks:
    # we keep only the text blocks.
    blocks = response["output"]["message"]["content"]
    return "".join(block["text"] for block in blocks if "text" in block).strip()


def _image_block(image_bytes):
    return {"image": {"format": _image_format(image_bytes), "source": {"bytes": image_bytes}}}


def read_date_with_vision(image_bytes, ocr_lines, today):
    """Amazon Bedrock (vision): look at the photo and find the expiration date.

    This is the FALLBACK for hard photos (curved surfaces, dot-matrix print)
    where the text rules could not find a date. It is slower and less
    predictable than the rules, so we only use it when they fail.
    Returns the model's raw answer; `dates.parse_model_answer` validates it.
    """
    prompt = (
        "This is a photo of a packaged product. Find the EXPIRATION date printed on it "
        "(also called: best before, use by, EXP, CAD, caducidad, vence, consumir antes de). "
        "Do not return the manufacturing or packaging date. "
        "Dates are normally written day-month-year. "
        f"Today is {today.isoformat()}.\n"
        f"Text already read by OCR (it may contain mistakes): {' | '.join(ocr_lines) or '(none)'}\n"
        "Reply with exactly one line: the date as YYYY-MM-DD; "
        "or as YYYY-MM if no day is printed; "
        "or the word NONE if you cannot read an expiration date with confidence. "
        "Never guess."
    )
    return _ask_model(BEDROCK_MODEL_ID, [_image_block(image_bytes), {"text": prompt}], max_tokens=20)


PRODUCE_PROMPT = """You are the vision component of an app that helps blind people check fruit and vegetables.
Look at the main object in the photo and reply with ONLY one JSON object, no other text:

{
  "kind": "fruit" or "vegetable" or "other",
  "name_en": English name with its article, lowercase, for example "a banana",
  "name_es": Mexican Spanish name with its article, lowercase, for example "un plátano",
  "observations": one short sentence describing its surface: colour, wrinkles, spots, dark or soft areas,
  "skin": "smooth" or "slightly wrinkled" or "very wrinkled" (wrinkled = shriveled, creased or dried-out skin on produce that should be smooth and firm),
  "spots": "none" or "few" or "many" (small brown or black spots),
  "dark_patches": "none" or "small" or "large" (brown, black or discoloured areas: bruises, rot, burns),
  "soft_or_sunken": true if any part looks mushy, collapsed, sunken or leaking, otherwise false,
  "mold": true if you see mold or fungus, otherwise false,
  "ripeness": number from 0 to 10. 0 = very unripe (green, hard), 5 = perfectly ripe, 10 = rotting. Produce in good condition is between 3 and 6. Use 8 or more only with clear signs of being past ripe: peel mostly brown or black, colour far past its normal ripe colour, or flesh that looks mushy. For vegetables use 5 unless they look old or wilted.,
  "dark_skin": true if this kind of produce is naturally dark when healthy (avocado, plum, dark grapes, eggplant, blackberry), otherwise false
}

Write "observations" first, then fill the other fields so that they agree with it.
Ignore the background, including black borders or corners around the photo. The photo may be small or blurry.
If the main object is not a fruit or vegetable, reply {"kind": "other"}.
Judge only what is visible. Do not be optimistic: when you hesitate between two values, choose the worse one."""


def rate_produce(image_bytes, backup=False):
    """Amazon Bedrock (vision): describe the condition of a fruit.

    We ask the model WHAT IT SEES (wrinkles, spots, dark patches...), not for
    a "damage score". Tests on 64 photos showed that models are bad at
    inventing a number from 0 to 10 but good at answering concrete questions.
    Our own code turns the observations into the score.

    Returns the model's raw answer (JSON text); `fruit.parse_ratings`
    validates it.

    Reliability: the strong model is asked once. If it fails or takes too
    long (or `backup=True`), the fast model answers instead: a less sharp
    answer is better than no answer.
    """
    content = [_image_block(image_bytes), {"text": PRODUCE_PROMPT}]
    if not backup and FRUIT_MODEL_ID != BEDROCK_MODEL_ID:
        try:
            return _ask_model(FRUIT_MODEL_ID, content, max_tokens=2000, attempts=1,
                              settings=FRUIT_MODEL_SETTINGS)
        except (ClientError, BotoCoreError):
            logger.exception("The fruit model failed; asking the backup model")
    return _ask_model(BEDROCK_MODEL_ID, content, max_tokens=300)


TRANSLATOR_INSTRUCTIONS = (
    "You translate short sentences spoken by an assistive app for blind people "
    "from English into natural Mexican Spanish. "
    "Reply with the translation only: no quotes, no notes, no extra text."
)


def translate_to_spanish(english_text):
    """English sentence -> Mexican Spanish sentence.

    Amazon Translate goes first: it is built for this, it is fast, and it
    gives the same translation every time. It is not included in AWS Free
    plan accounts (it answers SubscriptionRequiredException), so a Bedrock
    language model is the backup.
    """
    try:
        response = _client("translate").translate_text(
            Text=english_text, SourceLanguageCode="en", TargetLanguageCode="es-MX")
        return response["TranslatedText"]
    except (ClientError, BotoCoreError):
        logger.exception("Amazon Translate failed; asking the language model")
        return _ask_model(BEDROCK_MODEL_ID, [{"text": english_text}], max_tokens=300,
                          instructions=TRANSLATOR_INSTRUCTIONS)


def synthesize_speech(text, language):
    """Amazon Polly: text -> MP3 audio (returned as bytes)."""
    for engine in POLLY_ENGINES:
        try:
            response = _client("polly").synthesize_speech(
                Text=text,
                VoiceId=VOICES[language],
                Engine=engine,
                OutputFormat="mp3",
            )
            return response["AudioStream"].read()
        except ClientError:
            if engine == POLLY_ENGINES[-1]:
                raise                       # no engine left to try
            logger.exception("Polly engine %s failed; trying the next one", engine)
