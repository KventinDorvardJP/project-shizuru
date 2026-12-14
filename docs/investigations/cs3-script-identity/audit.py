"""Audit installed records and private observations. Standard output omits dialogue."""

import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import json
from pathlib import Path
import sys
from time import perf_counter

from scripts import Alignment, PREFIX, Script, Unsupported, correspondence, digest, pages

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shizuru.engines.phyre.sen3.sen3 import IMAGE_SHA256

SITES = {0x3d96e1: 0x22, 0x3e0408: 0x24}


def emit(**event):
    print(json.dumps(event, sort_keys=True), flush=True)


def inventory(root):
    for family in sorted(p for p in root.iterdir() if p.is_dir()):
        files = [{p.name: p for p in (family / loc).glob("*.dat")} for loc in ("dat", "dat_en")]
        jp, en = files
        counts = Counter()
        manifest = []
        for name in sorted(jp.keys() & en.keys()):
            if family.name not in ("scena", "talk"):
                continue
            a, b = Script(jp[name]), Script(en[name])
            counts["internal_names_equal"] += a.name == b.name
            counts["ordered_function_names_equal"] += a.names == b.names
            counts["all_entry_offsets_equal"] += a.starts == b.starts
            counts["same_bytes"] += a.data == b.data
            counts["duplicate_names_jp"] += len(set(a.names)) != len(a.names)
            manifest.append([name, digest(a.data), digest(b.data)])
        emit(family=family.name, jp=len(jp), en=len(en), names_paired=len(jp.keys() & en.keys()),
             header_checks=counts, **({"pair_manifest": digest(json.dumps(manifest).encode())} if manifest else {}))


class Audit:
    def __init__(self, root):
        self.paths = {p.relative_to(root).as_posix(): p for p in root.glob("*/dat/*.dat")}
        self.survey = Counter()
        self.inspected = set()
        self.examples = {}
        self.single_text = defaultdict(set)
        self.voice_commands = Counter()

    @lru_cache(maxsize=40)
    def script(self, rel, english=False):
        path = self.paths[rel]
        if english:
            path = path.parent.parent / "dat_en" / path.name
        if not path.is_file():
            raise Unsupported("resource-missing")
        try:
            return Script(path)
        except (ValueError, IndexError) as exc:
            raise Unsupported("resource-header") from exc

    @lru_cache(maxsize=80)
    def function(self, rel, index):
        jp, en = self.script(rel), self.script(rel, True)
        name = jp.names[index]
        if (jp.name != en.name or not name or jp.names.count(name) != 1 or en.names.count(name) != 1):
            raise Unsupported("script-or-function-name")
        other = en.names.index(name)
        if index not in jp.named_code or other not in en.named_code:
            raise Unsupported("outside-named-code")
        try:
            a, b = jp.function(index), en.function(other)
        except Unsupported:
            raise
        except Exception as exc:
            # Community decoder can reject a function. Never print its operand payload.
            raise Unsupported("instruction-decode-" + type(exc).__name__) from exc
        alignment = Alignment(a, b)
        if (rel, index) not in self.inspected:
            self.inspected.add((rel, index))
            self.survey["function_pairs"] += 1
            self.survey["jp_commands"] += len(a.talks)
            self.survey["en_commands"] += len(b.talks)
            self.survey["command_count_differs"] += len(a.talks) != len(b.talks)
            if len(a.talks) != len(b.talks):
                self.examples.setdefault("different_command_counts", [digest(rel.encode()), index,
                                                                      len(a.talks), len(b.talks)])
            for key, (pc, raw) in a.talks.items():
                translated, method = alignment.counterpart(key)
                self.survey[method] += 1
                if translated is None:
                    continue
                self.survey["same_command_pc"] += pc == translated[0]
                try:
                    jpages, epages = pages(raw), pages(translated[1])
                except (ValueError, IndexError):
                    self.survey["page_decode_abstentions"] += 1
                    continue
                self.survey["different_page_counts"] += len(jpages) != len(epages)
                self.survey["en_fewer_pages"] += len(jpages) > len(epages)
                self.survey["en_more_pages"] += len(jpages) < len(epages)
                self.voice_commands.update({v for p in jpages for v in p.voices if v})
                if len(jpages) == len(epages) == 1:
                    self.single_text[digest(jpages[0].text.encode())].add(digest(epages[0].text.encode()))
                if len(jpages) == len(epages):
                    self.survey["records_with_changed_line_counts"] += any(
                        x.text.count("\n") != y.text.count("\n") for x, y in zip(jpages, epages))
                if len(jpages) != len(epages):
                    direction = "en_fewer" if len(jpages) > len(epages) else "en_more"
                    # Spoiler-free locator, sufficient to reproduce privately.
                    self.examples.setdefault(direction, [digest(rel.encode()), index, pc, translated[0],
                                                         len(jpages), len(epages)])
                for i in range(len(jpages)):
                    self.survey[correspondence(jpages, epages, i)[1]] += 1
        return alignment

    def census(self):
        excluded = Counter()
        for rel in sorted(self.paths):
            if rel.split("/")[0] not in ("scena", "talk"):
                continue
            jp = self.script(rel)
            code = sorted(jp.named_code)
            excluded["unnamed_or_data"] += len(jp.names) - len(code)
            for index in code:
                try:
                    self.function(rel, index)
                except Unsupported as exc:
                    excluded[str(exc)] += 1
        emit(census_exclusions=excluded, counterexamples=self.examples,
             jp_single_texts_with_multiple_en=sum(len(v) > 1 for v in self.single_text.values()),
             nonzero_voice_ids_in_multiple_jp_commands=sum(v > 1 for v in self.voice_commands.values()))

    def lookup(self, rel, pc, start, end=None, check=None, details=False):
        if rel.split("/")[0] not in ("scena", "talk"):
            raise Unsupported("other-script-family")
        jp = self.script(rel)
        index = jp.containing(pc)
        alignment = self.function(rel, index)
        a = alignment.jp
        key = next((k for k, (p, _) in a.talks.items() if p == pc), None)
        if key is None:
            raise Unsupported("pc-is-not-a-decoded-dialogue")
        raw = a.talks[key][1]
        if check and (check["header_sha256"] != jp.header_hash or check["opcode"] != raw[0] or
                      check["record_size"] != len(raw) or check["record_sha256"] != digest(raw)):
            raise Unsupported("receipt-mismatch")
        jpages = pages(raw)
        page = next((i for i, p in enumerate(jpages) if p.start == start and (end is None or p.end == end)), None)
        if page is None:
            raise Unsupported("jp-page-boundary")
        counterpart, method = alignment.counterpart(key)
        if counterpart is None:
            raise Unsupported(method)
        en_pc, en_raw = counterpart
        try:
            epages = pages(en_raw)
            mapped, decision = correspondence(jpages, epages, page)
        except (Unsupported, UnicodeDecodeError):
            epages, mapped, decision = [], None, "en-pages-unsupported"
        if details:
            emit(file=rel, jp_pc=pc, en_pc=en_pc, function_index=index, block=key[0],
                 instruction_in_block=key[1], command=method, jp_page=page, en_page=mapped,
                 pages=[len(jpages), len(epages)], decision=decision, en_record_sha256=digest(en_raw),
                 en_page_sha256=None if mapped is None else digest(epages[mapped].text.encode()))
        return decision

    def live(self, path):
        results = Counter()
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            event = json.loads(line)
            if event["type"] != "display":
                if event["type"] == "abstain":
                    results["observer-abstention"] += 1
                continue
            if (not event["current"] or len(event["files"]) != 1 or
                    not event["start"] <= event["cursor"] < event["end"] - 1):
                results["unbound"] += 1
                continue
            try:
                results[self.lookup(event["files"][0], event["pc"], event["start"], event["end"],
                                    event, details=True)] += 1
            except UnicodeDecodeError:
                results["page-encoding"] += 1
            except (Unsupported, KeyError) as exc:
                results[str(exc)] += 1
        emit(live=results)

    def specimens(self, directory):
        samples, results = defaultdict(list), Counter()
        by_opcode = defaultdict(Counter)
        seen = set()
        for path in sorted(directory.glob("*.json.gz")):
            with gzip.open(path, "rt", encoding="utf8") as stream:
                obj = json.load(stream)
            n, session = obj["native"], obj["session"]
            identity = session["session_id"], n["record_id"]
            if identity in seen:
                continue
            seen.add(identity)
            pre, buf, disp = n["preparation"], n["prepared"], n["display"]
            span, opcode = buf["span"], SITES.get(pre["site_rva"])
            if (obj["schema"] != "shizuru.cs3-native-specimen" or session["executable_sha256"] != IMAGE_SHA256
                    or not opcode or not disp or not span or buf["state"] != "observed"):
                results["incomplete"] += 1
                continue
            data = bytes.fromhex(buf["hex"])
            source = int(pre["source"], 16)
            if (not data or span["boundary"] != 2 or data[-1] != 2 or buf["end"] != span["end"] or
                    buf["end"] - buf["start"] != len(data) or int(buf["address"],16) != source + buf["start"] or
                    int(disp["cursor"],16) != source + disp["source_offset"] or
                    not span["start"] <= disp["source_offset"] < span["end"] - 1):
                results["unbound"] += 1
                continue
            samples[data].append((opcode, buf["start"], span["start"], span["end"]))
        # Private JP bytes supply an independent retrospective cross-check. Search every family.
        # These records do not contain a VM PC. A unique hit remains retrospective evidence.
        hits = defaultdict(list)
        for rel, path in self.paths.items():
            data = path.read_bytes()
            for sample in samples:
                pos = data.find(sample)
                while pos != -1:
                    if len(hits[sample]) < 128:
                        hits[sample].append((rel, pos))
                    else:
                        break
                    pos = data.find(sample, pos + 1)
        for sample, occurrences in samples.items():
            for opcode, off, start, end in occurrences:
                candidates = []
                if len(hits[sample]) < 128:
                    for rel, pos in hits[sample]:
                        pc = pos - off - PREFIX[opcode]
                        if pc < 0:
                            continue
                        with self.paths[rel].open("rb") as stream:
                            stream.seek(pc)
                            if stream.read(1) == bytes([opcode]):
                                candidates.append((rel, pc))
                if len(candidates) != 1:
                    reason = ("jp-hit-cap" if len(hits[sample]) >= 128 else
                              "jp-ambiguous" if candidates else "jp-absent")
                    results[reason] += 1
                    by_opcode[hex(opcode)][reason] += 1
                    continue
                try:
                    outcome = self.lookup(*candidates[0], start, end)
                except (Unsupported, UnicodeDecodeError) as exc:
                    outcome = str(exc) if isinstance(exc, Unsupported) else "page-encoding"
                results[outcome] += 1
                by_opcode[hex(opcode)][outcome] += 1
        emit(specimens=results, occurrences=len(seen), by_opcode=by_opcode, distinct_byte_slices=len(samples))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="installed data/scripts")
    parser.add_argument("--live", type=Path, help="private observer JSON Lines")
    parser.add_argument("--specimens", type=Path)
    parser.add_argument("--examples", action="store_true", help="recompute reported examples from installed files")
    parser.add_argument("--census", action="store_true", help="compare named scena/talk code functions")
    args = parser.parse_args()
    if not (args.root / "scena/dat").is_dir():
        parser.error("expected the installed data/scripts directory")
    start = perf_counter()
    inventory(args.root)
    audit = Audit(args.root)
    if args.live:
        audit.live(args.live)
    if args.examples:
        for opcode, operand in [(0x22, 0xc33a), (0x24, 0x46eb), (0x24, 0x4758)]:
            audit.lookup("scena/dat/t2200.dat", operand-PREFIX[opcode], 0, details=True)
        for name, pc, starts in [("tk_tita", 0x6254, (0, 65)), ("tk_tita", 0x630b, (0,)),
                                 ("tk_fredy", 0x27b2, (0, 83)), ("tk_sandy", 0x33aa, (0,))]:
            for offset in starts:
                audit.lookup(f"talk/dat/{name}.dat", pc, offset, details=True)
    if args.specimens:
        audit.specimens(args.specimens)
    if args.census:
        audit.census()
    emit(touched_functions=audit.survey, elapsed_seconds=round(perf_counter()-start, 3))


if __name__ == "__main__":
    main()
