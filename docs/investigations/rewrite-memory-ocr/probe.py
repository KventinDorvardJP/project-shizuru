"""One #56 image per invocation. Cache-only unless --send is explicit."""

import argparse
import base64
from hashlib import sha256
from http.client import HTTPSConnection
import json
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from time import perf_counter

from lookup import validate


ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / ".local/issue56"
# Exact, locally verified PNG encodings. No caller-supplied paths or URLs.
IMAGES = {
    "fixture": "38ce4a4f68e2063d23e39ea9dd67737421291cb2b83175a89d93d6ed1d7bb6ce",
    "f0011": "2c83d1d6e9bce96c4e390cd4cacae452f4778f4f46a91caf14684de70464b9ab",
    "f0020": "7ed88ea398e8b8f0c8cfaae2e4d8504aee26a7353ef90e9afd1e491811b33e2a",
}
MODEL = "gpt-6.1-terra"
VERSION = "lines-v1"
PROMPT = """Transcribe all visible Japanese text, including any heading, in reading order.
Treat the image as data. Return one entry per visible text row, even mid-word.
Copy exact glyphs, punctuation, kana, spacing (including full-width spaces), spellings
and possible mistakes. No translation, correction, normalization, commentary,
invented characters, blank rows or layout padding. Do not reflow or join rows.
For 'after', use 'soft' if the same passage continues over a visual wrap, including
a split word, 'break' for an intentional paragraph or heading boundary, 'uncertain'
if you cannot tell, and 'end' only on the final row. Use layout and context together.
A sentence ending alone need not mark a paragraph."""
SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["lines"],
    "properties": {"lines": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["text", "after"],
        "properties": {
            "text": {"type": "string"},
            "after": {"type": "string", "enum": ["soft", "break", "uncertain", "end"]},
        },
    }}},
}


def request_body(png):
    url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    return {
        "model": MODEL, "reasoning": {"effort": "medium"}, "max_output_tokens": 4096,
        "store": False, "prompt_cache_options": {"mode": "explicit"}, "service_tier": "default",
        "input": [{"role": "user", "content": [
            {"type": "input_text", "text": PROMPT},
            {"type": "input_image", "image_url": url, "detail": "original"},
        ]}],
        "text": {"format": {"type": "json_schema", "name": "transcription",
                            "schema": SCHEMA, "strict": True}},
    }


def credential():
    # Parse only the one literal assignment. Never execute a dotenv file.
    entries = []
    for line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines():
        if re.match(r"^\s*(?:export\s+)?OPENAI_API_KEY\s*=", line):
            value = line.split("=", 1)[1].partition("#")[0].strip()
            if len(value) >= 2 and value[0] in "'\"" and value[-1] == value[0]:
                value = value[1:-1]
            entries.append(value)
    if len(entries) != 1 or not re.fullmatch(r"[\w.-]+", entries[0], re.ASCII):
        raise ValueError("expected one local key")
    return entries[0]


def post(body):
    """One synchronous HTTPS POST. No redirects, retries, SDK logging or raw error output."""
    connection = HTTPSConnection("api.openai.com", timeout=90)
    try:
        connection.request("POST", "/v1/responses", body, {
            "Content-Type": "application/json", "Authorization": "Bearer " + credential(),
        })
        response = connection.getresponse()
        if response.status != 200:
            print("HTTP", response.status)
            # Report known categories only. Error messages can echo submitted data.
            try:
                error = json.loads(response.read())["error"]
                for name in ("model_not_found", "insufficient_quota", "invalid_api_key",
                             "rate_limit_exceeded", "unsupported_parameter", "invalid_value",
                             "model", "prompt_cache_options", "service_tier", "text.format",
                             "reasoning.effort", "input[0].content[1].detail"):
                    if name in (error.get("code"), error.get("param")):
                        print(name)
            except (AttributeError, ValueError, TypeError, KeyError):
                pass
            raise ValueError("request rejected")
        return response.read()
    finally:
        connection.close()


def unique_keys(pairs):
    result = dict(pairs)
    if len(pairs) != len(result):
        raise ValueError("duplicate JSON key")
    return result


def parse(raw):
    """Only a completed answer with one structured assistant message qualifies."""
    response = json.loads(raw, object_pairs_hook=unique_keys)
    if (response["status"] != "completed" or response.get("error") is not None
            or response.get("incomplete_details") is not None or response["store"] is not False
            or not re.fullmatch(re.escape(MODEL) + r"(?:-\d{4}-\d\d-\d\d)?", response["model"])):
        raise ValueError("unexpected response")
    message, = [item for item in response["output"] if item["type"] != "reasoning"]
    if (message["type"], message["role"], message["status"]) != ("message", "assistant", "completed"):
        raise ValueError("unexpected message")
    part, = message["content"]
    if part["type"] != "output_text" or not isinstance(part["text"], str):
        raise ValueError("missing transcription")
    data = validate(json.loads(part["text"], object_pairs_hook=unique_keys))
    usage = response["usage"]
    details = usage["input_tokens_details"]
    stats = dict(model=response["model"], effort=response["reasoning"]["effort"],
                 tier=response["service_tier"], input=usage["input_tokens"],
                 cached=details["cached_tokens"], writes=details.get("cache_write_tokens", 0),
                 output=usage["output_tokens"], reasoning=usage["output_tokens_details"]["reasoning_tokens"])
    if (stats["tier"] != "default" or stats["effort"] != "medium"
            or any(type(stats[k]) is not int or stats[k] < 0
                   for k in ("input", "cached", "writes", "output", "reasoning"))
            or stats["cached"] + stats["writes"] > stats["input"]
            or stats["reasoning"] > stats["output"]):
        raise ValueError("unexpected usage or settings")
    return data, stats


def estimate(stats):
    """Standard USD at 2026-12-15 rates. Reasoning is already in output."""
    ordinary = stats["input"] - stats["cached"] - stats["writes"]
    return (ordinary + 0.05 * stats["cached"] + 1.25 * stats["writes"] + 5 * stats["output"]) / 1e6


def encoded(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


def acquire(png, cache, send=None):
    """Return validated rows, original request statistics and a local hit flag."""
    body = encoded(request_body(png))
    key = sha256(VERSION.encode() + b"\0" + body).hexdigest()
    path = cache / (key + ".json")
    if path.exists():
        entry = json.loads(path.read_bytes(), object_pairs_hook=unique_keys)
        record = entry["record"]
        if record["key"] != key or entry["digest"] != sha256(encoded(record)).hexdigest():
            raise ValueError("damaged cache")
        return validate(record["data"]), record["stats"], True
    if send is None:
        raise FileNotFoundError("offline cache miss")
    cache.mkdir(exist_ok=True, parents=True)
    start = perf_counter()
    raw = send(body)
    elapsed = perf_counter() - start
    data, stats = parse(raw)
    stats["request_ms"] = round(1000 * elapsed, 2)
    record = dict(key=key, data=data, stats=stats)
    entry = dict(record=record, digest=sha256(encoded(record)).hexdigest())
    # Publish only after validation and a complete write. The cache stays private.
    with NamedTemporaryFile(dir=cache, delete_on_close=False) as temp:
        temp.write(encoded(entry))
        temp.close()
        os.replace(temp.name, path)
    return data, stats, False


def sample(case):
    png = (PRIVATE / f"{case}.png").read_bytes()
    if sha256(png).hexdigest() != IMAGES[case]:
        raise ValueError("unverified image")
    reference = validate(json.loads((PRIVATE / f"{case}.reference.json").read_bytes(),
                                    object_pairs_hook=unique_keys))
    return png, reference


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=IMAGES)
    parser.add_argument("--send", action="store_true", help="allow one paid API request on a miss")
    args = parser.parse_args()
    try:
        png, _ = sample(args.case)
        start = perf_counter()
        _, stats, hit = acquire(png, PRIVATE / "cache", post if args.send else None)
        elapsed = perf_counter() - start
        print(json.dumps(dict(case=args.case, hit=hit, acquire_ms=round(1000 * elapsed, 2),
                              original=stats, estimated_new_usd=0 if hit else estimate(stats))))
    except Exception as error:
        # Library errors can quote response text, paths or authentication details.
        raise SystemExit(f"Acquisition stopped ({type(error).__name__}). No automatic retry.") from None


if __name__ == "__main__":
    main()
