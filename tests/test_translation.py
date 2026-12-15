from queue import Queue
from threading import Event, get_ident
import unittest

from shizuru.translation import PageTranslations, ProviderUnavailable


class PageTranslationsTests(unittest.TestCase):
    def setUp(self):
        self.events = Queue()
        self.translations = PageTranslations(self.events.put, output="official-en", provider="fixture")
        self.addCleanup(self.translations.close)

    def read(self):
        return self.events.get(timeout=2)

    def gate(self):
        entered, release = Event(), Event()
        self.addCleanup(release.set)

        def wait():
            entered.set()
            if not release.wait(5):
                raise TimeoutError("fixture gate")

        return entered, release, wait

    def test_late_lookup_is_dropped_on_replacement_close_or_detach(self):
        for retire in ("replace", "close", "detach"):
            with self.subTest(retire=retire):
                entered, release, wait = self.gate()

                def lookup(identity):
                    if identity == "old":
                        wait()
                    return {"state": "available", "text": identity}

                attachment = retire
                self.translations.attach(attachment, lambda: lookup)
                self.assertEqual(self.read()["state"], "ready")
                self.translations.page(attachment, 1, "old", None)
                self.assertTrue(entered.wait(2))
                if retire == "close":
                    self.translations.retire(attachment, 1)
                elif retire == "detach":
                    self.translations.retire(attachment)
                    attachment = "reattached"
                    self.translations.attach(attachment, lambda: lookup)
                    self.translations.page(retire, 7, "old attachment", None)
                if retire == "replace":
                    self.translations.page(attachment, 2, "skipped", None)
                self.translations.page(attachment, 1 if retire == "detach" else 3, "current", None)
                release.set()
                if retire == "detach":
                    self.assertEqual(self.read()["type"], "translation-provider")
                result = self.read()
                self.assertEqual((result["session_id"], result["text"]), (attachment, "current"))
                self.assertTrue(self.events.empty())

    def test_attach_replacement_during_initialization_drops_setup_and_page_results(self):
        entered, release, wait = self.gate()

        def open_old():
            wait()
            raise ProviderUnavailable("index-version")

        self.translations.attach("old", open_old)
        self.translations.page("old", 1, "old", None)
        self.assertTrue(entered.wait(2))
        self.translations.retire("old")
        self.translations.attach("new", lambda: lambda _: {"state": "unavailable", "reason": "page-unmapped"})
        self.translations.page("new", 1, "new", None)
        release.set()
        self.assertEqual(self.read()["session_id"], "new")
        self.assertEqual(self.read()["reason"], "page-unmapped")

    def test_worker_releases_owned_lookups_before_replacing_and_after_detach_or_shutdown(self):
        actions = Queue()

        def open_reader():
            actions.put(("open", get_ident()))

            def close():
                actions.put(("close", get_ident()))
                raise RuntimeError("private cleanup failure")

            def lookup(identity):
                actions.put(("lookup", get_ident()))
                return {"state": "available", "text": identity}

            lookup.close = close
            return lookup

        self.translations.attach("first", open_reader)
        self.read()
        action, worker = actions.get(timeout=2)
        self.assertEqual(action, "open")
        self.assertNotEqual(worker, get_ident())
        self.translations.page("first", 1, "one", None)
        self.assertEqual(self.read()["text"], "one")
        self.translations.retire("first", 1)
        self.translations.page("first", 2, "two", None)
        self.assertEqual(self.read()["text"], "two")
        self.translations.attach("second", open_reader)
        self.assertEqual(self.read()["state"], "ready")
        self.translations.retire("second")
        for action in ("lookup", "lookup", "close", "open", "close"):
            self.assertEqual(actions.get(timeout=2), (action, worker))
        self.translations.attach("last", open_reader)
        self.read()
        self.translations.close()
        for action in ("open", "close"):
            self.assertEqual(actions.get(timeout=2), (action, worker))

    def test_stale_open_and_inflight_lookup_finish_before_release(self):
        for stage in ("open", "lookup"):
            entered, release, wait = self.gate()
            closed = Event()

            def open_reader():
                if stage == "open":
                    wait()

                def lookup(identity):
                    wait()
                    return {"state": "available", "text": identity}

                lookup.close = closed.set
                return lookup

            self.translations.attach(stage, open_reader)
            if stage == "lookup":
                self.read()
                self.translations.page(stage, 1, "old", None)
            self.assertTrue(entered.wait(2))
            self.translations.retire(stage)
            self.assertFalse(closed.is_set())
            release.set()
            self.assertTrue(closed.wait(2))
            self.assertTrue(self.events.empty())

    def test_late_identity_supersedes_inflight_result_for_same_page(self):
        entered, release, wait = self.gate()

        def lookup(identity):
            if identity == "provisional":
                wait()
            return {"state": "available", "text": identity}

        self.translations.attach("session", lambda: lookup)
        self.assertEqual(self.read()["state"], "ready")
        self.translations.page("session", 1, "provisional", None)
        self.assertTrue(entered.wait(2))
        self.translations.page("session", 1, "qualified", "qualified")
        release.set()
        self.assertEqual(self.read()["text"], "qualified")
        self.assertTrue(self.events.empty())

    def test_setup_and_lookup_errors_leave_the_worker_usable(self):
        def missing():
            raise ProviderUnavailable("index-missing")

        self.translations.attach("missing", missing)
        self.translations.page("missing", 1, "identity", None)
        self.assertEqual(self.read()["reason"], "index-missing")
        self.assertEqual(self.read()["reason"], "index-missing")

        def lookup(identity):
            if identity == "broken":
                raise RuntimeError("private provider details")
            return {"state": "available", "text": identity}

        self.translations.attach("working", lambda: lookup)
        self.assertEqual(self.read()["state"], "ready")
        self.translations.page("working", 1, "broken", None)
        self.assertEqual(self.read()["reason"], "provider-error")
        self.translations.page("working", 2, "recovered", None)
        self.assertEqual(self.read()["text"], "recovered")
