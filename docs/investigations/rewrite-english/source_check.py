"""Cross-check compiled record locators against embedded .ss source lines, in memory only."""

import argparse
import json
from pathlib import Path, PureWindowsPath

from siglus_ssu import common, pck

from offline import Pair
from replay import occurrence


def audit(package, locators):
    # Parse the source trailer independently of the runtime's compiled scene data.
    entries = pck._pck_original_source_entries(package._blob, package.header)
    ids = pck._scene_script_id_map(entries)
    by_name = {}
    for filename, _, _, data in entries:
        path = PureWindowsPath(filename)
        if path.suffix.lower() == ".ss" and path.stem in package.slots:
            if path.stem in by_name:
                raise ValueError("Ambiguous source file")
            by_name[path.stem] = data

    observed = checked = 0
    for slot, group in locators.items():
        raw = by_name[package.names[slot]]
        lines = common.decode_text_auto(raw, stop_at_dos_eof=True, allow_invalid=True)[0].splitlines()
        scene = package.scene(slot)
        for item in group:
            observed += 1
            literal = scene.strings[item.string_id]
            escaped = literal.replace("\\", "\\\\").replace('"', '\\"')
            line = lines[item.line - 1]
            if literal and (literal in line or escaped in line) and line.rstrip().endswith("R"):
                checked += 1
    found = {name: pck._scene_script_id_get(ids, name + ".ss") for name in package.names}
    found = {name: script_id for name, script_id in found.items() if script_id is not None}
    return found, dict(source_entries=len(entries), ids=len(found), distinct_ids=len(set(found.values())),
                       records=observed, literal_on_line_ending_R=checked)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("observations", type=Path, nargs="*")
    args = parser.parse_args()
    pair = Pair(args.game / "Scene.pck", args.game / "SceneEN.pck")
    jp, en = {}, {}
    for path in args.observations:
        with path.open(encoding="utf-8-sig") as rows:
            for row in rows:
                key = occurrence(json.loads(row))
                peer = pair.resolve(key).english
                if peer:  # Includes record-only metadata. No display eligibility is inferred.
                    jp.setdefault(key.scene, []).append(key)
                    en.setdefault(peer.scene, []).append(peer)
    left, a = audit(pair.jp, jp)
    right, b = audit(pair.en, en)
    shared = left.keys() & right.keys()
    print(json.dumps(dict(jp=a, en=b, common_ids_by_name=len(shared),
                          agreeing_ids=sum(left[n] == right[n] for n in shared))))


if __name__ == "__main__":
    main()
