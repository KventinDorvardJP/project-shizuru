"""Synthetic tests only. No credential, HTTPS traffic or game installation."""

import base64
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import cloud
from cloud_score import dollars, p95, resolve, window
from retrieval import Page, Search


def response():
    return dict(status="completed", model="gpt-5.4-nano-2026-03-17", store=False,
                service_tier="default", reasoning={"effort": "none"},
                output=[dict(type="message", role="assistant", status="completed",
                             content=[dict(type="output_text", text="a\n b。")])],
                usage=dict(input_tokens=30, input_tokens_details=dict(cached_tokens=0),
                           output_tokens=4, output_tokens_details=dict(reasoning_tokens=0),
                           total_tokens=34))


class CloudTests(TestCase):
    def test_each_crop_occurs_once_per_model_per_position(self):
        images = [bytes([i]) for i in range(19)]
        seen = set()
        for n, (i, model, encoded) in enumerate(cloud.schedule(images)):
            req = json.loads(encoded)
            self.assertEqual(req["model"], model)
            self.assertEqual(req["reasoning"], {"effort": "none"})
            self.assertFalse(req["store"])
            self.assertNotIn("tools", req)
            message, = req["input"]
            prompt, img = message["content"]
            self.assertEqual(prompt["text"], cloud.PROMPT)
            self.assertEqual(img["detail"], "original")
            self.assertEqual(base64.b64decode(img["image_url"].split(",")[1]), images[i % 19])
            seen.add((i % 19, model, n % 4))
        self.assertEqual(len(seen), 304)

    def test_accepts_literal_output_and_rejects_misconfiguration(self):
        model = "gpt-5.4-nano"
        raw, counts = cloud.parse(model, response())
        self.assertEqual(raw, "a\n b。")
        self.assertEqual(counts, (30, 0, 0, 4, 0))
        for change in [dict(model="gpt-6-luna"), dict(store=True), dict(service_tier="priority"),
                       dict(status="incomplete"), dict(reasoning={"effort": "low"}),
                       dict(output=[])]:
            with self.assertRaises(ValueError):
                cloud.parse(model, response() | change)

    def test_no_duplicate_after_network_failure(self):
        with (
            TemporaryDirectory() as directory,
            patch.object(cloud, "CACHE", Path(directory)),
            patch.object(cloud, "samples", return_value=[b"image"]),
            patch.object(cloud, "credential", return_value="synthetic"),
            patch.object(cloud, "HTTPSConnection") as client,
        ):
            connection = client.return_value
            connection.request.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                cloud.acquire(1)
            with self.assertRaises(FileExistsError):
                cloud.acquire(1)
            self.assertEqual(connection.request.call_count, 1)
            self.assertEqual(connection.close.call_count, 2)

    def test_exact_money_and_nearest_rank(self):
        self.assertEqual(p95(range(1, 77)), 73)
        self.assertEqual(p95(range(1, 20)), 19)
        self.assertEqual(dollars("gpt-6.1-terra", (120, 10, 10, 8, 0)), Decimal("0.000153"))
        self.assertEqual(dollars("gpt-5.4-nano", (100, 0, 0, 1, 0)), Decimal("0.00002125"))
        with self.assertRaises(ValueError):
            dollars("gpt-5.4-mini", (10, 0, 1, 1, 0))

    def test_database_ambiguity_and_actual_first_generation(self):
        text = "明日の予定を教えてください。"
        db = Search.__new__(Search)
        db._build([Page(str(i), text, None, text) for i in range(2)])
        self.assertEqual(resolve(db, text, [("0", None), ("1", None)]),
                         ("withheld", "withheld", None))
        run = dict(jobs=[dict(frame=12, generation=3, submitted=205)],
                   samples=[[12, 200, 0, 2, 3, True], [14, 233, 0, 2, 4, True]])
        self.assertEqual(window(run, dict(full=8, end=60)), 28)
