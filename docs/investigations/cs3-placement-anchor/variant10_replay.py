"""Numeric, diagnostic-only comparisons in the 1920 × 1080 reference client."""

import math


def trial_area(start):
    """Use only first-bind fields. This is a test envelope, never an admission decision."""
    if not start or start.get("phase") != "start" or start.get("variant") != 10:
        return None
    p, b, h = (start.get(key) for key in ("panelY", "parserY", "sizeY"))
    if (not all(type(n) in (int, float) and math.isfinite(n) for n in (p, b, h))
            or not (0 <= p < p + h <= 1080) or h not in (194, 240)
            or start.get("font") != 42 or start.get("inset") != 51 or start.get("bottomInset") != 51
            or b != p + 51 or start.get("heightOverride") != -1 or start.get("yOverride") != -1
            or start.get("label") is not True):
        return None
    # Nameplate origin is b-56. Speaker outline reaches b-54. For this family
    # the lower trial edge includes panel height plus a one-unit style offset.
    # Apply #21's existing 2-row-height reading clearance at the default font.
    pad = max(64, 2 * start["font"])
    return dict(left=0, right=1920, top=max(0, min(p, b - 56) - pad),
                bottom=min(1080, p + h + 1 + pad))


def study_window(history):
    """Restrict retrospective evidence to one observed lifetime and its viewport."""
    start = None
    for event in history:
        if event.get("state") == "invalidated":
            break
        if event.get("type") != "research-variant10":
            continue
        if start is None:
            if event.get("phase") == "start":
                start = event
            continue
        keys = ("session_id", "pageId", "epoch", "captured_ns")
        if (event.get("phase") == "start" or any(event.get(k) != start[k] for k in keys)
                or int(event["observedNs"]) < int(start["observedNs"])):
            break
        if event.get("phase") == "stop":
            return start, event
    return start, None


def measured_extent(stop):
    if not stop or not stop["extents"]:
        return None
    groups = stop["extents"].values()
    return [min(g["top"] for g in groups), max(g["bottom"] for g in groups)]
