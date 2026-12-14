"""Issue 25 entry for the existing fingerprinted capture backend."""

import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from shizuru import overlay_backend
from shizuru.__main__ import main
from shizuru.engines.phyre.sen3.sen3_active import ActivePageDiagnostics, positioning_source


def study_source(**flags):
    if flags != dict(shadow=False, specimens=False, ocr=True):
        raise ValueError("Expected dictionary OCR and no specimen collection")
    name = os.environ["SHIZURU_MOUSE_STUDY"]
    if not re.fullmatch(r"Local\\ShizuruMouse-[a-f0-9-]{36}", name):
        raise ValueError("Missing research session identifier")
    source = positioning_source(**flags)
    marker = "listeners.push(Interceptor.attach(prepare, collectPages));"
    if source.count(marker) != 1:
        raise ValueError("Review the diagnostic attachment for this revision")
    helper = Path(__file__).with_name("recenter.js").read_text(encoding="utf-8")
    return source.replace(marker, f"{helper}\nstudyRecenter(image, listeners, {json.dumps(name)});\n{marker}")


class StudyDiagnostics(ActivePageDiagnostics):
    def handle(self, payload):
        if payload.get("type") == "mouse-study":
            print(json.dumps({**payload, "session_id": self.session_id, "page_at_receipt": self.page_id}),
                  file=sys.stderr, flush=True)
        else:
            super().handle(payload)


if __name__ == "__main__":
    overlay_backend.positioning_source = study_source
    overlay_backend.ActivePageDiagnostics = StudyDiagnostics
    sys.exit(main())
