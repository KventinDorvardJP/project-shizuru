"""Compare installed CS3 v4/v5 results and replay #71 offline without printing game text."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from shizuru.engines.phyre.sen3.sen3 import IMAGE_SHA256
from shizuru.engines.phyre.sen3.sen3_localization import (
    OfficialEnglishReader, OfficialPage, Source, UnavailablePage, resource_paths,
)


RESOURCE = "scena/dat/t0010.dat"
# #70 comment 7915358984, one [JP PC, start, end, EN PC, start, end] per page,
# in published order, integers as compact JSON. Independent of the preparation code.
REVIEWED = "6433ce76462381e71c38c5199c3214851c27ecf39d8599fa0cd02db1b014542f"


def recorded_identities(path):
    """Reassemble the backend stream from the private #69 full log."""
    chunks, starts = [], []
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            event = json.loads(line)
            if event["type"] == "capture-start":
                assert event["executable_sha256"] == IMAGE_SHA256
                starts.append(event["session_id"])
            if event["type"] == "console" and event["source"] == "backend":
                chunks.append(event["message"])
    session, = starts
    identities = {}
    for line in "".join(chunks).splitlines():
        if not line.startswith("{"):
            continue
        event = json.loads(line)
        page = event.get("page_id")
        if event.get("type") == "script-identity" and page in range(2, 37):
            assert event["session_id"] == session and event["script_identity_status"] == "qualified"
            assert page not in identities
            identities[page] = event["script_identity"]
    assert set(identities) == set(range(2, 37))
    return identities


def identity(resource, jp, digest, pc, start, end):
    family, _, filename = resource.split("/")
    return dict(executable_sha256=IMAGE_SHA256, family=family, filename=filename,
                resource_size=len(jp), resource_sha256=digest, pc=pc, opcode=jp[pc],
                page_start=start, page_end=end, page_boundary=2)


def compare(game, old, new):
    before, after = old._resources, new._resources
    assert before.keys() == after.keys() and len(before) == 460
    assert [key for key in before if before[key] != after[key]] == [RESOURCE]
    counts = Counter()
    for key, (size, digest, en_size, en_digest, commands) in before.items():
        assert before[key][:4] == after[key][:4]
        jp, en = (path.read_bytes() for path in resource_paths(game, key))
        assert (len(jp), sha256(jp).hexdigest()) == (size, digest)
        assert (len(en), sha256(en).hexdigest()) == (en_size, en_digest)
        for pc, row in commands.items():
            assert after[key][4][pc] == row, (key, pc)
            counts["commands"] += 1
            for start, end, *_ in row[4]:
                request = identity(key, jp, digest, int(pc), start, end)
                prior = old.lookup(request)
                assert isinstance(prior, OfficialPage) and new.lookup(request) == prior, (key, pc, start)
                counts[prior.method] += 1
    assert counts == {"commands": 50562, "conservative": 36744, "inferred": 36191}
    print("Preserved", dict(counts))
    a, b = before[RESOURCE][4], after[RESOURCE][4]
    return {int(pc): b[pc] for pc in b.keys() - a.keys()}


def spans(data, pc, length):
    """Read only the simple ChrTalk framing observed in this function."""
    record = data[pc:pc + length]
    assert len(record) == length and record[0] == 0x24 and record.endswith(b"\x02\x00")
    start = 0
    for part in record[7:-2].split(b"\x02\x03"):
        assert part and all(byte == 1 or byte >= 32 for byte in part)
        end = start + len(part) + 1
        yield start, end, part.replace(b"\x01", b"\n").decode("utf-8")
        start = end + 1


def replay(game, old, new, additions, log):
    jp, en = (path.read_bytes() for path in resource_paths(game, RESOURCE))
    jsha, esha = sha256(jp).hexdigest(), sha256(en).hexdigest()
    requests, locators = [], []
    assert len(additions) == 25
    for pc, (size, target, length, command, pages) in sorted(additions.items()):
        assert command == "verified-position-selector" and len(pages) in (1, 2)
        assert jp[pc:pc + 7] == en[target:target + 7]
        method, policy = ("conservative", "single") if len(pages) == 1 else ("inferred", "equal-count")
        for left, right, row in zip(spans(jp, pc, size), spans(en, target, length), pages, strict=True):
            a, b, _ = left
            c, d, text = right
            assert row == [a, b, c, d, policy]
            locators.append([pc, a, b, target, c, d])
            source = Source("data/scripts/scena/dat_en/t0010.dat", IMAGE_SHA256, esha, len(en), target, 0x24, c, d, 2)
            requests.append((identity(RESOURCE, jp, jsha, pc, a, b), OfficialPage(text, method, command, policy, source)))
    assert sha256(json.dumps(locators, separators=(",", ":")).encode()).hexdigest() == REVIEWED
    recorded = recorded_identities(log) if log else None
    counts = Counter()
    # Every continuation precedes its opener, including p12 before p11.
    for page, (request, expected) in reversed(list(enumerate(requests, 2))):
        if recorded is not None:
            assert recorded[page] == request
            request = recorded[page]
        assert old.lookup(request) == UnavailablePage("command-unmapped")
        assert new.lookup(request) == expected, page
        counts[expected.method] += 1
        for field, value in (("page_boundary", 3), ("page_start", request["page_start"] + 1),
                             ("page_end", request["page_end"] + 1), ("pc", request["pc"] + 1),
                             ("resource_sha256", "0" * 64), ("executable_sha256", "0" * 64), ("opcode", 0x22)):
            assert isinstance(new.lookup({**request, field: value}), UnavailablePage), (page, field)
            counts["rejected"] += 1
    assert counts == {"conservative": 15, "inferred": 20, "rejected": 245}
    print("Recorded" if recorded else "Reconstructed", dict(counts))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("game", "v4", "v5"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--log", type=Path, help="Private #69 full log for recorded identity replay")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled.")
    old, new = (OfficialEnglishReader(args.game, path) for path in (args.v4, args.v5))
    for revision, path in ((4, args.v4), (5, args.v5)):
        with gzip.open(path) as stream:
            assert json.load(stream)["reader"] == f"cs3-narrow-page-{revision}"
    additions = compare(args.game, old, new)
    replay(args.game, old, new, additions, args.log)


if __name__ == "__main__":
    main()
