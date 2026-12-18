"""Generate a local JPEG from a public-safe text brief with Gemini."""

import argparse
import base64
import binascii
from io import BytesIO
import os
from pathlib import Path
import sys

import httpx
from PIL import Image


ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/interactions"
DEFAULT_MODEL = "gemini-3.1-flash-image"


def generate_image(client, api_key, brief, model, aspect):
    response = client.post(
        ENDPOINT,
        headers={"x-goog-api-key": api_key, "Api-Revision": "2026-05-20"},
        json={"model": model, "input": brief, "store": False,
              "response_format": {"type": "image", "aspect_ratio": aspect,
                                  "image_size": "1K", "mime_type": "image/jpeg"}},
    )
    response.raise_for_status()
    result = response.json()
    for step in reversed(result.get("steps", [])):
        if step.get("type") != "model_output":
            continue
        for part in reversed(step.get("content", [])):
            if part.get("type") == "image" and part.get("data"):
                data = base64.b64decode(part["data"], validate=True)
                with Image.open(BytesIO(data)) as image:
                    image.verify()
                    if image.format != "JPEG":
                        raise ValueError("Gemini returned an unexpected image format")
                return data
    raise ValueError("Gemini did not return a finished image")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief", help="Text prompt for public-facing artwork")
    parser.add_argument("--out", type=Path, required=True, help="New JPEG filename")
    parser.add_argument("--aspect", choices=("4:5", "9:16"), default="4:5")
    parser.add_argument("--model", default=os.getenv("GEMINI_IMAGE_MODEL", DEFAULT_MODEL))
    args = parser.parse_args()
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key:
        parser.error("Set GEMINI_API_KEY in the local process environment")
    if args.out.suffix.lower() not in {".jpg", ".jpeg"} or args.out.exists() or not args.out.parent.is_dir():
        parser.error("Choose a new JPEG file in an existing directory")
    if not args.brief.strip():
        parser.error("Enter a brief")
    try:
        with httpx.Client(timeout=httpx.Timeout(120, connect=10), follow_redirects=False) as client:
            image = generate_image(client, key, args.brief, args.model, args.aspect)
        with args.out.open("xb") as target:
            target.write(image)
    except httpx.HTTPStatusError as error:
        print(f"Gemini returned HTTP {error.response.status_code}. Check model access and quota.", file=sys.stderr)
        return 1
    except (httpx.RequestError, OSError, ValueError, TypeError, AttributeError, binascii.Error):
        print("Could not generate or save a Gemini image.", file=sys.stderr)
        return 1
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
