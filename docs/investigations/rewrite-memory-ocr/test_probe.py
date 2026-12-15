"""No credentials, game files or network required."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import probe


def answer():
    data = {"lines": [{"text": "test", "after": "end"}]}
    return {
        "status": "completed", "model": probe.MODEL, "store": False,
        "reasoning": {"effort": "medium"}, "service_tier": "default",
        "output": [
            {"type": "reasoning"},
            {"type": "message", "role": "assistant", "status": "completed",
             "content": [{"type": "output_text", "text": json.dumps(data)}]},
        ],
        "usage": {"input_tokens": 100, "output_tokens": 30,
                  "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0},
                  "output_tokens_details": {"reasoning_tokens": 20}},
    }


class ProbeTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.cache = self.root / "cache"
        self.send = Mock(return_value=json.dumps(answer()).encode())

    def test_only_one_image_and_instructions(self):
        body = probe.request_body(b"abc")
        self.assertEqual(body["model"], "gpt-6.1-terra")
        self.assertIs(body["store"], False)
        self.assertEqual(body["prompt_cache_options"], {"mode": "explicit"})
        self.assertTrue(body["text"]["format"]["strict"])
        message, = body["input"]
        self.assertEqual(message["content"], [
            {"type": "input_text", "text": probe.PROMPT},
            {"type": "input_image", "image_url": "data:image/png;base64,YWJj", "detail": "original"},
        ])

    def test_wrong_png_stops_before_request(self):
        with patch.object(probe, "PRIVATE", self.root):
            (self.root / "fixture.png").write_bytes(b"different")
            with self.assertRaises(ValueError):
                probe.sample("fixture")

    def test_one_request_and_local_credential(self):
        with patch.object(probe, "ROOT", self.root), patch.object(probe, "HTTPSConnection") as client:
            env = self.root / ".env"
            env.write_text('OTHER=irrelevant\nOPENAI_API_KEY = "mock-token"\n')
            connection = client.return_value
            connection.getresponse.return_value.status = 429
            with patch("builtins.print") as log, self.assertRaises(ValueError):
                probe.acquire(b"a", self.cache, probe.post)
            log.assert_called_once_with("HTTP", 429)
            client.assert_called_once_with("api.openai.com", timeout=90)
            connection.request.assert_called_once()
            method, path, body, headers = connection.request.call_args.args
            self.assertEqual((method, path), ("POST", "/v1/responses"))
            self.assertEqual(headers["Authorization"], "Bearer mock-token")
            self.assertNotIn(b"mock-token", body)
            connection.close.assert_called_once()
            self.assertFalse(list(self.cache.iterdir()))
            for invalid in ("", "OPENAI_API_KEY=\n", "OPENAI_API_KEY=a\nOPENAI_API_KEY=b"):
                env.write_text(invalid)
                with self.assertRaises(ValueError):
                    probe.credential()

    def test_persistent_hit_and_invalidation(self):
        with self.assertRaises(FileNotFoundError):
            probe.acquire(b"first", self.cache)
        data, stats, hit = probe.acquire(b"first", self.cache, self.send)
        self.assertFalse(hit)
        self.assertAlmostEqual(probe.estimate(stats), 0.00025)
        self.assertEqual(probe.acquire(b"first", self.cache, self.send), (data, stats, True))
        self.send.assert_called_once()
        with self.assertRaises(FileNotFoundError):
            probe.acquire(b"second", self.cache)
        for name, value in (("VERSION", "new"), ("MODEL", "test"), ("PROMPT", "changed"), ("SCHEMA", {})):
            with patch.object(probe, name, value), self.assertRaises(FileNotFoundError):
                probe.acquire(b"first", self.cache)

    def test_corrupt_entry_does_not_trigger_another_call(self):
        probe.acquire(b"a", self.cache, self.send)
        path, = self.cache.iterdir()
        path.write_bytes(path.read_bytes().replace(b"test", b"oops"))
        with self.assertRaises(ValueError):
            probe.acquire(b"a", self.cache, self.send)
        self.send.assert_called_once()

    def test_publish_failure_leaves_no_success(self):
        with patch("probe.os.replace", side_effect=OSError), self.assertRaises(OSError):
            probe.acquire(b"a", self.cache, self.send)
        self.assertFalse(list(self.cache.iterdir()))
        with self.assertRaises(FileNotFoundError):
            probe.acquire(b"a", self.cache)

    def test_usage_and_settings(self):
        result = answer()
        details = result["usage"]["input_tokens_details"]
        details.update(cached_tokens=20, cache_write_tokens=40)
        _, stats = probe.parse(json.dumps(result))
        self.assertAlmostEqual(probe.estimate(stats), (40 + 1 + 50 + 150) / 1e6)
        for change in (dict(reasoning={"effort": "low"}), dict(service_tier="other"),
                       dict(usage=answer()["usage"] | {"input_tokens": -1})):
            with self.assertRaises(ValueError):
                probe.parse(json.dumps(result | change))
        details["cached_tokens"] = 61
        with self.assertRaises(ValueError):
            probe.parse(json.dumps(result))

    def test_failure_paths_do_not_publish(self):
        for bad in (b"", b"{}", b"[]", b"not json", TimeoutError(), ConnectionError()):
            send = Mock(side_effect=bad) if isinstance(bad, Exception) else Mock(return_value=bad)
            with self.assertRaises((KeyError, TypeError, ValueError, OSError)):
                probe.acquire(b"a", self.cache, send)
            send.assert_called_once()
            self.assertFalse(list(self.cache.iterdir()))
        good = answer()["output"][-1]
        for change in (dict(error={}), dict(status="incomplete"), dict(incomplete_details={}),
                       dict(model="other"), dict(store=True), dict(usage={}), dict(output=[]),
                       dict(output=[good, good]), dict(output=[dict(good, status="incomplete")]),
                       dict(output=[dict(good, content=[{"type": "refusal"}])])):
            self.send.return_value = json.dumps(answer() | change)
            with self.assertRaises((KeyError, ValueError)):
                probe.acquire(b"a", self.cache, self.send)
            self.assertFalse(list(self.cache.iterdir()))

    def test_invalid_structured_content_never_cached(self):
        for text in ('{', '{"lines":[]}', '{"lines":[{"text":"x","after":"soft"}]}',
                     '{"lines":[{"text":"x","text":"y","after":"end"}]}'):
            result = answer()
            result["output"][-1]["content"][0]["text"] = text
            self.send.return_value = json.dumps(result)
            with self.assertRaises(ValueError):
                probe.acquire(b"a", self.cache, self.send)
            self.assertFalse(list(self.cache.iterdir()))


if __name__ == "__main__":
    unittest.main()
