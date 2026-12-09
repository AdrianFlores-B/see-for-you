# VeoPorTi

**A voice-controlled web app that helps blind and low-vision people in the kitchen.**
Hold a product in front of the camera and ask, in Spanish or English:

| You say | The app answers |
|---|---|
| "¿Qué es esto?" / "What is this?" | What the object is |
| "Lee la fecha" / "Read the date" | The expiration date and how many days are left |
| "Revisa la fruta" / "Check the fruit" | Whether a fruit or vegetable looks good, doubtful or bad, and why |

Live demo: <https://d35xyj2n7uuy7w.cloudfront.net> (Chrome or Edge; allow the camera and the microphone).

Final project for the course *Percepción de Inteligencia Artificial* (PIA). It is built on AWS AI services, with a fuzzy inference engine written from scratch.

> **This is a student project, not a safety device.** Its answers can be wrong. Never rely on it alone to decide whether food is safe to eat.

---

## How it meets the course requirements

| Requirement | Where it is |
|---|---|
| **Computer vision** | Amazon Rekognition (labels, text, bounding boxes), a Bedrock vision model, and our own pixel analysis in [`pixels.py`](backend/src/pixels.py) |
| **Audio recognition** | The browser's Web Speech API turns speech into text; [`commands.js`](frontend/src/commands.js) turns the text into a command |
| **Fuzzy control** | A Mamdani inference engine in pure Python ([`fuzzy.py`](backend/src/fuzzy.py)) that decides the condition of the fruit ([`fruit.py`](backend/src/fruit.py)) |

---

## Architecture

```mermaid
flowchart LR
    user(["User<br/>voice and camera"])

    subgraph browser["Browser: React app"]
        speech["Web Speech API<br/>speech to text"]
        app["VeoPorTi<br/>camera, command matching"]
        audio["Web Audio<br/>plays the answer"]
    end

    subgraph aws["AWS, us-east-1"]
        cf["CloudFront<br/>HTTPS"]
        s3[("S3<br/>website files")]
        api["API Gateway<br/>HTTP API, throttled"]
        fn["Lambda<br/>Python 3.12"]
        rek["Rekognition<br/>labels, text, boxes"]
        br["Bedrock<br/>Amazon Nova 2 Lite"]
        polly["Polly<br/>neural voices"]
    end

    user --> speech --> app
    app -- "POST /analyze<br/>photo, command, language" --> api --> fn
    app -. "loads the site" .-> cf --> s3
    fn --> rek
    fn --> br
    fn --> polly
    fn -. "text, MP3, details" .-> app
    app --> audio --> user
```

Everything is defined in one AWS SAM template ([`template.yaml`](template.yaml)).

| Service | What it does here | Why this one |
|---|---|---|
| **Amazon Rekognition** | Names objects, reads printed text, locates the fruit in the photo | Fast, predictable, no prompt needed |
| **Amazon Bedrock** (Nova 2 Lite) | Translates sentences to Spanish, reads dates that the rules could not find, describes the state of a fruit | Flexible; used only where rules are not enough |
| **Amazon Polly** | Speaks the answer (voices *Mia* for Mexican Spanish, *Joanna* for English) | Natural neural voices in both languages |
| **AWS Lambda** | Runs the Python backend | No server to manage, pay per request |
| **API Gateway** | Public HTTPS endpoint, limited to 2 requests per second | Protects the account from abuse |
| **S3 + CloudFront** | Hosts the website over HTTPS | Browsers only allow the camera and microphone on HTTPS |

The Lambda function has a least-privilege IAM policy: it may call only the three Rekognition/Polly actions it uses and one Bedrock model.

**Design note.** The first design used Amazon Textract for the dates and Amazon Translate for Spanish. The AWS account's free plan does not include them, so text is read with Rekognition `DetectText` and translation is done by Bedrock.

---

## How each command works

### 1. What is this? (`identify`)

1. Rekognition `DetectLabels` returns labels with a confidence.
2. [`identify.py`](backend/src/identify.py) removes labels about people and overly general labels, and picks the best ones.
3. The sentence shows how sure the app is: *"This is…"* (90 % or more), *"I think this is…"* (75 %), *"I am not sure, but this might be…"*.
4. For Spanish, Bedrock translates the sentence.

### 2. Read the date (`read_date`)

A cascade, from the most predictable tool to the most flexible:

1. Rekognition `DetectText` reads the text on the package.
2. [`dates.py`](backend/src/dates.py) looks for a date with rules: several formats (`15/01/2027`, `2027.01.15`, `15 ENE 27`, `JAN 2027`…), Spanish and English month names, and keywords that separate an expiration date (`CAD`, `EXP`, `BEST BEFORE`) from a manufacturing date (`ELAB`, `MFG`, `PACKED ON`).
3. Only if the rules find nothing, a Bedrock vision model looks at the photo. Its answer is treated as untrusted input and validated.
4. A date is accepted only if it is plausible (from 3 years ago to 10 years ahead) and later than any manufacturing date on the label.
5. If the app is not certain (the vision model read it, or there are several unlabelled dates), it says so: *"I am not completely sure…"*.

### 3. Check the fruit (`check_fruit`) — the fuzzy system

```mermaid
flowchart LR
    photo["Photo"]
    nova["Bedrock vision<br/>ripeness 0 to 10<br/>and a checklist"]
    box["Rekognition<br/>bounding box"]
    px["pixels.py<br/>dark area in percent"]
    dmg["fruit.py<br/>checklist to damage 0 to 10"]
    fz["fuzzy.py<br/>Mamdani inference, 9 rules"]
    lock["Safety interlock<br/>mold means bad"]
    out["Condition 0 to 100<br/>bad, doubtful, fair, good"]

    photo --> nova
    photo --> box --> px
    nova -- "ripeness" --> fz
    nova -- "checklist" --> dmg --> fz
    px --> fz
    nova -- "mold seen" --> lock
    fz --> out
    lock --> out
```

**Perception (three sources).** The vision model does not give a verdict. It answers a checklist (skin: smooth / slightly wrinkled / very wrinkled; spots: none / few / many; dark patches: none / small / large; soft or sunken areas; mold) and estimates ripeness. Our code turns the checklist into a damage score. Separately, Rekognition finds where the fruit is and [`pixels.py`](backend/src/pixels.py) measures the percentage of dark or brown pixels there, after removing the background.

**Fuzzy variables.**

| Variable | Range | Terms |
|---|---|---|
| Ripeness (input) | 0–10 | unripe, ripe, overripe |
| Damage (input) | 0–10 | low, moderate, severe |
| Dark area (input) | 0–100 % | small, medium, large |
| Condition (output) | 0–100 | bad, doubtful, fair, good |

Membership functions are trapezoids and triangles; the exact points are in [`fruit.py`](backend/src/fruit.py).

**Rules.**

| IF | THEN condition is |
|---|---|
| ripeness is ripe AND damage is low | good |
| ripeness is unripe AND damage is low | good |
| ripeness is overripe AND damage is low | fair |
| damage is moderate | doubtful |
| damage is severe | bad |
| dark area is small AND damage is low | good |
| dark area is medium | fair |
| dark area is medium AND ripeness is overripe | doubtful |
| dark area is large | doubtful |

**Inference.** Mamdani method: *min* for AND, *max* to combine rules, centroid defuzzification. If the dark area could not be measured (for example, on naturally dark produce such as avocado), the rules that use it are skipped.

**Safety interlock.** Mold is not fuzzy: if the model sees mold, the verdict is *bad*, whatever the score says.

**Explainable.** The response includes the inputs, the observations and every rule that fired with its strength. The app shows them in the "Why?" panel.

**Why fuzzy logic?** Freshness has no sharp limits: a banana is not "ripe" at 5.9 and "overripe" at 6.1. The inputs are imprecise estimates, and fuzzy rules tolerate that well while staying readable by a person.

---

## Results

Measured against the real AWS services with public photo sets ([`scripts/evaluate.py`](scripts/evaluate.py)).

| Command | Photos | Result |
|---|---|---|
| Read the date | 60 hand-held product photos ([`dimun/ExpirationDate`](https://huggingface.co/datasets/dimun/ExpirationDate), "Products-Real") | **53 correct**, 3 not found, 1 wrong, 3 not scorable (no year printed) |
| Check the fruit | 64 photos, half fresh and half rotten ([`Densu341/Fresh-rotten-fruit`](https://huggingface.co/datasets/Densu341/Fresh-rotten-fruit)) | **49 correct (77 %)**: 6 rotten items judged good or fair, 7 fresh items judged doubtful, 2 without an answer |

Honest limits of these numbers:

- The date photos come from a Korean store. Mexican label formats are covered by unit tests and synthetic labels, not by real photos.
- The fruit photos are small and artificially altered, and the rules were tuned on the same photos, so 77 % is optimistic for new ones.
- The one wrong date was an OCR misread (a `6` read as `0`) that the app spoke without a warning.
- The rule "moderate damage → doubtful" was chosen on purpose: a false alarm costs little, a missed rotten fruit costs a lot.

Automated tests: 128 for the backend (`pytest`) and 15 for the voice-command matching (`vitest`).

---

## Accessibility

- One big button starts the app; after that everything works by voice.
- Hands-free mode listens continuously on a computer. On a phone, tap the camera area to speak.
- Short sounds mark each step: listening, photo taken, still analyzing, error.
- Every answer is spoken, and "repite" / "repeat" plays it again. Tapping the camera area while the app speaks silences it.
- Three large, high-contrast buttons and keyboard shortcuts (`1` `2` `3`, `Space`, `R`, `H`, `L`) as alternatives to voice.
- Screen-reader support: labelled controls and a live status region.

---

## Project structure

```
template.yaml            AWS SAM: API, Lambda, IAM policy, S3 bucket, CloudFront
backend/src/
  app.py                 Lambda entry point: validates the request, runs a command
  services.py            Every AWS call (Rekognition, Bedrock, Polly)
  identify.py            Command 1: picks labels, builds the sentence
  dates.py               Command 2: finds and validates the expiration date
  fruit.py               Command 3: fuzzy variables, rules, sentences
  fuzzy.py               The Mamdani inference engine
  pixels.py              Dark-area measurement with Pillow
backend/tests/           Unit tests (no AWS needed)
frontend/src/
  App.jsx                The screen and the flow: listen, photo, AWS, speak
  Answer.jsx             The answer card and the "Why?" panel
  speech.js              Speech recognition, MP3 playback, sounds
  commands.js            Heard sentence to command
  camera.js              Camera video and photo capture
  api.js                 Call to the backend
  i18n.js                All texts in Spanish and English
scripts/
  try_it.py              Send one photo to the backend from the terminal
  evaluate.py            Measure accuracy on the photo sets
  fetch_test_images.py   Download the photo sets
  deploy_frontend.sh     Build the frontend and publish it
```

---

## The API

`POST /analyze`

```json
{
  "command": "identify | read_date | check_fruit",
  "language": "es | en",
  "image": "<base64 JPEG or PNG, at most 5 MB>",
  "today": "2026-12-09"
}
```

The response always has `text` (what the app says) and `audio` (`{"format": "mp3", "base64": "..."}`), plus details for each command: `labels`; or `date`, `days_left`, `source`, `certain`; or `condition`, `score`, `inputs`, `observed`, `rules`.

---

## Run it yourself

You need Python 3.12, Node.js 20 or newer, the AWS SAM CLI, and an AWS account in `us-east-1` with access to Amazon Nova 2 Lite in Bedrock.

**Backend tests** (no AWS needed):

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest
```

**Deploy the backend and the hosting:**

```bash
sam build && sam deploy
```

**Try one photo from the terminal:**

```bash
python scripts/try_it.py photo.jpg --command read_date --lang es --url <ApiUrl from the deploy>
```

**Frontend on your computer** (<http://localhost:5173>):

```bash
cd frontend
npm install
echo "VITE_API_URL=<ApiUrl from the deploy>" > .env.local
npm run dev
```

**Publish the frontend** to S3 and CloudFront:

```bash
bash scripts/deploy_frontend.sh
```

---

## Limitations and next steps

- Speech recognition depends on the browser: it works in Chrome and Edge, and not in Firefox.
- The app analyzes one photo per question. Live guidance ("move the product to the left") would help a blind user frame it.
- Dates more than three years old are rejected as implausible, so a very old product gets "no date found".
- The fruit rules need tuning with more and better photos, especially for wrinkled vegetables.
- The API is public. It is throttled, and browsers may call it only from the website, but it has no user accounts.
