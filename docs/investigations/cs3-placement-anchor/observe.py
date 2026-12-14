"""Research backend for observe.cjs. Ordinary launchers never import this module."""

import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shizuru import overlay_backend
from shizuru.__main__ import main
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics, positioning_source


def research_source(**flags):
    if flags != dict(shadow=False, specimens=False, ocr=True):
        raise ValueError("The anchor check requires Auto and the collector disabled.")
    source = positioning_source(**flags)
    # Add reads at an existing, successful lookup bind and its existing ownership poll.
    # Refuse a changed baseline. The original origin check needs no extra hook or timer.
    bind = 'sample.lookupOwner = owner;'
    poll = 'if (dismissal.matchesTextbox(owner, sample.page, rsi) && stillPrepared(entry)) return;'
    if source.count(bind) != 1 or source.count(poll) != 1:
        raise ValueError("Review the binding sites for this revision.")
    helper = Path(__file__).with_name("observe.js").read_text(encoding="utf-8")
    source = source.replace(bind, bind + '\n            const probe = anchorProbe(sample, owner, rbp, captureTime);')
    if os.environ.get("SHIZURU_VARIANT10_STUDY") == "1":
        marker = "sample.lookupCursor = rsi;"
        retirement = "clearTimeout(previous.timer);"
        if source.count(marker) != 1 or source.count(retirement) != 1:
            raise ValueError("Review the render-pass observer lifetime.")
        helper += "\n" + Path(__file__).with_name("variant10.js").read_text(encoding="utf-8")
        source = source.replace(marker, marker + """
            sample.stopStudy = observeVariant10(sample, owner, rbp, captureTime,
                () => active === sample && dismissal.matchesTextbox(owner, sample.page, rsi) && stillPrepared(entry));
""").replace(retirement, retirement + '\n              previous.stopStudy?.("retired");')
    return helper + '\n' + source.replace(poll, poll.replace('return;', '{ probe?.(); return; }'))


class ResearchDiagnostics(ActivePageDiagnostics):
    def handle(self, payload):
        super().handle(payload)
        if (payload.get("type") not in {"research-origin", "research-variant10"}
                or self.page_id != payload["pageId"] or not self.ocr):
            return
        # Evidence goes only to the diagnostic log. Never cache or route it to the scene.
        view = self.ocr.viewport.latest(self.ocr.pid)
        capture = self.ocr.capture_ns
        if not (view and capture and int(view["epoch_ns"]) < capture <= int(payload["observedNs"])
                and view["full_client"] and (view["state"], view["Width"], view["Height"]) in {
                    ("fullscreen-window", 1920, 1080), ("windowed", 1920, 1080), ("windowed", 1280, 720)}):
            return
        print(json.dumps({**payload, "session_id": self.session_id, "epoch": view["epoch"],
                          "captured_ns": str(capture), "received_ns": str(perf_counter_ns())}),
              file=sys.stderr, flush=True)


if __name__ == "__main__":
    overlay_backend.ActivePageDiagnostics = ResearchDiagnostics
    overlay_backend.positioning_source = research_source
    sys.exit(main())
