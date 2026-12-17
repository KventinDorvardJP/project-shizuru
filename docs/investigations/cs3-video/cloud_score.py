"""Score private #64 cloud receipts offline. Report only aggregate metrics."""

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from statistics import median

from cloud import MODELS, PRIVATE, load, samples, schedule
from retrieval import Search, distance
from score import development_page, references


# Standard USD per million tokens on 2026-12-17. See cloud.md for sources.
# Input, cached read, 30-minute write, output. No long-context requests.
RATES = {
    "gpt-6-luna": ("0.10", "0.01", "0.125", "0.50"),
    "gpt-6.1-terra": ("1", "0.05", "1.25", "5"),
    "gpt-5.4-nano": ("0.20", "0.02", None, "1.25"),
    "gpt-5.4-mini": ("0.75", "0.075", None, "4.50"),
}


def dollars(model, usage):
    inputs, cached, writes, outputs, reasoning = usage
    ordinary, read, write, generated = RATES[model]
    if (writes and write is None) or reasoning != 0:
        raise ValueError("unexpected billing category")
    return ((inputs-cached-writes) * Decimal(ordinary) + cached * Decimal(read)
            + writes * Decimal(write or "0") + outputs * Decimal(generated)) / 1_000_000


def resolve(search, raw, ref):
    page = search.match(raw.split("\n"))
    if not page:
        return "withheld", "withheld", None
    if len(ref) != 1:
        return "unverified", "unverified", None
    jp = "correct" if page.key == ref[0][0] else "wrong"
    result = search.english(page)
    if result is None:
        return jp, "withheld", None
    src = result.source
    actual = (src.filename, src.resource_sha256, src.pc, src.page_start, src.page_end,
              sha256(result.text.encode()).hexdigest(), result.method)
    expected = ref[0][1]
    en = "unverified" if not expected else "correct" if actual == expected else "wrong"
    return jp, en, result.method


def window(run, label):
    """An optimistic time budget for the first recorded crop, excluding rechecks."""
    j = next(job for job in run["jobs"] if label["full"] <= job["frame"] < label["end"])
    end = round(label["end"] * 1000/60)
    changed = next((s[1] for s in run["samples"] if s[0] > j["frame"]
                    and (s[4] != j["generation"] or not s[5])), end)
    return min(end, changed) - j["submitted"]


def p95(values):
    return sorted(values)[ceil(len(values) * .95) - 1]


def report(rows):
    totals = Counter()
    times = []
    raw_by_page = {}
    for r in rows:
        times.append(r["ms"])
        raw_by_page.setdefault(r["display"], set()).add(r["raw"])
        for key in ("exact", "edits", "chars", "input", "cached", "writes", "output", "reasoning"):
            totals[key] += r[key]
        for kind in ("jp", "en"):
            totals[kind + " " + r[kind]] += 1
        if r["jp"] == r["en"] == "correct":
            totals["verified pair"] += 1
            totals[r["method"]] += 1
            totals["modeled within first generation"] += r["ms"] < r["window"]
    print("n", len(rows), "distinct displays", len(raw_by_page),
          "variable transcriptions", sum(len(texts) > 1 for texts in raw_by_page.values()))
    print("ms median/p95/max", *(round(v, 3) for v in (median(times), p95(times), max(times))))
    print(dict(totals), "character accuracy %", round(100 * (1-totals["edits"]/totals["chars"]), 3),
          "metered USD at standard rates", sum(r["usd"] for r in rows))


def score(game, index, baseline, passes):
    images = samples()
    truth = json.loads((PRIVATE / "console/truth.json").read_bytes())
    run, = json.loads((PRIVATE / "ps-cascade.json").read_bytes())["runs"]
    refs = references(game, baseline, truth)
    search = Search(game, index)
    rows = {model: [] for model in MODELS}
    for i, model, body in schedule(images):
        cycle, display = divmod(i, len(images))
        if cycle >= passes:
            break
        label = truth[display]
        expected = label["text"]
        item, raw, usage = load(i, model, body)
        response = item["response"]
        if usage[2] and response["usage"]["input_tokens_details"]["cache_write_tokens_details"]["ttl_12h_tokens"]:
            raise ValueError("unexpected retention")
        jp, en, method = resolve(search, raw, refs[expected])
        rows[model].append(dict(
            model=response["model"], display=display, cycle=cycle, raw=raw, exact=raw == expected,
            edits=distance(raw, expected), chars=len(expected), jp=jp, en=en, method=method,
            ms=item["ns"]/1e6, window=window(run, label), dev=development_page(label),
            input=usage[0], cached=usage[1], writes=usage[2], output=usage[3], reasoning=usage[4],
            usd=dollars(model, usage)))
    return rows


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("game", "index", "baseline"):
        p.add_argument(name, type=Path)
    p.add_argument("--passes", type=int, default=4, choices=range(1, 5))
    args = p.parse_args()
    results = score(args.game, args.index, args.baseline, args.passes)
    for model, rows in results.items():
        print(model, "API versions", sorted({r["model"] for r in rows}))
        report(rows)
        if args.passes > 1:
            print("First pass")
            report([r for r in rows if r["cycle"] == 0])
        print("Outside detector development")
        report([r for r in rows if not r["dev"]])
    print("Total USD at standard rates", sum(r["usd"] for rows in results.values() for r in rows))


if __name__ == "__main__":
    main()
