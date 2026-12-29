"""Independent point and path fixtures for gap signs, time search and bounds."""

import copy
import math
import random
import unittest
from pathlib import Path

from splat_clearance.analysis import TOUCH_M, analyze, classify
from splat_clearance.model import load_case, parse_case


def point_case(*samples, radius=0.04):
    return {
        "format": "splat-clearance/1",
        "scene": [{"type": "box", "id": "unit", "center": [0, 0, 0], "size": [1, 1, 1]}],
        "body": [{"id": "probe", "a": "p", "b": "p", "radius": radius}],
        "motions": [
            {
                "id": "path",
                "frames": [{"time": t, "joints": {"p": [x, y, z]}} for t, x, y, z in samples],
            }
        ],
    }


def run_path(data, **kwargs):
    return analyze(parse_case(data), **kwargs)["motions"][0]


def measured(row):
    return row["by_object"][row["nearest"]]


class MotionTests(unittest.TestCase):
    def test_clear_near_touch_and_overlap_in_metres(self):
        for x, state in [
            (0.80, "clear"),
            (0.59, "near"),
            (0.56, "near"),
            (0.54, "touch"),
            (0.535, "overlap"),
            (0.0, "overlap"),
        ]:
            with self.subTest(x=x):
                route = run_path(point_case((8, x, 0, 0)))
                best = route["minimum"]
                self.assertEqual(state, route["assessment"])
                self.assertAlmostEqual(x - 0.54, best["gap_m"])
                self.assertEqual(best["lower_m"], best["gap_m"])
                self.assertEqual(best["time_s"], 8)
                self.assertEqual(route["intervals"], [])

    def test_contact_epsilon_is_independent_of_search_tolerance(self):
        for n, state in [(-2, "overlap"), (-1, "touch"), (1, "touch"), (2, "near")]:
            self.assertEqual(classify(n * TOUCH_M, 0.05), state)
        route = run_path(point_case((0, 0.540001, 0, 0), (1, 0.540001, 0, 0.1)), tolerance_m=0.1)
        self.assertEqual(route["assessment"], "near")

    def test_between_frame_crossing(self):
        case = load_case(Path(__file__).resolve().parents[1] / "examples" / "thin-wall.json")
        coarse = analyze(case, budget=0)["motions"][0]
        self.assertEqual(coarse["assessment"], "unresolved")
        self.assertEqual(coarse["unresolved_intervals"], 1)
        self.assertFalse(coarse["minimum"]["within_tolerance"])
        for frame in coarse["frames"]:
            self.assertEqual(measured(frame)["state"], "clear")
            self.assertAlmostEqual(measured(frame)["gap_m"], 0.25)
        fine = analyze(case)["motions"][0]
        self.assertEqual(fine["assessment"], "overlap")
        self.assertEqual(fine["input_frames"], 2)
        self.assertEqual(len(fine["frames"]), 3)
        self.assertEqual(fine["minimum"]["time_s"], 0.5)
        self.assertEqual(fine["minimum"]["source"], "refined")
        self.assertAlmostEqual(fine["minimum"]["gap_m"], -0.05)
        self.assertAlmostEqual(fine["intervals"][0]["lower_m"], -0.05)
        self.assertTrue(fine["minimum"]["within_tolerance"])

    def test_nominal_touch_at_start_can_hide_deeper_overlap(self):
        data = point_case((0, -0.54, 0, 0), (1, 0.7, 0, 0))
        coarse = run_path(data, budget=0, tolerance_m=1)
        self.assertEqual(coarse["minimum"]["state"], "touch")
        self.assertEqual(coarse["assessment"], "unresolved")
        self.assertEqual(run_path(data, tolerance_m=1)["assessment"], "overlap")

    def test_side_pass_certified_without_extra_samples(self):
        for x, state in [(0.54, "touch"), (0.65, "clear")]:
            route = run_path(point_case((0, x, 0, -0.3), (1, x, 0, 0.4)), budget=0)
            self.assertEqual(route["assessment"], state)
            self.assertEqual(route["unresolved_intervals"], 0)
            self.assertTrue(route["minimum"]["within_tolerance"])

    def test_trajectory_switches_nearest_part_and_obstacle(self):
        obj = point_case((0, -2, 0, 0), (4, 2, 0, 0))
        obj["scene"].append(
            {"id": "ceiling", "type": "box", "center": [0, 3, 0], "size": [6, 0.2, 6]}
        )
        obj["body"].append({"id": "other", "a": "q", "b": "q", "radius": 0.15})
        for frame in obj["motions"][0]["frames"]:
            frame["joints"]["q"] = [0, 2.7, 0]
        route = run_path(obj)
        self.assertEqual(
            [measured(f)["part"] for f in route["frames"]], ["other", "probe", "other"]
        )
        self.assertEqual([f["nearest"] for f in route["frames"]], [1, 0, 1])
        self.assertEqual(route["minimum"]["obstacle"], "unit")
        self.assertAlmostEqual(route["minimum"]["gap_m"], -0.54)

    def test_search_uses_timestamps_on_an_asymmetric_pass(self):
        obj = point_case((0.3, -1.6, 0, 0), (2, -1, 0, 0), (5, 3, 0, 0))
        route = run_path(obj)
        self.assertEqual(route["minimum"]["time_s"], 2.75)
        self.assertAlmostEqual(route["minimum"]["gap_m"], -0.54)
        self.assertEqual([row["time_s"] for row in route["frames"]], [0.3, 2, 2.75, 5])

    def test_triangle_plane_grazing_and_crossing(self):
        obj = point_case((0, -0.2, 0, 0.04), (1, 0.2, 0, 0.04))
        obj["scene"] = [
            {
                "id": "sheet",
                "type": "mesh",
                "vertices": [[-1, -1, 0], [1, -1, 0], [0, 1, 0]],
                "faces": [[0, 1, 2]],
            }
        ]
        self.assertEqual(run_path(obj, budget=0)["assessment"], "touch")
        obj["motions"][0]["frames"][0]["joints"]["p"][2] = -0.12
        best = run_path(obj)["minimum"]
        self.assertEqual(best["face"], 0)
        self.assertEqual(best["time_s"], 0.75)
        self.assertAlmostEqual(best["gap_m"], -0.04)

    def test_allowance_changes_reported_range_only(self):
        obj = point_case((0.1, 0.543, 0, 0))
        obj["uncertainty_m"] = 0.005
        best = run_path(obj)["minimum"]
        self.assertEqual(best["state"], "near")
        lo, hi = best["uncertainty_range_m"]
        self.assertAlmostEqual(lo, -0.002)
        self.assertAlmostEqual(hi, 0.008)

    def test_rotated_world_gives_same_result(self):
        obj = point_case((0, -2, 0.1, 0.1), (1, 1, 0.1, 0.1))
        obj["scene"][0]["size"] = [0.015, 1, 0.6]
        ref = run_path(obj)
        angle = 0.739
        c, s = math.cos(angle), math.sin(angle)
        obj["scene"][0].update(
            rotation=[math.cos(angle / 2), 0, math.sin(angle / 2), 0], center=[2, 1, -3]
        )
        for f in obj["motions"][0]["frames"]:
            x, y, z = f["joints"]["p"]
            f["joints"]["p"] = [2 + c * x + s * z, 1 + y, -3 - s * x + c * z]
        actual = run_path(obj)
        self.assertAlmostEqual(ref["minimum"]["gap_m"], actual["minimum"]["gap_m"])
        self.assertEqual(ref["assessment"], actual["assessment"])

    def test_nondyadic_crossings_against_closed_form(self):
        # Across the centre of a thin slab the deepest possible margin is
        # -(radius + half the thickness), regardless of speed or sample times.
        rng = random.Random(703)
        for _ in range(64):
            left, right = rng.uniform(0.3, 3), rng.uniform(0.3, 3)
            half = rng.uniform(0.00001, 0.08)
            r = rng.uniform(0.0001, 0.10)
            data = point_case((1, -left, 0, 0), (8, right, 0, 0), radius=r)
            data["scene"][0]["size"][0] = 2 * half
            truth = -half - r
            for budget in (0, 2, 128):
                route = run_path(data, budget=budget, tolerance_m=0.00001)
                best = route["minimum"]
                self.assertLessEqual(best["lower_m"], truth + 1e-10)
                self.assertGreaterEqual(best["gap_m"], truth - 1e-10)
                self.assertIn(route["assessment"], ["unresolved", "overlap"])
                if budget == 128:
                    self.assertTrue(best["within_tolerance"])
                    self.assertLessEqual(abs(best["gap_m"] - truth), 0.00001)
                    self.assertAlmostEqual(
                        best["time_s"], 1 + 7 * left / (right + left), delta=0.00012
                    )

    def test_short_input_hidden_crossing_does_not_get_certified(self):
        # A fraction of a millimetre below zero matters even at a 1 mm tolerance.
        data = point_case((0, -0.00024, 0, 0), (1, 0.00024, 0, 0), radius=0.00001)
        data["scene"][0]["size"][0] = 0.00002
        self.assertEqual(run_path(data, budget=0)["assessment"], "unresolved")
        actual = run_path(data)
        self.assertEqual(actual["assessment"], "overlap")
        self.assertAlmostEqual(actual["minimum"]["gap_m"], -0.00002)

    def test_budget_and_tolerance_validation(self):
        data = point_case((0, 1, 0, 0))
        for kw in (
            {"budget": -1},
            {"budget": True},
            {"budget": 4097},
            {"budget": 0.1},
            {"tolerance_m": 0},
            {"tolerance_m": math.inf},
        ):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                run_path(copy.deepcopy(data), **kw)


if __name__ == "__main__":
    unittest.main()
