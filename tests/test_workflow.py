"""End-to-end checks with no installed runtime dependencies."""

import contextlib
import csv
import io
import json
import math
import re
import tempfile
import unittest
from pathlib import Path

from splat_clearance import __version__
from splat_clearance.analysis import analyze
from splat_clearance.cli import main
from splat_clearance.demo import studio, write_studio
from splat_clearance.model import load_case, parse_case
from splat_clearance.report import export, viewer_html
from splat_clearance.splats import fit_box

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "thin-wall.json"


def invoke(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = main(list(map(str, args)))
    return rc, out.getvalue(), err.getvalue()


def unpack(html):
    code = html.split('<script id="payload" type="application/json">', 1)[1].split("</script>", 1)[
        0
    ]
    return json.loads(code)


def read_csv(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)

    def test_export_is_portable_and_matches_json(self):
        d = self.root / "report"
        rc, out, err = invoke("run", EXAMPLE, "--lang", "zh", "-o", d)
        self.assertEqual((rc, err), (0, ""))
        self.assertIn("-50.000 mm", out)
        r = json.loads((d / "report.json").read_text(encoding="utf8"))
        html = (d / "index.html").read_text(encoding="utf8")
        blob = unpack(html)
        self.assertEqual(blob["language"], "zh")
        self.assertEqual(blob["report"], r)
        self.assertIsNone(blob["splats"])
        self.assertEqual(r["version"], __version__)
        self.assertNotIn(str(self.root), html)
        self.assertNotIn("@@SCRIPT@@", html)
        self.assertIn("connect-src 'none'", html)
        self.assertNotIn("<script src=", html)
        markup = html.partition('<script id="payload"')[0]
        ids = re.findall(r'\bid="([^"]+)"', markup)
        self.assertEqual(len(ids), len(set(ids)))
        for target in re.findall(r'<use href="#([^"]+)"', markup):
            self.assertIn(target, ids)
        rows = read_csv(d / "measurements.csv")
        self.assertEqual(len(rows), 3)
        for row, f in zip(rows, r["motions"][0]["frames"], strict=True):
            self.assertEqual(row["nearest_in_frame"], "1")
            self.assertEqual(row["source"], f["source"])
            hit = f["by_object"][f["nearest"]]
            self.assertEqual(float(row["gap_m"]), hit["gap_m"])
            for k in ("body", "scene", "axis"):
                self.assertEqual([float(row[k + "_" + i + "_m"]) for i in "xyz"], hit[k])
        self.assertEqual(read_csv(d / "intervals.csv")[0]["state"], "overlap")

    def test_case_title_stays_inert_in_html(self):
        obj = json.loads(EXAMPLE.read_text(encoding="utf8"))
        title = "</script><script>throw Error(1)</script>&@@LANG@@中文"
        obj["title"] = title
        html = viewer_html(analyze(parse_case(obj)))
        self.assertNotIn(title, html)
        self.assertEqual(unpack(html)["report"]["title"], title)
        self.assertEqual(html.count("</script>"), 2)

    def test_cli_failure_never_overwrites_existing_output(self):
        path = self.root / "record"
        path.mkdir()
        saved = path / "measurements.csv"
        saved.write_text("preserve", encoding="utf8")
        self.assertEqual(invoke("run", EXAMPLE, "-o", path)[0], 2)
        with self.assertRaises(FileExistsError):
            export(load_case(EXAMPLE), path)
        self.assertEqual(saved.read_text(encoding="utf8"), "preserve")
        self.assertEqual(list(path.iterdir()), [saved])

    def test_failed_run_and_invalid_limits_leave_no_report(self):
        dest = self.root / "planned"
        for arg in (("--splat-limit", 0), ("--budget", -1), ("--tolerance-mm", "nan")):
            self.assertEqual(invoke("run", EXAMPLE, "-o", dest, *arg)[0], 2)
            self.assertFalse(dest.exists())
        self.assertEqual(invoke("run", self.root / "missing.json", "-o", dest)[0], 2)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_data_only_and_conservative_warning(self):
        dest = self.root / "data"
        rc, out, err = invoke("run", EXAMPLE, "--data-only", "--budget", 0, "-o", dest)
        self.assertEqual(rc, 0)
        self.assertIn("unresolved", out)
        self.assertIn("Review", err)
        self.assertEqual(
            {p.name for p in dest.iterdir()}, {"report.json", "measurements.csv", "intervals.csv"}
        )

    def test_repeat_run_is_byte_identical(self):
        a, b = self.root / "first", self.root / "second"
        for folder in (a, b):
            self.assertEqual(invoke("run", EXAMPLE, "-o", folder)[0], 0)
        for file in a.iterdir():
            self.assertEqual(file.read_bytes(), (b / file.name).read_bytes())

    def test_studio_known_result_and_independent_face_distance(self):
        dest = self.root / "walk"
        rc, _, err = invoke("demo", "-o", dest, "--splat-limit", 19)
        self.assertEqual((rc, err), (0, ""))
        report = unpack((dest / "index.html").read_text(encoding="utf8"))
        self.assertEqual(report["splats"]["count"], 15828)
        self.assertEqual(len(report["splats"]["items"]), 19)
        expected = {
            "center": (0.0990055, 43, "clear"),
            "offset": (0.0411428, 48, "near"),
            "edge": (-0.0299223, 53, "overlap"),
        }
        for motion in report["report"]["motions"]:
            gap, tick, kind = expected[motion["id"]]
            self.assertEqual(motion["input_frames"], 121)
            self.assertEqual(len(motion["intervals"]), 120)
            self.assertEqual(motion["unresolved_intervals"], 0)
            self.assertEqual(motion["assessment"], kind)
            best = motion["minimum"]
            self.assertAlmostEqual(best["gap_m"], gap)
            self.assertAlmostEqual(best["time_s"], tick / 30)
            self.assertEqual((best["part"], best["obstacle"]), ("left_forearm", "island"))
            # On this pass the wrist projects inside the cabinet's left face.
            wrist = motion["frames"][best["index"]]["joints"]["left_wrist"]
            self.assertTrue(0 < wrist[1] < 0.92 and abs(wrist[2]) < 0.76)
            self.assertAlmostEqual(0.43 - wrist[0] - 0.046, gap)
            self.assertTrue(all(i["within_tolerance"] for i in motion["intervals"]))
        self.assertEqual(len(read_csv(dest / "intervals.csv")), 360)
        # The preview cap must not change numerical results.
        obj = json.loads((dest / "case.json").read_text(encoding="utf8"))
        del obj["splats"]
        obj["motions"] = obj["motions"][1:2]
        raw = analyze(parse_case(obj))["motions"][0]
        self.assertEqual(json.loads(json.dumps(raw)), report["report"]["motions"][1])

    def test_draft_island_from_generated_ply(self):
        source = write_studio(self.root)
        case = load_case(source)
        lo, hi = (0.4, -0.1, -0.77), (1.21, 1, 0.77)
        box, n = fit_box(case.splats, lo, hi)
        self.assertEqual(n, 4066)
        self.assertLess(math.dist(box["size"], (0.76, 0.92, 1.52)), 1e-7)
        self.assertLess(math.dist(box["center"], (0.81, 0.46, 0)), 1e-7)
        rc, out, err = invoke(
            "fit-box", self.root / "studio.ply", "--scale-to-m", 1, "--roi", *lo, *hi
        )
        self.assertEqual(rc, 0)
        self.assertIn("Verify", err)
        self.assertEqual(json.loads(out)["size"], box["size"])
        self.assertEqual({x.name for x in self.root.iterdir()}, {"case.json", "studio.ply"})

    def test_walk_extremes_preserve_limb_lengths_and_foot_contact(self):
        for size, opening in [(0.92, 0.5), (1, 0.86), (1.12, 2)]:
            data = studio(opening=opening, size=size)
            box, bench = data["scene"][:2]
            self.assertAlmostEqual(box["center"][0] - 0.38 - (bench["center"][0] + 0.39), opening)
            for track in data["motions"]:
                for frame in track["frames"]:
                    joints = frame["joints"]
                    floor = []
                    for side in ("left_", "right_"):
                        for a, b in (("hip", "knee"), ("knee", "ankle")):
                            self.assertAlmostEqual(
                                math.dist(joints[side + a], joints[side + b]),
                                0.455 * size,
                                delta=2e-7,
                            )
                        floor.append(joints[side + "foot"][1] - 0.056 * size)
                    self.assertAlmostEqual(min(floor), 0.001 * size, delta=2e-7)
        for bad in ({"opening": 0}, {"size": -1}, {"opening": math.nan}):
            with self.assertRaises(ValueError):
                studio(**bad)


if __name__ == "__main__":
    unittest.main()
