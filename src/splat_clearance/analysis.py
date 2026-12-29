"""Sampled measurements and bounded search between linearly interpolated poses."""

from __future__ import annotations

import heapq
import itertools
import math
from dataclasses import asdict, dataclass

from . import __version__
from .coords import integer, number
from .geometry import Box, Hit
from .model import Case, Frame

TOUCH_M = 1e-8
_ROUNDING_M = 1e-10


def classify(gap, near_m):
    """Classify the nominal geometry only. Report uncertainty separately."""
    if gap < -TOUCH_M:
        return "overlap"
    if gap <= TOUCH_M:
        return "touch"
    return "near" if gap <= near_m + _ROUNDING_M else "clear"


def _mix(a, b, u):
    return tuple(x + (y - x) * u for x, y in zip(a, b, strict=True))


def _mid(a, b):
    return tuple((x + y) * 0.5 for x, y in zip(a, b, strict=True))


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


@dataclass(frozen=True, slots=True)
class _Pair:
    part: int
    obstacle: int
    a: tuple
    b: tuple
    hit: Hit


def _sample(case, frame):
    return [
        _Pair(
            i,
            j,
            frame.joints[p.a],
            frame.joints[p.b],
            obstacle.shape.query(frame.joints[p.a], frame.joints[p.b], p.radius),
        )
        for j, obstacle in enumerate(case.scene)
        for i, p in enumerate(case.body)
    ]


def _measure(case, pair):
    hit = pair.hit
    return {
        "part": case.body[pair.part].id,
        "obstacle": case.scene[pair.obstacle].id,
        "gap_m": hit.gap,
        "state": classify(hit.gap, case.near_m),
        "axis": hit.axis_point,
        "body": hit.body_point,
        "scene": hit.scene_point,
        "normal": hit.normal,
        "face": hit.feature,
    }


def _frame_row(case, frame, samples, source):
    stride = len(case.body)
    by_object = [
        _measure(case, min(samples[j : j + stride], key=lambda pair: pair.hit.gap))
        for j in range(0, len(samples), stride)
    ]
    nearest = min(range(len(by_object)), key=lambda j: by_object[j]["gap_m"])
    return {
        "time_s": frame.time,
        "source": source,
        "joints": frame.joints,
        "nearest": nearest,
        "by_object": by_object,
    }


def _bound(case, start, end):
    """A bound on the minimum margin over this entire pair interval."""
    speed = max(math.dist(start.a, end.a), math.dist(start.b, end.b))
    fa, fb = start.hit.gap, end.hit.gap
    bound = (fa + fb - speed) / 2
    solid = case.scene[start.obstacle].shape
    r = case.body[start.part].radius
    if isinstance(solid, Box):
        # A supporting plane bounds the signed distance at all points. The swept
        # segment lies in the convex hull of its four endpoints, even in a turn.
        if bound < min(fa, fb) - _ROUNDING_M:
            for normal in (start.hit.normal, end.hit.normal):
                h = _dot(solid.center, normal) + sum(
                    abs(_dot(axis, normal)) * extent
                    for axis, extent in zip(solid.axes, solid.half_extents, strict=True)
                )
                support = min(_dot(p, normal) for p in (start.a, start.b, end.a, end.b))
                bound = max(bound, support - h - r)
    else:
        ends = start.a, start.b, end.a, end.b
        lo, hi = tuple(map(min, *ends)), tuple(map(max, *ends))
        bound = max(bound, solid.bounds_distance(lo, hi) - r)
    return min(fa, fb, bound) - _ROUNDING_M


def _uncertain_contact(lower, upper):
    # A sampled touch can still hide a deeper overlap elsewhere in the interval.
    return lower <= TOUCH_M < upper or lower < -TOUCH_M <= upper


def _interval(case, left, right, a, b, tolerance, budget):
    """Branch on the most promising pair rather than resampling the whole scene."""
    queue = []
    order = itertools.count()

    def add(p, q, lo, hi):
        heapq.heappush(queue, (_bound(case, p, q), next(order), lo, hi, p, q))

    for p, q in zip(a, b, strict=True):
        add(p, q, 0.0, 1.0)
    baseline = min(p.hit.gap for rows in (a, b) for p in rows)
    best, frac, probes = baseline, None, 0
    while probes < budget:
        lower = queue[0][0]
        if best - lower <= tolerance and classify(lower, case.near_m) == classify(
            best, case.near_m
        ):
            break
        _, _, lo, hi, p, q = queue[0]
        u = (lo + hi) / 2
        if hi - lo <= 2.0**-36 or not left.time < _time(left, right, u) < right.time:
            break
        heapq.heappop(queue)
        v, w = _mid(p.a, q.a), _mid(p.b, q.b)
        r = case.body[p.part].radius
        hit = case.scene[p.obstacle].shape.query(v, w, r)
        mid = _Pair(p.part, p.obstacle, v, w, hit)
        if hit.gap < best:
            best, frac = hit.gap, u
        add(p, mid, lo, u)
        add(mid, q, u, hi)
        probes += 1
    extra = None
    if frac is not None:
        frame = Frame(
            _time(left, right, frac),
            {key: _mix(x, right.joints[key], frac) for key, x in left.joints.items()},
        )
        extra = _frame_row(case, frame, _sample(case, frame), "refined")
        best = min(baseline, extra["by_object"][extra["nearest"]]["gap_m"])
    lower = min(queue[0][0], best)
    state = (
        "unresolved"
        if _uncertain_contact(lower, best)
        else ("overlap" if best < -TOUCH_M else "touch" if best <= TOUCH_M else "separated")
    )
    return {
        "start_s": left.time,
        "end_s": right.time,
        "lower_m": lower,
        "upper_m": best,
        "probes": probes,
        "state": state,
        "within_tolerance": best - lower <= tolerance,
    }, extra


def _time(left, right, u):
    return left.time + (right.time - left.time) * u


def _motion(case, motion, tolerance, budget):
    original = motion.frames
    prev = _sample(case, original[0])
    frames = [_frame_row(case, original[0], prev, "input")]
    intervals = []
    for left, right in itertools.pairwise(original):
        current = _sample(case, right)
        info, extra = _interval(case, left, right, prev, current, tolerance, budget)
        intervals.append(info)
        if extra is not None:
            frames.append(extra)
        frames.append(_frame_row(case, right, current, "input"))
        prev = current
    best = min(
        range(len(frames)), key=lambda i: frames[i]["by_object"][frames[i]["nearest"]]["gap_m"]
    )
    row = frames[best]
    measured = row["by_object"][row["nearest"]]
    gap = measured["gap_m"]
    lower = min(gap, min((item["lower_m"] for item in intervals), default=gap))
    error = case.uncertainty_m
    unresolved = sum(item["state"] == "unresolved" for item in intervals)
    assessment = measured["state"]
    if classify(lower, case.near_m) != assessment:
        assessment = "unresolved"
    return {
        "id": motion.id,
        "assessment": assessment,
        "minimum": {
            "index": best,
            "time_s": row["time_s"],
            "source": row["source"],
            **measured,
            "lower_m": lower,
            "within_tolerance": gap - lower <= tolerance,
            "uncertainty_range_m": [lower - error, gap + error],
        },
        "input_frames": len(original),
        "unresolved_intervals": unresolved,
        "intervals": intervals,
        "frames": frames,
    }


def _shape(obstacle):
    obj = obstacle.shape
    common = {"id": obstacle.id, "color": obstacle.color}
    if isinstance(obj, Box):
        return dict(
            common, type="box", center=obj.center, half_extents=obj.half_extents, axes=obj.axes
        )
    return dict(common, type="mesh", vertices=obj.vertices, faces=obj.faces)


def analyze(case: Case, *, tolerance_m=0.001, budget=128) -> dict:
    """Return the best witnessed gap and lower bound for each motion, in metres.

    Tolerance controls the numerical search. The per-interval budget bounds extra
    pair queries. A zero budget still returns valid lower bounds. An unresolved
    interval must not be treated as clear. No pose is extrapolated beyond the input.
    """
    tol = number(tolerance_m, "tolerance_m", low=1e-8, high=1)
    limit = integer(budget, "budget", 0, 4096)
    if not isinstance(case, Case):
        raise ValueError("Expected a parsed Case")
    return {
        "format": "splat-clearance/report-1",
        "version": __version__,
        "title": case.title,
        "coordinates": "right-handed, Y up",
        "distance_unit": "m",
        "time_unit": "s",
        "interpolation": "linear joint positions",
        "touch_epsilon_m": TOUCH_M,
        "near_m": case.near_m,
        "uncertainty_m": case.uncertainty_m,
        "tolerance_m": tol,
        "budget": limit,
        "body": [asdict(p) for p in case.body],
        "scene": [_shape(o) for o in case.scene],
        "splat_registration": asdict(case.splats.registration) if case.splats else None,
        "motions": [_motion(case, motion, tol, limit) for motion in case.motions],
    }
