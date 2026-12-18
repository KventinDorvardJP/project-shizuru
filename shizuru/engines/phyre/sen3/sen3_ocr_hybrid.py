"""Optional OCR stages over one already-qualified WGC acquisition."""

import json
import math
import os
import struct
import subprocess
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from .sen3_ocr_alignment import japanese, key, localize, source_rows


MAX_RESPONSE = 64 * 1024


class ImageWorker:
    """One exchange at a time. Killing a stalled child releases both pipe operations."""

    def __init__(self, command):
        self.command = command
        self.process = None
        self.io = ThreadPoolExecutor(max_workers=1, thread_name_prefix="cs3-ocr-pipe")

    @staticmethod
    def exchange(process, header, pixels):
        process.stdin.write(header)
        process.stdin.write(pixels)
        process.stdin.flush()
        line = process.stdout.readline(MAX_RESPONSE + 2)
        if not line or not line.endswith(b"\n") or len(line) > MAX_RESPONSE + 1:
            raise ValueError("invalid OCR response length")
        result = json.loads(line)
        if not isinstance(result, dict):
            raise ValueError("invalid OCR response")
        return result

    def request(self, header, pixels, current, deadline):
        if not current():
            return {"error": "stage-cancelled"}
        try:
            if self.process is None or self.process.poll() is not None:
                self.stop()
                self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
            future = self.io.submit(self.exchange, self.process, header, pixels)
            while current():
                remaining = deadline - perf_counter()
                if remaining <= 0:
                    break
                try:
                    return future.result(timeout=min(remaining, .025))
                except TimeoutError:
                    continue
            reason = "stage-timeout" if current() else "stage-cancelled"
        except FileNotFoundError:
            return {"error": "provider-not-installed"}
        except (OSError, ValueError):
            reason = "provider-worker-failed"
        self.stop()
        return {"error": reason}

    def stop(self):
        process, self.process = self.process, None
        if process is not None:
            if process.poll() is None:
                process.kill()
            process.wait()
            process.stdin.close()
            process.stdout.close()

    def close(self):
        if self.process is not None:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=.3)
            except subprocess.TimeoutExpired:
                pass
        self.stop()
        self.io.shutdown()


def crop_pixels(pixels, client_width, box):
    x, y, width, height = box
    if x == 0 and width == client_width:
        return pixels[y * width * 4:(y + height) * width * 4]
    return b"".join(pixels[(row * client_width + x) * 4:(row * client_width + x + width) * 4]
                    for row in range(y, y + height))


def valid_crop(box, width, height):
    return (isinstance(box, (list, tuple)) and len(box) == 4 and all(type(v) is int for v in box) and
            min(box[:2]) >= 0 and min(box[2:]) > 0 and box[0] + box[2] <= width and box[1] + box[3] <= height)


def description_crop(row_bounds, width, height):
    # Round the union outward in client pixels. Per-scalar row checks still
    # apply to the localized boxes, including on shorter authored lines.
    rows = row_bounds.values()
    left = max(0, math.floor(min(row[0] for row in rows) * width / 1920))
    top = max(0, math.floor(min(row[1] for row in rows) * height / 1080))
    right = min(width, math.ceil(max(row[2] for row in rows) * width / 1920))
    bottom = min(height, math.ceil(max(row[3] for row in rows) * height / 1080))
    return left, top, right - left, bottom - top


def ambiguous_label_rows(lines):
    """Short upper text beside a longer, nearby body row may be a speaker label."""
    rows = []
    for row in lines:
        words = [(text, x, y, w, h) for text, x, y, w, h in row if w > 0 and h > 0 and any(map(key, text))]
        if not words:
            continue
        rows.append((min(w[1] for w in words), min(w[2] for w in words),
                     max(w[1] + w[3] for w in words), max(w[2] + w[4] for w in words),
                     sum(bool(key(char)) for word in words for char in word[0])))
    return [(x, y, right, bottom) for x, y, right, bottom, count in rows if 1 <= count <= 4 and
            any(other_count >= max(5, count + 2) and abs(other_x - x) <= .6 * (bottom - y) and
                .65 * (bottom - y) <= other_y - y <= 1.8 * (bottom - y)
                for other_x, other_y, _, _, other_count in rows)]


def localize_stage(text, indices, stage, client_width, client_height):
    x, y, width, height = stage["crop"]
    cells, outcome = localize(text, indices, stage, width, height)
    if cells:
        suspects = ambiguous_label_rows(stage["lines"])
        original_count = len(cells)
        if suspects:
            angle = math.radians(stage.get("angle") or 0)
            cosine, sine = math.cos(angle), math.sin(angle)

            def is_label(cell):
                # Windows rectangles use rotated-image coordinates. The center
                # of the mapped bounding box can be rotated back to test its row.
                dx = (cell.left + cell.right) * width / 3840 - width / 2
                dy = (cell.top + cell.bottom) * height / 2160 - height / 2
                cx = width / 2 + cosine * dx + sine * dy
                cy = height / 2 - sine * dx + cosine * dy
                return any(left <= cx < right and top <= cy < bottom for left, top, right, bottom in suspects)

            cells = [cell for cell in cells if not is_label(cell)]
        if len(cells) != original_count:
            outcome = {**outcome, "state": outcome["state"] if cells else "speaker-row-ambiguous",
                       "speaker_cells_withheld": original_count - len(cells)}
    return [replace(cell, left=(x + cell.left * width / 1920) * 1920 / client_width,
                    right=(x + cell.right * width / 1920) * 1920 / client_width,
                    top=(y + cell.top * height / 1080) * 1080 / client_height,
                    bottom=(y + cell.bottom * height / 1080) * 1080 / client_height) for cell in cells], outcome


def covers(cells, anchors):
    """Check one frame's proposals without combining any of their boxes."""
    from .sen3_ocr import contains_center

    by_index = {cell.char_index: cell for cell in cells}
    return len(by_index) == len(cells) and all(
        (other := by_index.get(cell.char_index)) is not None and
        contains_center(cell, other) and contains_center(other, cell) for cell in anchors)


def japanese_counts(rows, cells):
    found = {cell.char_index for cell in cells}
    return [sum(japanese(token) and index in found for token, index in row) for row in rows]


def uncertain(alignment):
    return any(alignment.get(k) for k in ("conflicting_rows", "alignment_budget_exhausted", "speaker_cells_withheld"))


def contiguous_rows(rows, cells, alignment):
    # A second recognizer could agree on the visible body and pick up a
    # different matching line elsewhere in the client. Require one physical
    # line per represented authored row, in one column of neighboring lines.
    by_index = {cell.char_index: cell for cell in cells}
    lines = []
    for i, row in enumerate(rows):
        line = [by_index[index] for _, index in row if index in by_index]
        if not line:
            continue
        if max(c.top for c in line) >= min(c.bottom for c in line):
            return False
        if any((a.left + a.right) / 2 >= b.left or (b.left + b.right) / 2 < a.right
               for a, b in zip(line, line[1:])):
            return False
        lines.append((i, line[0].left, line[-1].right, min(c.top for c in line), max(c.bottom for c in line)))
    for previous, following in zip(lines, lines[1:]):
        i, x, right, y, bottom = previous
        j, x2, right2, y2, bottom2 = following
        height = max(bottom - y, bottom2 - y2)
        # Use the same neighborhood as the speaker/body check above.
        if (j != i + 1 or x2 >= right or x >= right2 or
                not .65 * height <= (y2 + bottom2 - y - bottom) / 2 <= 1.8 * height):
            return False
    return len(lines) == alignment["matched_rows"]


def trim_unique_suffix(lines, target, *, latin_prefix):
    """Keep a unique exact suffix, cutting only between provider words."""
    matches = []
    for i, line in enumerate(lines):
        tokens = [(key(char), j) for j, word in enumerate(line) for char in word[0] if key(char)]
        text = "".join(token for token, _ in tokens)
        start = text.find(target)
        if start < 0:
            continue
        if not start or start + len(target) != len(tokens) or tokens[start - 1][1] == tokens[start][1]:
            return False
        if latin_prefix:
            if not text[:start].isascii():
                return False
        elif start != 1:
            return False
        matches.append((i, tokens[start][1]))
    if len(matches) != 1:
        return False
    i, start = matches[0]
    lines[i] = lines[i][start:]
    return True


def complementary_rows(job, rows, windows, pp, anchors, cells):
    """Recover complete disjoint rows only when both providers corroborate each one."""
    if (windows["provider"] != "windows" or "lines" not in windows or
            uncertain(windows["alignment"]) or uncertain(pp["alignment"])):
        return None
    win_indices = {c.char_index for c in anchors}
    pp_indices = {c.char_index for c in cells}
    if win_indices & pp_indices:
        return None
    win_lines, pp_lines = list(windows["lines"]), list(pp["lines"])
    expected, corroborated = set(), set()
    for row in rows:
        body = [(token, index) for token, index in row if japanese(token)]
        if len(body) < 5 or row[-len(body):] != body:
            return None
        text = "".join(token for token, _ in body)
        indices = {index for _, index in body}
        expected.update(indices)
        if indices <= win_indices:
            # PP may have split a preceding glyph into Latin tokens. Keep
            # only the exact Japanese row Windows already located in full.
            if not trim_unique_suffix(pp_lines, text, latin_prefix=True):
                return None
            corroborated.update(indices)
        elif indices <= pp_indices:
            # A leading Windows substitution can obscure an otherwise exact
            # row. The remaining run must independently confirm PP's boxes.
            if len(text) < 6 or not trim_unique_suffix(win_lines, text[1:], latin_prefix=False):
                return None
            corroborated.update(indices - {body[0][1]})
        else:
            return None
    if win_indices | pp_indices != expected:
        return None
    width, height = job.view["Width"], job.view["Height"]
    check, evidence = localize_stage(job.text, job.indices, {**windows, "lines": win_lines}, width, height)
    candidate = {**pp, "lines": pp_lines, "derived": "windows-corroborated-suffix"}
    proposed, alignment = localize_stage(job.text, job.indices, candidate, width, height)
    if (uncertain(evidence) or uncertain(alignment) or {c.char_index for c in check} != corroborated or
            {c.char_index for c in proposed} != expected or not covers(proposed, anchors) or
            not covers(proposed, cells) or not covers(proposed, check) or
            not contiguous_rows(rows, proposed, alignment)):
        return None
    candidate["alignment"] = alignment
    return candidate, proposed


class HybridScanner:
    def __init__(self, helper, current):
        root = helper.parent
        python = Path(os.environ.get("SHIZURU_OCR_PYTHON", root / "ocr-env" / "Scripts" / "python.exe"))
        self.panel_installed = python.is_file()
        self.windows = ImageWorker([helper, "--recognize-stream", str(os.getpid())])
        self.optional = ImageWorker([python, "-m", "shizuru.engines.phyre.sen3.sen3_ocr_neural",
                                     str(os.getpid()), str(root)])
        self.current = current

    def __call__(self, job):
        from .sen3_ocr import SUBTITLE_PURPOSE, scan

        started = perf_counter()
        cancellable = job.purpose == SUBTITLE_PURPOSE or (job.hybrid_dialogue and not job.retain)
        current = (lambda: self.current(job)) if cancellable else None
        frame, _, pixels = scan(job, capture_only=True, current=current)
        frame["capture_ms"] = (perf_counter() - started) * 1000
        if not pixels:
            return frame, [], b""
        cells = self.recognize(job, frame, pixels)
        if current is not None and not current():
            frame["error"] = "stage-cancelled"
        return frame, cells, pixels if job.retain else b""

    def recognize(self, job, frame, pixels):
        from .sen3_ocr import SUBTITLE_PURPOSE, subtitle_area

        placement = job.purpose == SUBTITLE_PURPOSE
        retry = job.hybrid_dialogue and job.bound and job.attempt > 1
        rows = source_rows(job.text, job.indices) if retry else []
        expected = [sum(japanese(token) for token, _ in row) for row in rows]
        width, height = job.view["Width"], job.view["Height"]
        full = (0, 0, width, height)
        deadline = job.started / 1_000_000_000 + 3.5
        current = lambda: self.current(job)
        stages, decisions = [], []
        frame.update(stages=stages, hybrid_decisions=decisions, selected_stage=None,
                     alignment={"state": "stage-cancelled"})

        def optional(command, until):
            return self.optional.request(struct.pack("<III", command, width, height), pixels,
                                         current, until)

        def recognize_stage(provider, geometry, box, *, reserve=0):
            started = perf_counter()
            if not current() or started >= deadline - reserve:
                return [], {}, []
            if provider == "windows":
                result = self.windows.request(struct.pack("<II", *box[2:]), crop_pixels(pixels, width, box),
                                              current, min(deadline - reserve, started + 1.0))
            else:
                # The final stage may also have to load both CPU models.
                result = optional(2, deadline if job.hybrid_dialogue else min(deadline, started + 2.0))
            stage = {**result, "provider": provider, "geometry": geometry, "crop": box}
            try:
                cells, alignment = ([], {"state": result["error"]}) if "error" in result else localize_stage(
                    job.text, job.indices, stage, width, height)
            except (KeyError, TypeError, ValueError, OverflowError):
                stage = {"provider": provider, "geometry": geometry, "crop": box}
                cells, alignment = [], {"state": "invalid-provider-geometry"}
            # A match in unrelated UI must not prevent a later stage from trying.
            cells, alignment = job.restrict_cells(cells, alignment)
            stage["alignment"] = alignment
            stages.append(stage)
            decisions.append({"provider": provider, "geometry": geometry, "crop": box,
                              "reason": alignment["state"], "cell_count": len(cells),
                              "stage_ms": (perf_counter() - started) * 1000,
                              **{k: result[k] for k in ("recognition_ms", "init_ms", "cpu_ms", "rss_mib") if k in result}})
            counts = japanese_counts(rows, cells) if retry and cells else []
            if counts:
                decisions[-1]["japanese_by_row"] = counts
            return cells, alignment, counts

        def select(area=None):
            stage = stages[-1]
            frame.update(selected_stage=len(stages) - 1, provider=stage["provider"], geometry=stage["geometry"],
                         recognition_ms=stage.get("recognition_ms"), alignment=stage["alignment"])
            if area:
                frame.update(subtitle_area=area, placement_provider=stage["provider"],
                             placement_stage="full-client" if stage["crop"] == full else "panel")

        if not current():
            return []
        # Keep a window for the full-client Windows stage even if an optional
        # stage consumes its entire remaining budget.
        reserve = .8
        if job.row_bounds:
            box = description_crop(job.row_bounds, width, height)
        else:
            started = perf_counter()
            # The subtitle retry may be the first use of the optional detector in the attachment.
            panel_budget = 2.4 if placement else .8
            panel = optional(1, min(deadline - reserve, started + panel_budget)) if started < deadline - reserve else {
                "error": "stage-budget"}
            box = panel.get("box")
            decisions.append({"provider": "panel-detector", "crop": box,
                              "reason": panel.get("error", "panel-found" if box else "panel-not-found"),
                              "stage_ms": (perf_counter() - started) * 1000})
        best, counts = [], []
        boxes = [box, full] if valid_crop(box, width, height) else [full]
        comparable = retry
        for crop in boxes:
            cells, alignment, found = recognize_stage("windows", "word", crop, reserve=reserve if crop != full else 0)
            if uncertain(alignment):
                comparable = False
            if not cells:
                continue
            if retry and best and (not comparable or not covers(cells, best) or
                                   not contiguous_rows(rows, cells, alignment)):
                if not covers(best, cells):
                    comparable = False
                    decisions[-1]["comparison"] = "incompatible-windows"
                continue
            area = subtitle_area(job.text, job.indices, cells, alignment) if (
                placement or job.share_subtitle) else None
            if placement and area:
                select(area)
                return cells
            if len(cells) > len(best):
                best, counts = cells, found
                if not placement:
                    select(area)
            # Keep first lookup responsive. Do not chase missing ASCII
            # command letters in the captured text on subsequent gestures.
            if not placement and (not comparable or counts == expected):
                return best

        # Existing empty-Windows dictionary fallback stays independent. A
        # placement-only job may never invoke PP without Windows anchors.
        strong = (comparable and len(rows) >= 2 and all(n >= 5 for n in expected) and any(n >= 5 for n in counts))
        try_neural = strong if placement else not best or comparable
        if job.bound and try_neural:
            cells, alignment, found = recognize_stage("pp-ocrv5-mobile", "ctc-estimate", full)
            if cells and not best:
                select()
                return cells
            if cells:
                if strong and current() and perf_counter() < deadline:
                    recovered = complementary_rows(job, rows, stages[-2], stages[-1], best, cells)
                    if recovered:
                        candidate, cells = recovered
                        stages.append(candidate)
                        alignment = candidate["alignment"]
                        found = japanese_counts(rows, cells)
                        decisions[-1]["corroborated_by_row"] = found
                if (sum(found) <= sum(counts) or not covers(cells, best) or uncertain(alignment) or
                        not contiguous_rows(rows, cells, alignment)):
                    decisions[-1]["comparison"] = "no-compatible-extension"
                else:
                    area = None
                    if (strong and (placement or job.share_subtitle) and "subtitle_area" not in frame and
                            all(n >= 5 for n in found)):
                        area = subtitle_area(job.text, job.indices, cells, alignment)
                    if not placement or area:
                        decisions[-1]["comparison"] = "compatible-extension"
                        select(area)
                        return cells
                    decisions[-1]["comparison"] = "no-reliable-area"
        if best and not placement:
            return best
        frame["alignment"] = stages[-1]["alignment"] if stages else {"state": "stage-cancelled"}
        return []

    def close(self):
        self.optional.close()
        self.windows.close()
