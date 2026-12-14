"""Offline command and page correspondence experiments for Issue #17."""

from functools import lru_cache
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shizuru.engines.phyre.sen3.sen3_correspondence import Comparison as IndependentComparison
from shizuru.engines.phyre.sen3.sen3_correspondence import SELECTOR_IF, shared_blocks, without_menu_label, without_targets
from shizuru.engines.phyre.sen3.sen3_localization_pages import PREFIX, page_match, read_pages


@lru_cache(maxsize=1024)
def binary_layout(raw):
    """Survey ED83 controls and physical delimiters outside the narrow page reader."""
    pos = PREFIX[raw[0]]
    ends, controls = [], set()
    while pos < len(raw):
        byte = raw[pos]
        pos += 1
        if byte >= 0x20:
            continue
        if byte == 0:
            return tuple(ends), controls
        if byte == 2:
            ends.append(pos - PREFIX[raw[0]])
        elif byte not in (1, 3, 0x0b, 0x11):
            controls.add(byte)
        pos += {0x10: 2, 0x17: 2, 0x19: 2, 0x11: 4, 0x12: 4}.get(byte, 0)
    return tuple(ends), controls


class Comparison(IndependentComparison):
    def positional(self, key):
        """Unqualified ceiling experiment for repeated headers in an equal block."""
        if self.baseline.counterpart(key)[1] == "indistinguishable-command":
            return self.baseline.en.talks[key]
        return None
