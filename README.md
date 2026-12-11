# VeoPorTi

**A voice-controlled web app that helps blind and low-vision people in the kitchen.**
Hold a product in front of the camera and ask, in Spanish or English:

| You say | The app answers |
|---|---|
| "¿Qué es esto?" / "What is this?" | What the object is |
| "Lee la fecha" / "Read the date" | The expiration date and how many days are left |
| "Revisa la fruta" / "Check the fruit" | Whether a fruit or vegetable looks good, doubtful or bad, and why |

Live demo: <https://d35xyj2n7uuy7w.cloudfront.net> (Chrome or Edge; allow the camera and the microphone). It is an installable web app: use "Install" in the app or in the browser menu, or "Add to Home Screen" on an iPhone.

Final project for the course *Percepción de Inteligencia Artificial* (PIA). It is built on AWS AI services, with a fuzzy inference engine written from scratch and a neural network that we trained ourselves.

> **This is a student project, not a safety device.** Its answers can be wrong. Never rely on it alone to decide whether food is safe to eat.

---

## How it meets the course requirements

| Requirement | Where it is |
|---|---|
| **Computer vision** | Amazon Rekognition (labels, text, bounding boxes), a Bedrock vision model, our own pixel analysis in [`pixels.py`](backend/src/pixels.py), and our own trained network in [`freshness.py`](backend/src/freshness.py) (see [`training/`](training/)) |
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
        fn["Lambda<br/>Python 3.12<br/>+ our trained network"]
        rek["Rekognition<br/>labels, text, boxes"]
        br["Bedrock<br/>Nova 2 Lite, Kimi K3.1"]
        tr["Translate<br/>English to Spanish"]
        polly["Polly<br/>generative voices"]
    end

    user --> speech --> app
    app -- "POST /analyze<br/>photo, command, language" --> api --> fn
    app -. "loads the site" .-> cf --> s3
    fn --> rek
    fn --> br
    fn --> tr
    fn --> polly
    fn -. "text, MP3, details" .-> app
    app --> audio --> user
```

Everything is defined in one AWS SAM template ([`template.yaml`](template.yaml)).

| Service | What it does here | Why this one |
|---|---|---|
| **Amazon Rekognition** | Names objects, reads printed text, locates the fruit in the photo | Fast, predictable, no prompt needed |
| **Amazon Bedrock** | Nova 2 Lite reads dates that the rules could not find. Kimi K3.1, a stronger vision model, describes the state of a fruit | Flexible; used only where rules are not enough |
| **Amazon Translate** | Turns the "What is this?" sentence into Mexican Spanish | Made for translation: faster and steadier than a general model |
| **Amazon Polly** | Speaks the answer (voices *Mia* for Mexican Spanish, *Joanna* for English) | Its generative engine sounds the most human; the neural engine is the backup |
| **AWS Lambda** | Runs the Python backend, including our trained network (ONNX) | No server to manage, pay per request |
| **API Gateway** | Public HTTPS endpoint, limited to 2 requests per second | Protects the account from abuse |
| **S3 + CloudFront** | Hosts the website over HTTPS | Browsers only allow the camera and microphone on HTTPS |

The Lambda function has a least-privilege IAM policy: it may call only the Rekognition, Polly and Translate actions it uses and the two Bedrock models.

**Built to keep answering.** Every AWS call has a time limit, and most are retried once automatically. Each AI step has a backup: if Kimi fails or answers nonsense, Nova 2 Lite describes the fruit; if Translate fails, Bedrock translates; if the generative voice is unavailable, the neural voice speaks; if our trained network cannot run, the fuzzy system stays on the careful side.

---

## How each command works

### 1. What is this? (`identify`)

1. Rekognition `DetectLabels` returns labels with a confidence.
2. [`identify.py`](backend/src/identify.py) removes labels about people and overly general labels, and picks the best ones.
3. The sentence shows how sure the app is: *"This is…"* (90 % or more), *"I think this is…"* (75 %), *"I am not sure, but this might be…"*.
4. For Spanish, Amazon Translate translates the sentence.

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
    net["freshness.py<br/>our trained network<br/>rot signs in percent"]
    dmg["fruit.py<br/>checklist to damage 0 to 10"]
    fz["fuzzy.py<br/>Mamdani inference, 11 rules"]
    lock["Safety interlock<br/>mold means bad"]
    out["Condition 0 to 100<br/>bad, doubtful, fair, good"]

    photo --> nova
    photo --> box --> px
    photo --> net
    nova -- "ripeness" --> fz
    nova -- "checklist" --> dmg --> fz
    px --> fz
    net --> fz
    nova -- "mold seen" --> lock
    fz --> out
    lock --> out
```

**Perception (four sources).** The vision model does not give a verdict. It answers a checklist (skin: smooth / slightly wrinkled / very wrinkled; spots: none / few / many; dark patches: none / small / large; soft or sunken areas; mold) and estimates ripeness. Our code turns the checklist into a damage score. Separately, Rekognition finds where the fruit is and [`pixels.py`](backend/src/pixels.py) measures the percentage of dark or brown pixels there, after removing the background. Finally, our own trained network ([`freshness.py`](backend/src/freshness.py)) looks at the photo and says how sure it is that the produce is rotten.

**Fuzzy variables.**

| Variable | Range | Terms |
|---|---|---|
| Ripeness (input) | 0–10 | unripe, ripe, overripe |
| Damage (input) | 0–10 | low, moderate, severe |
| Dark area (input) | 0–100 % | small, medium, large |
| Rot signs (input) | 0–100 % | unlikely, possible, likely |
| Condition (output) | 0–100 | bad, doubtful, fair, good |

Membership functions are trapezoids and triangles; the exact points are in [`fruit.py`](backend/src/fruit.py).

**Rules.**

| IF | THEN condition is |
|---|---|
| ripeness is ripe AND damage is low | good |
| ripeness is unripe AND damage is low | good |
| ripeness is overripe AND damage is low | fair |
| damage is severe | bad |
| damage is moderate AND rot signs are unlikely | fair |
| damage is moderate AND rot signs are possible | doubtful |
| rot signs are likely | bad |
| dark area is small AND damage is low | good |
| dark area is medium | fair |
| dark area is medium AND ripeness is overripe | doubtful |
| dark area is large | doubtful |

Moderate damage is the grey area. "A few spots and a small dark patch" describes a rotting fruit and also a healthy banana from the market; the vision model cannot tell them apart, so the trained network decides. When the two opinions disagree completely (the model sees a flawless fruit, the network is sure it is rotten), the rules for *good* and *bad* both fire and the centroid lands on *doubtful*: the app asks the user to check.

**Inference.** Mamdani method: *min* for AND, *max* to combine rules, centroid defuzzification. If the dark area could not be measured (for example, on naturally dark produce such as avocado), the rules that use it are skipped. If the trained network cannot run, its input is set to 50 % (fully "possible"), which keeps the careful rule.

**Safety interlock.** Mold is not fuzzy: if the model sees mold, the verdict is *bad*, whatever the score says.

**Explainable.** The response includes the inputs, the observations and every rule that fired with its strength. The app shows them in the "Why?" panel.

**Why fuzzy logic?** Freshness has no sharp limits: a banana is not "ripe" at 5.9 and "overripe" at 6.1. The inputs are imprecise estimates, and fuzzy rules tolerate that well while staying readable by a person.

---

## Results

Measured against the real AWS services with public photo sets ([`scripts/evaluate.py`](scripts/evaluate.py)).

| Command | Photos | Result |
|---|---|---|
| Read the date | 60 hand-held product photos ([`dimun/ExpirationDate`](https://huggingface.co/datasets/dimun/ExpirationDate), "Products-Real") | **53 correct**, 3 not found, 1 wrong, 3 not scorable (no year printed) |
| Check the fruit, white backgrounds | 64 photos, half fresh and half rotten ([`Densu341/Fresh-rotten-fruit`](https://huggingface.co/datasets/Densu341/Fresh-rotten-fruit)) | **62 correct (97 %)**: no rotten item judged good or fair, 2 fresh items judged doubtful |
| Check the fruit, phone photos | 160 phone photos on tables, half fresh and half spoiled ([`marwan3637/fruit-16k-fresh-spoiled`](https://huggingface.co/datasets/marwan3637/fruit-16k-fresh-spoiled)) | **154 correct (96 %)**: no spoiled item judged good or fair, 5 fresh items judged doubtful or bad, 1 no answer |

**How the fruit result improved.** The first version used Nova 2 Lite for everything and scored 49 of 64 (77 %), with 6 rotten items judged good or fair.

| Change | 64 photos | Rotten judged good or fair |
|---|---|---|
| Baseline: Nova 2 Lite | 49 | 6 |
| Clearer questions and per-produce hints in the prompt | 49 | 8 |
| Stronger vision model (Kimi K3.1), same prompt | 56 | 6 |
| Kimi K3.1 and "slightly wrinkled" skin worth 4 damage points instead of 3 | 59 | 2 |
| Our trained network as a fourth fuzzy input | **62** | **0** |

Rewording the prompt did not help: asked one direct question, both Nova 2 Lite and Nova Pro described visibly wrinkled peppers as smooth. The stronger model saw the wrinkles, and then the remaining mistakes were a calibration problem.

**A second dataset changed the picture.** All of that tuning was done on the same 64 photos. On 160 phone photos from another dataset, the same version scored only 117 (73 %), with 41 false alarms: ordinary market fruit has a few marks, the vision model reported them accurately ("a few spots, a small dark patch"), and our scoring read that as moderate damage. Fresh bananas were right 2 times out of 10, fresh mangoes 0 out of 10. A vision model that describes cannot tell a cosmetic blemish from rot. A network trained on examples can.

**The trained network** ([`training/`](training/)). MobileNetV3, pre-trained on ImageNet and fine-tuned on a laptop GPU (RTX 3050, about 13 minutes) to answer one question: fresh or rotten?

| Trained on | Its own validation photos | Phone photos held out from training (1,600) |
|---|---|---|
| Dataset 1 only (white backgrounds), 15,891 photos | 99.1 % | 83.0 % |
| Both datasets, 28,691 photos | 98.8 % | 99.4 % |

The first row is the lesson: 99 % on photos like the training ones, 83 % on photos from elsewhere (it called every fresh strawberry rotten). That gap is why the network is one opinion inside the fuzzy system and not the judge. Care was taken against data leakage: dataset 1 is full of rotated and flipped copies, so the copies were dropped, whole groups of related photos went to training or to validation, and the relatives of the app's 64 test photos were left out. The fuzzy rules that use the network were chosen on a third set of 160 photos, not on the two sets reported above.

With the network in place, the vision model's slow "thinking" mode no longer improved the verdicts, so it was switched off: a fruit answer takes 2 to 4 seconds instead of 7 to 8.

Honest limits of these numbers:

- The date photos come from a Korean store. Mexican label formats are covered by unit tests and synthetic labels, not by real photos.
- The 1,600 held-out phone photos come from the same dataset as part of the training data (same cameras, same kind of tables). Real kitchens will be harder: expect something between 83 % and 99 % from the network alone.
- The fruit model does not accept a fixed temperature, so the same photo can get a different answer on another try. In three repeated runs the phone set scored 148 to 154 and the 64-photo set 61 to 62, with at most one rotten item judged fresh.
- The one wrong date was an OCR misread (a `6` read as `0`) that the app spoke without a warning.
- A false alarm costs little, a missed rotten fruit costs a lot: when the two opinions disagree, the app says "doubtful".

Automated tests: 153 for the backend (`pytest`) and 15 for the voice-command matching (`vitest`).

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
  services.py            Every AWS call (Rekognition, Bedrock, Translate, Polly)
  identify.py            Command 1: picks labels, builds the sentence
  dates.py               Command 2: finds and validates the expiration date
  fruit.py               Command 3: fuzzy variables, rules, sentences
  fuzzy.py               The Mamdani inference engine
  pixels.py              Dark-area measurement with Pillow
  freshness.py           Runs our trained network (freshness.onnx)
backend/tests/           Unit tests (no AWS needed)
training/
  prepare_data.py        Step 1: clean two public datasets, split without leakage
  train.py               Step 2: fine-tune MobileNetV3, export freshness.onnx
  test_model.py          Step 3: test the network on photos it has never seen
frontend/src/
  App.jsx                The screen and the flow: listen, photo, AWS, speak
  Answer.jsx             The answer card and the "Why?" panel
  speech.js              Speech recognition, MP3 playback, sounds
  commands.js            Heard sentence to command
  camera.js              Camera video and photo capture
  api.js                 Call to the backend
  install.js             Installable app: service worker and "Install" button
  i18n.js                All texts in Spanish and English
frontend/public/         Web app manifest, icons, service worker (sw.js)
scripts/
  try_it.py              Send one photo to the backend from the terminal
  evaluate.py            Measure accuracy on the photo sets
  fetch_test_images.py   Download the photo sets
  make_icons.py          Draw the app icons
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

You need Python 3.12, Node.js 20 or newer, the AWS SAM CLI, and an AWS account in `us-east-1` with access to Amazon Nova 2 Lite and Moonshot Kimi K3.1 in Bedrock.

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

**Measure accuracy** (calls the real AWS services):

```bash
python -I scripts/fetch_test_images.py
python -I scripts/evaluate.py fruit     # also: phone, dates
```

**Train the network again** (optional; `freshness.onnx` is already in the repository). You need a separate environment with PyTorch, and the two datasets downloaded and unpacked from Hugging Face ([dataset 1](https://huggingface.co/datasets/Densu341/Fresh-rotten-fruit), 3 GB, and [dataset 2](https://huggingface.co/datasets/marwan3637/fruit-16k-fresh-spoiled), 100 MB):

```bash
pip install torch torchvision onnx onnxruntime pillow numpy
python -I training/prepare_data.py <dataset 1 folder> <dataset 2 folder> <output folder>
python -I training/train.py <output folder>
python -I training/test_model.py <folders with photos the network has not seen>
```

`prepare_data.py` never uses the last 100 photos of each class of dataset 2 (numbers 901 to 1000): copy those into separate folders for `test_model.py`.

---

## Limitations and next steps

- Speech recognition depends on the browser: it works in Chrome and Edge, and not in Firefox.
- The app analyzes one photo per question. Live guidance ("move the product to the left") would help a blind user frame it.
- Dates more than three years old are rejected as implausible, so a very old product gets "no date found".
- The trained network learned from two public datasets. Photos taken by real users in their kitchens would make it better, and would give a truly independent test.
- The first request after a pause is slow (about 9 seconds for a fruit) because Lambda has to start and load the network. Later requests take 2 to 4 seconds.
- The natural voice adds about one second to every answer compared with the older neural voice.
- The API is public. It is throttled, and browsers may call it only from the website, but it has no user accounts.
