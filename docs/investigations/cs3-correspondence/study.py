"""Compare Issue #16 and #17 on the same installed resources. Output is spoiler-safe."""

import argparse
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from statistics import median
from time import perf_counter
import json

from alignment import Comparison, binary_layout, page_match, read_pages, without_targets
from audit import Audit, IMAGE_SHA256, emit
from index import Index, write
from scripts import Unsupported, correspondence, digest, voice_sequence


MANIFESTS = {
    "scena": "dc154682e645e08742a6082317b75cabed9e028c085eab01feca8d2869e23be2",
    "talk": "fd57edb6263793ac5c928c4d672a9dfad2bbd1def9797c5ccafa1f9712fdc10e",
}


class Study(Audit):
    def __init__(self, root):
        super().__init__(root)
        self.resources = {}
        self.counts = defaultdict(Counter)
        self.comparisons = Counter()
        self.loaded_index = None

    def study_function(self, original, rows):
        comparison = Comparison(original.jp, original.en)
        self.counts["evidence"].update(comparison.evidence)
        if not original.jp.talks:
            return
        changed_blocks = set()
        for key, (pc, raw) in original.jp.talks.items():
            old, old_method = original.counterpart(key)
            new, new_method = comparison.counterpart(key)
            self.counts["commands"][new_method] += 1
            if old is not None and old != new:
                raise AssertionError("baseline command changed")
            if old is None and new is not None:
                self.counts["recoveries"][f"{old_method} / {new_method}"] += 1
            pos = comparison.positional(key)
            if pos is not None:
                self.counts["positional_only"]["candidate_commands"] += 1
                a, b = voice_sequence(raw), voice_sequence(pos[1])
                if a is None or b is None:
                    self.counts["positional_only"]["unreadable_voice_metadata"] += 1
            if old_method == "target-block-differs":
                changed_blocks.add(key[0])
            ends, controls = binary_layout(raw)
            jpages = read_pages(raw)
            self.counts["denominator"]["jp_02_tokens"] += len(ends)
            if jpages is None:
                self.counts["denominator"]["unsupported_jp_commands"] += 1
                self.counts["denominator"]["unsupported_jp_02_tokens"] += len(ends)
                self.counts["unsupported_jp_controls"].update(hex(c) for c in controls)
                if not controls:
                    self.counts["unsupported_jp_controls"]["shape-or-empty"] += 1
            else:
                self.counts["denominator"]["readable_jp_pages"] += len(jpages)
            if new is None:
                self.counts["pages"]["command-unmapped"] += len(jpages or ())
                continue
            en_pc, en_raw = new
            mappings = self.compare_pages(en_raw, jpages, old is not None)
            rows[str(pc)] = [len(raw), en_pc, len(en_raw), new_method, mappings]
        if not original.same_graph:
            jgraph, egraph = original.jp.graph, original.en.graph
            if len(jgraph) != len(egraph):
                cause = "different-block-count"
                self.counts["graph_block_count_delta_en_minus_jp"][len(egraph) - len(jgraph)] += 1
            elif [without_targets(x) for x, _ in jgraph] != [without_targets(x) for x, _ in egraph]:
                cause = "different-ordered-branch-or-end-token"
            else:
                cause = "same-ordered-tokens-different-edges"
            self.counts["changed_graph_functions"][cause] += 1
            self.counts["changed_graph_commands"][cause] += len(original.jp.talks)
            self.counts["changed_graph_functions"]["same-dialogue-count"] += (
                len(original.jp.talks) == len(original.en.talks))
        for block in sorted(changed_blocks):
            a, b = original.jp.blocks[block], original.en.blocks[block]
            matcher = SequenceMatcher(a=a, b=b, autojunk=False)
            self.counts["changed_target_blocks"]["blocks"] += 1
            for kind, j0, j1, e0, e1 in matcher.get_opcodes():
                if kind != "equal":
                    for label, tokens in (("jp", a[j0:j1]), ("en", b[e0:e1])):
                        self.counts["differing_block_opcodes"].update(f"{label} {t[0][0]:02x}" for t in tokens)

    def compare_pages(self, en_raw, jp, had_old):
        en = read_pages(en_raw)
        if jp is None or en is None:
            reason = "either_control_or_shape_unsupported"
            self.counts["mapped_record_layouts"][reason] += 1
            if jp is not None:
                self.counts["pages"]["en-pages-unsupported"] += len(jp)
            return []
        self.counts["mapped_record_layouts"]["page_counts_differ"] += len(jp) != len(en)
        self.counts["mapped_record_layouts"]["line_counts_differ"] += len(jp) == len(en) and any(
            a.text.count("\n") != b.text.count("\n") for a, b in zip(jp, en))
        mappings = []
        for i, p in enumerate(jp):
            mapped, method = page_match(jp, en, i)
            self.counts["pages"][method] += 1
            if had_old:
                old, old_method = correspondence(jp, en, i)
                self.counts["baseline_pages"][old_method] += 1
                if old is not None and old != mapped:
                    raise AssertionError("baseline page changed")
            if mapped is not None:
                e = en[mapped]
                mappings.append([p.start, p.end, e.start, e.end, method])
            elif len(jp) == len(en):
                self.counts["positional_only"]["equal_count_unmapped_pages"] += 1
        return mappings

    def build(self):
        excluded = Counter()
        manifests = defaultdict(list)
        for rel in sorted(self.paths):
            family = rel.split("/")[0]
            if family not in MANIFESTS:
                continue
            jp, en = self.script(rel), self.script(rel, True)
            jp_sha, en_sha = digest(jp.data), digest(en.data)
            manifests[family].append([self.paths[rel].name, jp_sha, en_sha])
            rows = {}
            code = sorted(jp.named_code)
            excluded["unnamed_or_data"] += len(jp.names) - len(code)
            for i in code:
                try:
                    original = self.function(rel, i)
                except Unsupported as exc:
                    excluded[str(exc)] += 1
                    continue
                self.study_function(original, rows)
            self.resources[rel] = [jp_sha, en_sha, rows]
        observed = {family: digest(json.dumps(m).encode()) for family, m in manifests.items()}
        if observed != MANIFESTS:
            raise Unsupported("installed-script-pairs-differ-from-issue-16")
        emit(excluded=excluded, manifests=observed, resource_pairs=len(self.resources),
             baseline=self.survey, **self.counts)

    def lookup(self, rel, pc, start, end=None, check=None, details=False):
        # Reuse #16's archived/live JP binding, including its conservative failure paths.
        try:
            old = super().lookup(rel, pc, start, end, check)
        except Unsupported as exc:
            old = str(exc)
            if old not in ("indistinguishable-command", "control-flow-differs", "target-block-differs",
                           "voice-sequence-conflict"):
                raise
        entry = self.resources[rel][2].get(str(pc))
        if entry is None:
            return old
        mappings = [m for m in entry[4] if m[0] == start and end in (None, m[1])]
        decision = mappings[0][4] if mappings else (old if old == "en-pages-unsupported" else "record-only")
        page_digest = None
        if mappings and self.loaded_index is not None:
            pair = self.loaded_index.verify_pair(rel, digest(self.script(rel).data))
            text, command_method, page_method = pair.page(pc, *mappings[0][:2])
            if (command_method, page_method) != (entry[3], decision):
                raise AssertionError("replayed index differs from the in-memory decision")
            page_digest = digest(text.encode())
        self.comparisons[old, decision] += 1
        if details:
            emit(receipt={"result": decision, "baseline": old, "command_method": entry[3],
                          "english_pc_matches_issue_16": self.english_pc_matches(rel, pc, entry[1]),
                          "indexed_english_page_sha256": page_digest})
        return decision

    def english_pc_matches(self, rel, pc, en_pc):
        original = self.function(rel, self.script(rel).containing(pc))
        key = next(k for k, (offset, _) in original.jp.talks.items() if offset == pc)
        old, _ = original.counterpart(key)
        return old is not None and old[0] == en_pc

    def transitions(self):
        changes = {f"{a} / {b}": n for (a, b), n in self.comparisons.items()}
        self.comparisons.clear()
        return changes


def timings(index, study):
    cold, warm = [], []
    resources = 0
    for rel, (jp_sha, _, rows) in study.resources.items():
        sample = next(((pc, mappings[0][:2]) for pc, (*_, mappings) in rows.items() if mappings), None)
        if sample is None:
            continue
        pc, (start, end) = sample
        before = perf_counter()
        pair = index.verify_pair(rel, jp_sha)
        result = pair.page(int(pc), start, end)
        cold.append(perf_counter() - before)
        assert result[0]
        resources += 1
        for _ in range(20):
            before = perf_counter()
            pair.page(int(pc), start, end)
            warm.append(perf_counter() - before)

    def summarize(times):
        return {"median_us": round(median(times) * 1e6, 2), "p95_us": round(sorted(times)[int(.95 * len(times))] * 1e6, 2)}

    emit(lookup_resources=resources, first_lookup_with_resource_hashes=summarize(cold),
         verified_snapshot_lookup=summarize(warm))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path, help="installed game directory")
    parser.add_argument("index", type=Path, help="private .local/*.json.gz index")
    parser.add_argument("--live", type=Path, help="retained Issue #16 private display receipts")
    parser.add_argument("--specimens", type=Path, help="retained private native specimens")
    args = parser.parse_args()
    exe = args.game / "bin/x64/ed8_3_PC_JP.exe"
    if not exe.is_file() or digest(exe.read_bytes()) != IMAGE_SHA256:
        parser.error("expected the #16 fingerprinted Japanese executable")
    start = perf_counter()
    root = args.game / "data/scripts"
    study = Study(root)
    study.build()
    built = perf_counter()
    write(args.index, IMAGE_SHA256, study.resources)
    written = perf_counter()
    index = Index(args.index, root, IMAGE_SHA256)
    study.loaded_index = index
    emit(build_seconds=round(built - start, 3), write_seconds=round(written - built, 3),
         load_ms=round((perf_counter() - written) * 1e3, 2), index_bytes=args.index.stat().st_size)
    timings(index, study)
    if args.live:
        study.live(args.live)
        emit(live_transitions=study.transitions())
    if args.specimens:
        study.specimens(args.specimens)
        emit(specimen_transitions=study.transitions())


if __name__ == "__main__":
    main()
