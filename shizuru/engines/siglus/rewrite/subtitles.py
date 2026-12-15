"""Bind official output to one verified, fully revealed Rewrite+ occurrence."""

import ctypes
import mmap
from threading import Lock
from time import perf_counter

from shizuru.translation import PageTranslations, ProviderUnavailable


def _elapsed(start):
    return round((perf_counter() - start) * 1000, 3)


class RewriteSubtitles:
    """One latest-request worker across attachments, one display permit per session."""

    def __init__(self, emit, policy):
        self.emit = emit
        self.policy = policy
        self.lock = Lock()
        self.mapping = self.permit = None
        self.page = self.key = None
        self.worker = PageTranslations(self._publish, output="official-en", provider="rewrite-local")

    def prepare(self, session_id):
        # Create before session-start. The presenter can see retirement even
        # while an old bitmap or a control message is still crossing a pipe.
        self.session = session_id
        try:
            self.mapping = mmap.mmap(-1, 4, tagname=rf"Local\ShizuruRewrite-{session_id}")
            self.permit = ctypes.c_uint32.from_buffer(self.mapping)
            self.permit.value = 0
        except (OSError, ValueError, BufferError):
            self.permit = None

    def attach(self, image):
        can_present = self.permit is not None

        def open_lookup():
            if not can_present:
                raise ProviderUnavailable("Cannot share Rewrite+ subtitle state with the presenter. Restart Shizuru.")
            from .english_provider import open_provider
            reader = open_provider(image, policy=self.policy)

            def lookup(identity):
                start = perf_counter()
                result = reader(identity)
                return dict(result, lookup_ms=_elapsed(start))

            lookup.close = reader.close
            return lookup

        self.opening = perf_counter()
        self.worker.attach(self.session, open_lookup)

    def sample(self, page, epoch, identity, timing):
        if self.permit is None:
            return
        # Only the native script can assert identity, and only alongside a
        # complete, current map admitted by Diagnostics. A later conflict is
        # terminal for English on this occurrence, independent of dictionary use.
        with self.lock:
            if self.page is page:
                if self.key is None or self.key == identity:
                    return
                reason = "storage-changed"
            elif not isinstance(identity, dict) or identity.get("page") != page.number:
                reason = "missing-identity"
            elif identity.get("reason") == "pending":
                return  # The off-thread digest may finish after the first map.
            elif "reason" in identity:
                reason = identity["reason"] or "missing-identity"
            elif (not 0 < page.number <= 0xffffffff or type(identity.get("storageGeneration")) is not int
                  or identity["storageGeneration"] <= 0 or identity.get("units") != page.count):
                reason = "invalid-identity"
            else:
                reason = None
            self.permit.value = 0
            self.page, self.epoch = page, epoch
            self.key = identity if reason is None else None
            self.timing = timing or {}
            request = dict(identity, text=page.text) if self.key else None
        self.worker.page(self.session, page.number, request, reason)

    def _publish(self, event):
        if event["type"] == "translation-provider":
            event["open_ms"] = _elapsed(self.opening)
        else:
            with self.lock:
                page = self.page
                if (page is None or event["session_id"] != self.session or event["page_id"] != page.number
                        or perf_counter() >= page.expires):
                    return
                event["viewport_epoch"] = self.epoch
                event["timing"] = dict(self.timing, lookup_ms=event.pop("lookup_ms", None))
                if event["state"] == "available":
                    if not self.key or event["source"]["storage_generation"] != self.key["storageGeneration"]:
                        return
                    self.permit.value = page.number
        self.emit(event)

    def retire(self, page):
        # Clear independently of worker/pipe backpressure. Never hold this
        # lock across a worker method, which itself serializes completion.
        with self.lock:
            if self.page is not page:
                return
            self.permit.value = 0
            self.page = self.key = None
        self.worker.retire(self.session, page.number)

    def detach(self):
        self.worker.retire(self.session)
        if self.permit is not None:
            self.permit.value = 0
            self.permit = None
        if self.mapping is not None:
            self.mapping.close()
            self.mapping = None
        self.page = self.key = None

    def close(self):
        self.worker.close()
