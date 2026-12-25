"""Use the Rewrite+ diagnostic's qualified client cells in the Electron overlay."""

import json
from contextlib import contextmanager
from threading import Thread
from uuid import uuid4

from shizuru.capture import status
from . import rewrite
from .diagnostics import Diagnostics


class RewriteOverlay:
    def __init__(self, *, logging, lookup):
        self.logging = logging
        self.lookup = lookup
        self.current = None

    def viewport(self, snapshot):
        # The stdin reader spans attachments. Route only to the exact session,
        # even if a new game process reuses an old PID or the same HWND.
        current = self.current
        if current is None:
            return
        session_id, diagnostic = current
        if snapshot.get("session_id") != session_id:
            return
        fields = ("pid", "revision", "epoch", "Width", "Height")
        if any(type(snapshot.get(key)) is not int for key in fields):
            return
        hwnd = snapshot.get("hwnd")
        if (snapshot["revision"] <= 0 or not isinstance(snapshot.get("State"), str) or
                not isinstance(hwnd, str) or not hwnd.isascii() or not hwnd.isdigit()):
            return
        diagnostic.viewport(snapshot)

    @contextmanager
    def session(self, pid, image, *, emit, subtitles=None):
        session_id = uuid4().hex
        identity = {"session_id": session_id, "pid": pid, "game": rewrite.GAME_ID}
        if self.logging:
            identity.update(executable=rewrite.IMAGE_NAME, executable_sha256=rewrite.IMAGE_SHA256)

        def publish(state, page, epoch, *, native_identity=None, identity_timing=None, **detail):
            if subtitles and state == "invalidated":
                subtitles.retire(page)
            event = dict(type="active-page", state=state, session_id=session_id, page_id=page.number,
                         viewport_epoch=epoch, **detail)
            if state != "invalidated":
                event["at"] = page.at
            if state in ("sampled", "renewed"):
                event["position_revision"] = 1
            if state == "renewed":
                # Refresh the original sample without resending any cells or text.
                if subtitles:
                    subtitles.sample(page, epoch, native_identity, identity_timing)
                emit(event)
                return
            if state == "sampled":
                event.update(position_source="native", dismissal_bound=True)
            summary = json.dumps(dict(event, cell_count=len(page.cells)))
            if self.logging:
                event["terminal_diagnostic"] = summary
            if state == "sampled":
                event["cells"] = [dict(index=i, x=x, y=y, width=w, height=h)
                                  for i, (x, y, w, h) in enumerate(page.cells)]
                if self.lookup:
                    event["lookup_text"] = page.text
            emit(event, final=state == "invalidated")
            if subtitles and state == "sampled":
                subtitles.sample(page, epoch, native_identity, identity_timing)
            if not self.logging:
                status(summary)

        diagnostic = Diagnostics(pid, revision=None, publish=publish, session_id=session_id)
        monitor = Thread(target=diagnostic.monitor_expiry, name="rewrite-expiry", daemon=True)
        monitor.start()
        self.current = session_id, diagnostic
        try:
            if subtitles:
                subtitles.prepare(session_id)
            emit({"type": "session-start", **identity})
            if subtitles:
                subtitles.attach(image)
            yield diagnostic
        finally:
            self.current = None
            diagnostic.clear()
            if subtitles:
                subtitles.detach()
            monitor.join()
            emit({"type": "session-end", **identity}, final=True)
