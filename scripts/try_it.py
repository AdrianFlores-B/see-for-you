"""Try the "What is this?" command with a real photo.

Run the Lambda code on your computer (uses your AWS credentials and calls
the real Rekognition, Translate and Polly):

    python scripts/try_it.py photos/banana.jpg --lang es

Call the deployed API instead (after `sam deploy`):

    python scripts/try_it.py photos/banana.jpg --lang en --url https://.../analyze

The spoken answer is saved to out/answer.mp3.
"""

import argparse
import base64
import json
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT / "backend" / "src"))


def call_local(payload):
    import app  # imported here so --url works without boto3 installed
    response = app.lambda_handler({"body": json.dumps(payload)}, None)
    return response["statusCode"], json.loads(response["body"])


def call_api(url, payload):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read() or b"{}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("photo", type=Path, help="path to a JPEG or PNG photo")
    parser.add_argument("--lang", choices=["es", "en"], default="es")
    parser.add_argument("--command", choices=["identify", "read_date", "check_fruit"], default="identify")
    parser.add_argument("--url", help="URL of the deployed API (omit to run locally)")
    args = parser.parse_args()

    payload = {
        "command": args.command,
        "language": args.lang,
        "today": date.today().isoformat(),
        "image": base64.b64encode(args.photo.read_bytes()).decode("ascii"),
    }

    status, body = call_api(args.url, payload) if args.url else call_local(payload)

    print(f"HTTP status : {status}")
    if status != 200:
        print(f"Error       : {body.get('error', body)}")
        sys.exit(1)

    print(f"Answer      : {body['text']}")
    for item in body.get("labels", []):
        print(f"  label     : {item['name']} ({item['confidence']}%)")
    for key in ("date", "days_left", "source", "read_text",
                "name", "condition", "score", "inputs"):
        if key in body:
            print(f"  {key:<10}: {body[key]}")
    for item in body.get("rules", []):
        print(f"  rule {item['strength']:.2f} : {item['rule']}")

    out_file = PROJECT / "out" / "answer.mp3"
    out_file.parent.mkdir(exist_ok=True)
    out_file.write_bytes(base64.b64decode(body["audio"]["base64"]))
    print(f"Audio saved : {out_file}")


if __name__ == "__main__":
    main()
