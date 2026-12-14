"""Synthetic inputs only. Run with the repository and research reader on PYTHONPATH."""

from contextlib import redirect_stderr
from hashlib import sha256
import io
import json
import struct
import unittest
from unittest.mock import Mock

from live import Observation, same_literal, source
from offline import Resolution
from offline_format import Record
from replay import replay


def example():
    scene = bytearray(192)
    struct.pack_into("<6I", scene, 0, 132, 156, 20, 132, 2, 148)
    struct.pack_into("<2I", scene, 124, 188, 1)
    struct.pack_into("<2I", scene, 140, 0, 3)
    struct.pack_into("<3H", scene, 148, *(ord(ch) ^ 0x7087 for ch in "abc"))
    struct.pack_into("<BiiBi", scene, 156, 2, 20, 1, 49, 0)
    struct.pack_into("<I", scene, 188, 8)
    key = dict(page=1, scene=0, pc=9, stringId=1, readFlag=0, line=8, stringOffset=0,
               units=3, sceneBytes=len(scene), sceneSha256=sha256(scene).hexdigest(), prefixSha256="0" * 64)
    return scene, key


class ProbeTest(unittest.TestCase):
    def test_script_and_source(self):
        self.assertEqual(source().count("identity: rewriteIdentity(context, page)"), 1)
        scene, key = example()
        self.assertTrue(same_literal(scene, key, "abc"))
        for body in ("ab", "abcX", "a\nbc", "abd"):
            self.assertFalse(same_literal(scene, key, body))
        for name in ("pc", "stringId", "readFlag", "line", "stringOffset", "units", "sceneBytes"):
            self.assertFalse(same_literal(scene, {**key, name: 5}, "abc"))
        scene[0] ^= 1
        self.assertFalse(same_literal(scene, key, "abc"))

    def test_complete_current_map_once_only(self):
        scene, key = example()
        output = []
        probe = Observation(lambda slot: scene, output.append)
        cells = [{"y": y} for y in [10, 10, 40]]

        def send(kind, page, **detail):
            probe.handle(dict(type=kind, page=page, **detail))

        with redirect_stderr(io.StringIO()):
            for page in range(1, 6):
                send("rewrite-start", page, identity={**key, "page": page})
                send("dialogue", page, text="xyz" if page == 2 else "abc")
                if page == 1:
                    send("rewrite-clear", page)
                if page == 3:
                    continue
                send("rewrite-map", page - 1, cells=cells)
                send("rewrite-map", page, cells=cells)
                send("rewrite-map", page, cells=cells)
        self.assertEqual(output, [dict(key, page=i, rows=2) for i in (4, 5)])

    def test_replay_output_never_includes_body_or_confuses_record_with_page(self):
        _, key = example()
        record = Record(4, 6, 8, 10, 12, 14, 16)
        pair = Mock()
        pair.resolve.side_effect = [
            Resolution("unique-voice", english=record, english_text="private"),
            Resolution(None, "unknown boundary", record),
        ]
        result = replay(pair, dict(key, rows=1))
        self.assertTrue(result["retrieved"])
        self.assertNotIn("private", json.dumps(result))
        withheld = replay(pair, dict(key, rows=1))
        self.assertFalse(withheld["retrieved"])
        self.assertEqual(withheld["en_record"]["pc"], 6)


if __name__ == "__main__":
    unittest.main()
