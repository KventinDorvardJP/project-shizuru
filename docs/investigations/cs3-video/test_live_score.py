import unittest

from live_score import continuity, score, summarize
from score import counterpart


def page(start, full, end, text="読書", cells=()):
    return dict(start=start, full=full, end=end, text=text, cells=cells)


def sample(frame, arrival, generation=1, eligible=True):
    return [frame, arrival, 2, 1, generation, eligible]


def job(frame, submitted, *, key="source", checked_frame=None, checked=None,
        retires=None, en=None, cells=(), stale=False):
    result = dict(frame=frame, submitted=submitted, queue_ms=2, done=submitted + 10, key=key)
    if checked is not None:
        result.update(checked_frame=checked_frame, checked=checked, jp=checked)
    if en:
        result.update(en=checked, method=en, en_hash="text-hash", source=dict(
            filename="script", resource_sha256="resource-hash", pc=1, page_start=2, page_end=3))
    if cells:
        result.update(positions=checked, cells=cells)
    if retires is not None:
        result["retired"] = retires
    if stale:
        result["stale"] = True
    return result


def run(arrivals, samples=(), jobs=(), drops=()):
    return dict(arrivals=arrivals, runs=[dict(samples=samples, jobs=jobs, drops=drops, busy_ticks=0)])


class LiveScoreTest(unittest.TestCase):
    def test_uses_actual_arrivals_including_unsampled_boundaries(self):
        arrivals = [2, 21, 46, 90, 96, 125, 192, 220]
        labels = [page(1, 2, 7, cells=[(0, 0, 0, 20, 20), (1, 20, 0, 40, 20)])]
        result = job(3, 94, checked_frame=5, checked=130, retires=226, en="inferred",
                     cells=[(0, 10, 10), (1, 40, 10)])
        data = run(arrivals, [sample(i, arrivals[i]) for i in (3, 4, 5)], [result], drops=[4])
        counts, times = score(data, labels, {"読書": [("source", counterpart(result))]})

        self.assertEqual(counts["captured_frames"], 8)
        self.assertEqual(counts["sampled_frames"], 3)
        self.assertEqual(counts["unsampled_frames"], 5)
        self.assertEqual(counts["lag_dropped_frames"], 1)
        self.assertEqual(counts["detected_pages"], 1)
        self.assertEqual(counts["submitted_pages"], 1)
        self.assertEqual(counts["repeat_eligible_generations"], 0)
        self.assertEqual(counts["en_correct_inferred_pages"], 1)
        self.assertEqual(counts["positions_mapped_pages"], 1)
        self.assertEqual(counts["sampled_cells"], 2)
        self.assertEqual(counts["sampled_cells_hit"], 1)
        self.assertEqual(counts["sampled_cells_outside"], 1)
        self.assertEqual(counts["letter_number_indices_mapped"], 2)
        self.assertEqual(times["full_to_first_detection"], [47])
        self.assertEqual(times["full_to_first_submission"], [48])
        self.assertEqual(times["crop_arrival_to_check"], [40])
        self.assertEqual(times["full_to_first_correct_en"], [84])
        self.assertEqual(times["full_to_first_mapped_positions"], [84])
        self.assertEqual(times["remaining_after_first_correct_en"], [90])
        self.assertEqual(times["final_clear_minus_observed_end"], [6])

    def test_detection_submission_and_release_are_separate(self):
        arrivals = list(range(0, 500, 25))
        labels = [page(3, 4, 8, "検出"), page(10, 11, 15, "未検出")]
        samples = [sample(i, arrivals[i]) for i in (2, 3, 4, 5, 18)]
        jobs = [job(2, 51, checked_frame=2, checked=70, retires=73),
                job(3, 79, checked_frame=3, checked=95, retires=98)]
        counts, times = score(run(arrivals, samples, jobs), labels, {})

        self.assertEqual(counts["pages"], 2)
        self.assertEqual(counts["missed_detection_pages"], 1)
        self.assertEqual(counts["missed_submission_pages"], 2)
        self.assertEqual(counts["non_dialogue_jobs"], 1)
        self.assertEqual(counts["non_dialogue_jp_releases"], 1)
        self.assertEqual(counts["reveal_jobs"], 1)
        self.assertEqual(counts["premature_jp_releases"], 1)
        self.assertEqual(counts["jp_withheld_pages"], 2)
        self.assertEqual(times["full_visibility_without_submission"], [100, 100])

    def test_content_outcomes_and_observed_end_vs_censoring(self):
        arrivals = [0, 11, 23, 45, 56, 72, 100, 133, 160, 202, 242, 310, 344, 399, 500, 577, 700]
        labels = [page(0, 0, 2, "既存"), page(2, 2, 5, "誤り"), page(5, 5, 8, "曖昧"),
                  page(8, 9, 11, "保留"), page(11, 12, 14, "遅延"), page(14, 14, 17, "継続")]
        existing = job(0, 1, checked_frame=1, checked=15, retires=26)
        wrong = job(2, 24, key="wrong", checked_frame=3, checked=50, retires=78, en="inferred")
        ambiguous = job(5, 75, checked_frame=6, checked=105, retires=150, en="inferred")
        withheld = job(9, 204, stale=True)
        late = job(12, 346, checked_frame=13, checked=500, retires=510)
        censored = job(15, 581, checked_frame=16, checked=703, retires=737, en="inferred")
        refs = {"誤り": [("source", counterpart(wrong))],
                "曖昧": [("source", None), ("other", None)],
                "保留": [("source", None)], "遅延": [("source", None)],
                "継続": [("source", None)]}
        counts, times = score(run(arrivals, jobs=[existing, wrong, ambiguous, withheld, late, censored]),
                              labels, refs)

        self.assertEqual(counts["initial_complete_pages_excluded"], 1)
        self.assertEqual(counts["pages"], 5)
        self.assertEqual(counts["jp_wrong_pages"], 1)
        self.assertEqual(counts["jp_unverifiable_pages"], 1)
        self.assertEqual(counts["jp_withheld_pages"], 2)
        self.assertEqual(counts["jp_correct_pages"], 1)
        self.assertEqual(counts["en_wrong_pages"], 1)
        self.assertEqual(counts["en_unverifiable_pages"], 2)
        self.assertEqual(counts["stale_jobs_with_match"], 1)
        self.assertEqual(counts["late_jp_releases"], 1)
        self.assertEqual(counts["right_censored_pages"], 1)
        self.assertEqual(counts["right_censored_retirement_pages"], 1)
        self.assertEqual(counts["final_clear_early_pages"], 1)
        self.assertEqual(counts["final_clear_late_pages"], 2)
        self.assertEqual(times["full_to_first_correct_jp"], [203])
        self.assertEqual(times["final_clear_minus_observed_end"], [6, -10, 10])

    def test_duplicate_jobs_and_intermediate_clear_are_accounted(self):
        arrivals = list(range(0, 350, 25))
        labels = [page(2, 2, 10, cells=[(0, 0, 0, 20, 20)])]
        samples = [sample(3, 75), sample(4, 100, generation=2), sample(5, 125, generation=2)]
        first = job(3, 80, checked_frame=4, checked=103, retires=145)
        second = job(5, 145, checked_frame=7, checked=178, retires=260)
        counts, times = score(run(arrivals, samples, [first, second]), labels, {"読書": [("source", None)]})

        self.assertEqual(counts["repeat_eligible_generations"], 1)
        self.assertEqual(counts["repeat_jobs"], 1)
        self.assertEqual(counts["jp_repeat_releases"], 1)
        self.assertEqual(counts["jp_correct_pages"], 1)
        self.assertEqual(counts["sampled_cells_absent"], 1)
        self.assertEqual(counts["retirement_early"], 1)
        self.assertEqual(counts["retirement_late"], 1)
        self.assertEqual(counts["final_clear_early_pages"], 0)
        self.assertEqual(times["final_clear_minus_observed_end"], [10])
        self.assertEqual(times["retirement_minus_observed_end"], [-105, 10])
        first["generation"], second["generation"] = 1, 2
        row, = continuity(run(arrivals, jobs=[first, second]), labels)
        self.assertEqual(row["observed_ms"], 200)
        self.assertEqual(row["available_ms"], 114)
        self.assertEqual(row["longest_ms"], 72)
        self.assertEqual(row["generations"], [1, 2])

    def test_counterpart_mismatch_is_independent_of_japanese(self):
        arrivals = [0, 21, 83, 106, 156, 204]
        labels = [page(1, 2, 6)]
        result = job(2, 89, checked_frame=3, checked=123, retires=170, en="inferred")
        target = (*counterpart(result)[:5], "other-page-hash", "inferred")
        counts, times = score(run(arrivals, jobs=[result]), labels, {"読書": [("source", target)]})
        self.assertEqual(counts["jp_correct_pages"], 1)
        self.assertEqual(counts["en_wrong_pages"], 1)
        self.assertEqual(times["full_to_first_correct_jp"], [40])
        self.assertNotIn("full_to_first_correct_en", times)
        self.assertEqual(counts["right_censored_early_retirements"], 1)

    def test_refuses_invalid_time_labels_and_summarizes_nearest_rank(self):
        with self.assertRaisesRegex(ValueError, "monotone"):
            score(run([1, 3, 2]), [], {})
        with self.assertRaisesRegex(ValueError, "overlapping"):
            score(run([1, 2, 3, 4]), [page(0, 0, 3), page(2, 2, 4)], {})
        timings = summarize({}, {"example": list(range(20))})["timings_ms"]
        self.assertEqual(timings["example"], dict(n=20, median=9.5, p95=18, max=19))


if __name__ == "__main__":
    unittest.main()
