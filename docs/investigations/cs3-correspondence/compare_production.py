"""Compare #20 with the pinned #17 index and private receipts. Output omits dialogue."""

import argparse
from collections import Counter
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter

from alignment import PREFIX
from audit import Audit, IMAGE_SHA256, emit
from execution_followup import IndexedPage
from index import Index
from replay_followup import VALIDATED_JP
from scripts import DisasmContext, Reader, Unsupported, fileio
from shizuru.engines.phyre.sen3.sen3_localization import OfficialEnglishReader, OfficialPage, load_index
from shizuru.engines.phyre.sen3.sen3_localization_pages import selected_page
from shizuru.engines.phyre.sen3.sen3_localization_prepare import SenScriptsDecoder
from shizuru.engines.phyre.sen3.sen3_script import Script as BytecodeScript


def identity(rel, data, pc, start, end, fingerprint=None):
    family, _, filename = rel.split("/")
    opcode = data[pc]
    return {"family": family, "filename": filename, "executable_sha256": IMAGE_SHA256,
            "resource_sha256": fingerprint or sha256(data).hexdigest(), "resource_size": len(data),
            "pc": pc, "opcode": opcode, "page_start": start, "page_end": end,
            "page_boundary": data[pc + PREFIX[opcode] + end - 1]}


class Comparison(Audit):
    def __init__(self, game, index, baseline):
        root = game / "data" / "scripts"
        super().__init__(root)
        started = perf_counter()
        self.reader = OfficialEnglishReader(game, index)
        emit(reader_open_ms=round((perf_counter() - started) * 1000, 2))
        self.production = load_index(index)
        self.baseline = Index(baseline, root, IMAGE_SHA256)

    @lru_cache(maxsize=8)
    def pair(self, rel):
        return self.baseline.verify_pair(rel, self.baseline.data["resources"][rel][0])

    def compare_corpus(self):
        counts = Counter()
        differences = set()
        first, warm = [], []
        kept_pcs = {r: set(row[4]) for r, row in self.production.items()}
        for rel, (_, jp_sha, _, en_sha, current) in self.production.items():
            pair = self.pair(rel)
            baseline_jp, baseline_en, old = self.baseline.data["resources"][rel]
            assert (jp_sha, en_sha) == (baseline_jp, baseline_en)
            counts["added_commands"] += len(kept_pcs[rel] - old.keys())
            measured = False
            for pc_key, old_row in old.items():
                pc = int(pc_key)
                view = IndexedPage(pair, pc)
                baseline_pages = {span: (method, target)
                                  for span in view.step.jp_spans
                                  for method, target in (view.choose(span),) if target is not None}
                counts["baseline_commands"] += 1
                counts["baseline_pages"] += len(baseline_pages)
                row = current.get(pc_key)
                if row is None:
                    counts["withheld_commands"] += 1
                    counts["withheld_pages"] += len(baseline_pages)
                    differences.add(rel)
                    continue
                counts["shared_commands"] += 1
                assert row[:4] == old_row[:4], (rel, pc_key)
                actual = {tuple(m[:2]): ("equal-count" if m[4] == "equal-count" else "conservative",
                                         (row[1], tuple(m[2:4]))) for m in row[4]}
                assert actual == baseline_pages, (rel, pc_key)
                assert [m for m in row[4] if m[4] != "equal-count"] == old_row[4], (rel, pc_key)
                counts["shared_pages"] += len(actual)
                if actual and not measured:
                    request = identity(rel, pair.jp, pc, *next(iter(actual)), fingerprint=jp_sha)
                    for series, repetitions in ((first, 1), (warm, 20)):
                        for _ in range(repetitions):
                            start = perf_counter()
                            result = self.reader.lookup(request)
                            series.append((perf_counter() - start) * 1_000_000)
                            assert isinstance(result, OfficialPage)
                    measured = True
        def timings(samples):
            return {"n": len(samples), "median": round(median(samples), 1),
                    "p95": round(quantiles(samples, n=20)[18], 1)}
        emit(corpus=counts, changed_resources=sorted(differences),
             pair_verification_us=timings(first), cached_lookup_us=timings(warm))

    def compare_instructions(self, decoder):
        totals = Counter()
        differences = Counter()
        sites = set()
        for rel in self.production:
            jp, en = (self.script(rel, english) for english in (False, True))
            for script in (jp, en):
                production = decoder.bind(script.data)
                stream = fileio.FileStream(script.data, encoding="utf8")
                reader = Reader(stream)
                context = DisasmContext(stream)
                noticed = []
                def decode(pc, end):
                    stream.Position = pc
                    reader.edges = []
                    insn = reader.disasmInstruction(context)
                    expected = stream.Position, tuple(reader.edges), bool(insn.flags.endBlock)
                    try:
                        actual = production(pc, end)
                    except Unsupported as exc:
                        noticed.append((pc, str(exc)))
                    else:
                        if actual != expected:
                            noticed.append((pc, "trace-mismatch"))
                    totals["instruction_comparisons"] += 1
                    return expected

                for func in sorted(script.named_code):
                    noticed.clear()
                    try:
                        function = BytecodeScript.function(script, func, decode)
                    except Unsupported:
                        totals["research-withheld-functions"] += 1
                        continue
                    totals["comparable-functions"] += 1
                    if noticed:
                        totals["functions-with-differences"] += 1
                        totals["dialogue-in-functions-with-differences"] += len(function.talks)
                    for pc, reason in noticed:
                        differences[reason] += 1
                        sites.add((rel, "EN" if script is en else "JP", hex(pc)))
        emit(instructions=totals, differences=differences, sites=sorted(sites))

    def check(self, request):
        rel = f"{request['family']}/dat/{request['filename']}"
        span = request["page_start"], request["page_end"]
        result = self.reader.lookup(request)
        pair = self.pair(rel)
        if str(request["pc"]) not in pair.rows:
            assert not isinstance(result, OfficialPage)
            return result.reason, None
        view = IndexedPage(pair, request["pc"])
        prior, expected = view.choose(span)
        if not expected:
            assert not isinstance(result, OfficialPage)
            return result.reason, None
        assert isinstance(result, OfficialPage)
        provenance = result.source
        assert (provenance.pc, (provenance.page_start, provenance.page_end)) == expected
        assert provenance.resource_sha256 == self.baseline.data["resources"][rel][1]
        assert result.text == view.step.read(pair, expected)
        assert result.method == ("inferred" if prior == "equal-count" else prior)
        return result.method, result

    def receipts_19(self, path):
        counts = Counter()
        seen = set()
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if not line.startswith("{"):
                continue
            row = json.loads(line)
            request = row.get("script_identity")
            if not request:
                continue
            key = row["session_id"], row["page_id"]
            if key in seen:
                continue
            seen.add(key)
            disposition, result = self.check(request)
            counts[disposition] += 1
            counts["continuations"] += request["page_start"] > 0
            if result:
                counts["baseline-span-and-text"] += 1
        emit(identity_19=counts)

    def receipts_16(self, path):
        counts = Counter()
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            event = json.loads(line)
            if event["type"] != "display":
                continue
            rel, = event["files"]
            pc, start, end = event["pc"], event["start"], event["end"]
            self.verify_display(rel, pc, start, end, event)
            counts[self.check(identity(rel, self.pair(rel).jp, pc, start, end))[0]] += 1
        emit(reconstructed_identity_16=counts)

    def verify_display(self, rel, pc, start, end, check=None):
        try:
            super().lookup(rel, pc, start, end, check)
        except Unsupported as exc:
            if str(exc) not in VALIDATED_JP:
                raise

    def lookup(self, rel, pc, start, end=None, check=None, details=False):
        self.verify_display(rel, pc, start, end, check)
        disposition, result = self.check(identity(rel, self.pair(rel).jp, pc, start, end))
        if (rel, pc, start) == ("talk/dat/tk_common.dat", 0x39a4c, 0):
            # Previously reviewed localized omission. Check the designated official
            # span and strings without printing either language or opening a later page.
            pair = self.pair(rel)
            length = pair.rows[str(pc)][0]
            selected = selected_page(pair.jp, pc, length, start, end)
            assert result is not None
            assert all(name in selected.text for name in ("トワ", "カイリ"))
            assert all(name not in result.text.lower() for name in ("towa", "kairi"))
            emit(retained_localized_omission="verified")
        return disposition


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("index", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("--decoder", type=Path)
    parser.add_argument("--live19", type=Path)
    parser.add_argument("--live16", type=Path)
    parser.add_argument("--specimens", type=Path)
    args = parser.parse_args()
    compare = Comparison(args.game, args.index, args.baseline)
    compare.compare_corpus()
    if args.decoder:
        compare.compare_instructions(SenScriptsDecoder(args.decoder))
    if args.live19:
        compare.receipts_19(args.live19)
    if args.live16:
        compare.receipts_16(args.live16)
    if args.specimens:
        compare.specimens(args.specimens)


if __name__ == "__main__":
    main()
