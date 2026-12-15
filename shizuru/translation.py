"""Background page translation for one configured output."""

from threading import Condition, Thread


class ProviderUnavailable(ValueError):
    """A configured provider could not be opened."""


class PageTranslations:
    """Keep only the latest request and reject completions after retirement."""

    def __init__(self, emit, *, output, provider):
        self.emit = emit
        self.output = output
        self.provider = provider
        self.condition = Condition()
        self.attachment = None
        self.request = None
        self.closed = False
        Thread(target=self._run, name=f"translation-{output}", daemon=True).start()

    def attach(self, session_id, open_provider):
        """The worker opens the lookup and calls its optional close() on release."""
        with self.condition:
            self.attachment = (session_id, open_provider)
            self.request = None
            self.condition.notify()

    def page(self, session_id, page_id, identity, identity_status):
        with self.condition:
            if self.attachment is not None and self.attachment[0] == session_id:
                self.request = (page_id, identity, identity_status)
                self.condition.notify()

    def retire(self, session_id, page_id=None):
        with self.condition:
            if self.attachment is None or self.attachment[0] != session_id:
                return
            if page_id is None:
                self.attachment = self.request = None
            elif self.request is not None and self.request[0] == page_id:
                self.request = None
            self.condition.notify()

    def close(self):
        with self.condition:
            self.closed = True
            self.attachment = self.request = None
            self.condition.notify()

    def _publish(self, kind, attachment, **fields):
        self.emit({"type": kind, "session_id": attachment[0], "output": self.output,
                   "provider": self.provider, **fields})

    def _run(self):
        self._lookup = None
        try:
            self._serve()
        finally:
            self._release()

    def _release(self):
        # Only the worker owns the lookup. Never close a thread-bound resource
        # from the capture thread or while a lookup is still in progress.
        previous, self._lookup = self._lookup, None
        try:
            close = getattr(previous, "close", None)
            if close is not None:
                close()
        except Exception:
            pass  # A failed cleanup must not strand the next attachment.

    def _serve(self):
        opened = handled = None
        failure = None
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.closed or self.attachment is not opened
                                        or self.request is not handled)
                if self.closed:
                    return
                attachment, request = self.attachment, self.request
            if attachment is not opened:
                self._release()
                opened, handled = attachment, None
                failure = None
                if attachment is None:
                    continue
                try:
                    self._lookup = attachment[1]()
                    result = {"state": "ready"}
                except ProviderUnavailable as error:
                    failure = str(error)
                except Exception:
                    failure = "provider-error"
                if failure is not None:
                    result = {"state": "unavailable", "reason": failure}
                with self.condition:
                    if self.attachment is attachment:
                        self._publish("translation-provider", attachment, **result)
                continue
            handled = request
            if request is None:
                continue
            page_id, identity, identity_status = request
            if identity is None:
                result = {"state": "unavailable", "reason": "identity-unavailable",
                          "identity_status": identity_status}
            elif failure is not None:
                result = {"state": "unavailable", "reason": failure}
            else:
                try:
                    result = self._lookup(identity)
                except Exception:
                    result = {"state": "unavailable", "reason": "provider-error"}
            with self.condition:
                if self.attachment is attachment and self.request is request:
                    self._publish("translation-page", attachment, page_id=page_id, **result)
