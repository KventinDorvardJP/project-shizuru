"""One-occurrence system-window research backend for the ordinary overlay."""

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT))
from shizuru import overlay_backend
from shizuru.engines.phyre.sen3 import sen3
from shizuru.__main__ import main
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics, positioning_source


def research_source(**flags):
    if flags.get("specimens") or flags.get("shadow") or not flags.get("ocr"):
        raise ValueError("Use the documented collection-off lookup configuration.")
    source = positioning_source(**flags)
    prepare = "specimens?.prepare(this.context.r8, this.context.rip, this.threadId)"
    if source.count(prepare) != 1:
        raise ValueError("Review the preparation callback for this revision.")
    source = source.replace(prepare, "specimens?.prepare(this.context, this.threadId)")
    helpers, marker, _ = sen3.SCRIPT.with_name("sen3_specimens.js").read_text(encoding="utf-8").partition(
        "function specimenLedger()")
    if not marker:
        raise ValueError("Review the bounded draw operand reader for this revision.")
    return helpers + (HERE / "observe.js").read_text(encoding="utf-8") + "\n" + source


class ResearchDiagnostics(ActivePageDiagnostics):
    def handle(self, payload):
        if payload.get("type") != "system-observation":
            return super().handle(payload)
        directory = ROOT / ".local" / "i37"
        directory.mkdir(parents=True, exist_ok=True)
        event = {**payload, "session_id": self.session_id, "host_page_id": self.page_id,
                 "viewport": self.ocr.viewport.latest(self.ocr.pid) if self.ocr else None}
        with (directory / f"{self.session_id}.jsonl").open("a", encoding="utf-8") as out:
            print(json.dumps(event, allow_nan=False), file=out)
        print(f"system-window: {payload['event']} p{payload['pageId']} seq={payload['seq']}", file=sys.stderr,
              flush=True)


if __name__ == "__main__":
    overlay_backend.ActivePageDiagnostics = ResearchDiagnostics
    overlay_backend.positioning_source = research_source
    sys.exit(main())
