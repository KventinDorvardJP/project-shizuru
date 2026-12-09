"""Compare #17 page and sequence policies. Standard output contains no dialogue."""

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from time import perf_counter
import json

from execution_followup import Display, IndexedPage, STRAIGHT, SequenceReader, windows
from index import Index
from study import MANIFESTS
from audit import Audit, IMAGE_SHA256, emit
from scripts import Unsupported, digest, pages


VALIDATED_JP = {"indistinguishable-command", "control-flow-differs", "target-block-differs", "voice-sequence-conflict"}


class Replay(Audit):
    def __init__(self, root, index):
        super().__init__(root)
        self.index = index
        self.offline = {}
        self.by_function = defaultdict(dict)
        self.sequence = SequenceReader(self.by_function)
        self.archive = Counter()
        self.seen_unvoiced = defaultdict(set)

    @lru_cache(maxsize=20)
    def pair(self, rel):
        return self.index.verify_pair(rel, digest(self.script(rel).data))

    def census_followup(self):
        counts, exclusions, voice_checks, seq = (Counter() for _ in range(4))
        manifests = defaultdict(list)
        for rel, (jp_sha, en_sha, rows) in sorted(self.index.data["resources"].items()):
            manifests[rel.split("/")[0]].append([self.paths[rel].name, jp_sha, en_sha])
            pair = self.pair(rel)
            for pc in pair.rows:
                view = IndexedPage(pair, int(pc))
                counts["indexed_commands"] += 1
                counts[view.policy + "-commands"] += 1
                for span in view.step.jp_spans:
                    counts[view.choose(span)[0] + "-pages"] += 1
                if view.jp and view.en and len(view.jp) == len(view.en):
                    self.check_voice_anchors(view, voice_checks)
            jp = self.script(rel)
            exclusions["unnamed_or_data"] += len(jp.names) - len(jp.named_code)
            for i in sorted(jp.named_code):
                try:
                    fn = self.function(rel, i)
                except Unsupported as exc:
                    exclusions[str(exc)] += 1
                    continue
                counts["jp_commands"] += len(fn.jp.talks)
                # The #17 denominator includes readable pages of unmapped commands.
                for _, (_, raw) in fn.jp.talks.items():
                    try:
                        counts["readable_jp_pages"] += len(pages(raw))
                    except ValueError:
                        counts["unreadable_jp_commands"] += 1
                for run in windows(fn, rows):
                    self.by_function[rel, i][run[0].pc] = run
                    for step in run[1:-1]:
                        if (rel, step.pc) in self.offline:
                            raise AssertionError("overlapping offline gap windows")
                        self.offline[rel, step.pc] = step
                    self.constructed_replay(rel, i, pair, run, seq)
        observed = {family: digest(json.dumps(m).encode()) for family, m in manifests.items()}
        if observed != MANIFESTS:
            raise Unsupported("indexed-pairs-differ-from-issue-17")
        seq["offline_commands"] = len(self.offline)
        seq["offline_pages"] = sum(len(step.jp_spans) for step in self.offline.values())
        emit(corpus=counts, exclusions=exclusions, heldout_page_voice=voice_checks, constructed_sequences=seq)

    @staticmethod
    def check_voice_anchors(view, counts):
        jp, en = [[p.voices[0] if len(p.voices) == 1 and p.leading_voice else 0 for p in side]
                  for side in (view.jp, view.en)]
        jc, ec = Counter(jp), Counter(en)
        for i, key in enumerate(jp):
            if key and jc[key] == ec[key] == 1:
                counts["same_ordinal" if en.index(key) == i else "different_ordinal"] += 1

    def constructed_replay(self, rel, function, pair, run, counts):
        self.sequence.reset()
        counts["windows"] += 1
        counts[rel.split("/")[0] + "_windows"] += 1
        counts[f"gap_{len(run) - 2}"] += 1
        for generation, step in enumerate(run, 1):
            for span in step.jp_spans:
                event = Display((rel, function, "constructed"), generation, step.pc, span)
                outcome, mapping = self.sequence.observe(event)
                offline = self.offline.get((rel, step.pc))
                if (offline.mapping(span) if offline else None) != mapping:
                    raise AssertionError("offline and sequential mappings disagree on a complete constructed window")
                if outcome == "sequence-inferred":
                    step.read(pair, mapping)
                    counts["sequential_pages"] += 1
            if (rel, step.pc) in self.offline:
                counts["sequential_commands"] += 1

    def verify_display(self, rel, pc, start, end, check=None):
        try:
            super().lookup(rel, pc, start, end, check)
        except Unsupported as exc:
            if str(exc) not in VALIDATED_JP:
                raise

    def dispositions(self, rel, pc, span, seq, counts, *, receipt=False):
        pair = self.pair(rel)
        step = self.offline.get((rel, pc))
        if str(pc) in pair.rows:
            view = IndexedPage(pair, pc)
            counts["indexed_command"] += 1
            decision, mapping = view.choose(span)
            counts[decision] += 1
            if mapping is not None:
                text = view.step.read(pair, mapping)
                if decision == "conservative" and text != pair.page(pc, *span)[0]:
                    raise AssertionError("conservative page changed")
                if receipt:
                    emit(retained_page={"method": decision, "sha256": digest(text.encode())})
            return view, decision
        if step and span in step.jp_spans:
            counts["offline_window_candidate"] += 1
            if seq is not None:
                if seq != step.mapping(span):
                    raise AssertionError("sequential mapping differs from offline bracket")
                counts["sequential_window_candidate"] += 1
        counts["command-unmapped"] += 1
        return None, "command-unmapped"

    def lookup(self, rel, pc, start, end=None, check=None, details=False):
        # The inherited specimen audit supplies a retrospective exact JP byte match.
        self.verify_display(rel, pc, start, end, check)
        self.sequence.reset()
        function = self.script(rel).containing(pc)
        span = start, end
        _, seq = self.sequence.observe(Display((rel, function, "isolated-specimen"), 1, pc, span))
        view, outcome = self.dispositions(rel, pc, span, seq, self.archive)
        if view and outcome == "equal-count" and all(not p.voices for p in (*view.jp, *view.en)):
            self.seen_unvoiced[rel, pc].add(span)
        return outcome

    def review_inventory(self):
        # Only aggregate metadata and first-page locators are emitted.
        counts, samples = Counter(), []
        for (rel, pc), seen in sorted(self.seen_unvoiced.items()):
            view = IndexedPage(self.pair(rel), pc)
            counts["unique_commands"] += 1
            counts["unique_pages"] += len(seen)
            if seen == set(view.step.jp_spans) and len(seen) > 1:
                counts["complete_commands"] += 1
            if view.step.jp_spans[0] in seen:
                samples.append([rel, pc, view.step.en_pc, len(view.step.jp_spans), len(seen)])
        emit(archived=self.archive, unvoiced_review=counts, first_page_review_locators=samples)

    def live_followup(self, path):
        counts = Counter()
        self.sequence.reset()
        previous = None
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            event = json.loads(line)
            if event["type"] != "display":
                self.sequence.reset()
                previous = None
                continue
            if (not event["current"] or len(event["files"]) != 1 or
                    not event["start"] <= event["cursor"] < event["end"] - 1):
                self.sequence.reset()
                previous = None
                counts["unbound"] += 1
                continue
            rel, pc = event["files"][0], event["pc"]
            span = event["start"], event["end"]
            try:
                self.verify_display(rel, pc, *span, event)
            except (Unsupported, UnicodeDecodeError, KeyError):
                self.sequence.reset()
                previous = None
                counts["receipt_rejected"] += 1
                continue
            function = self.script(rel).containing(pc)
            receipt = Display((rel, function, event["vm"], event["base"], event.get("thread")),
                              event["generation"], pc, span)
            if previous:
                if receipt.scope != previous.scope:
                    counts["scope_changes"] += 1
                elif pc == previous.pc and receipt.generation == previous.generation:
                    counts["same_command_page_steps"] += 1
                else:
                    counts["same_scope_command_steps"] += 1
                    fn = self.function(rel, function).jp
                    keys = [key for key, (offset, _) in fn.talks.items() if offset in (previous.pc, pc)]
                    if len(keys) == 2:
                        a, b = keys
                        if (a[0] == b[0] and fn.talks[a][0] == previous.pc and not any(a < k < b for k in fn.talks)
                                and receipt.generation == previous.generation + 1):
                            counts["same_block_next_command"] += 1
                            if all(t[0][0] in STRAIGHT and not t[1] for t in fn.blocks[a[0]][a[1] + 1:b[1]]):
                                counts["eligible_straight_command_step"] += 1
            previous = receipt
            outcome, seq = self.sequence.observe(receipt)
            counts["reader_" + outcome] += 1
            self.dispositions(rel, pc, span, seq, counts, receipt=True)
        emit(retained_live=counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("index", type=Path, help="private conservative #17 metadata index")
    parser.add_argument("--live", type=Path, help="retained Issue #16 receipts")
    parser.add_argument("--specimens", type=Path, help="private retrospective archived specimens")
    args = parser.parse_args()
    exe = args.game / "bin/x64/ed8_3_PC_JP.exe"
    if not exe.is_file() or digest(exe.read_bytes()) != IMAGE_SHA256:
        parser.error("expected the #16 fingerprinted Japanese executable")
    start = perf_counter()
    root = args.game / "data/scripts"
    run = Replay(root, Index(args.index, root, IMAGE_SHA256))
    run.census_followup()
    emit(census_seconds=round(perf_counter() - start, 3))
    if args.live:
        run.live_followup(args.live)
    if args.specimens:
        run.specimens(args.specimens)
        run.review_inventory()


if __name__ == "__main__":
    main()
