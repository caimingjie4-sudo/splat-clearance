"""Input boundary, coordinate registration, OBJ and pose conversion tests."""

import copy
import json
import math
import tempfile
import unittest
from pathlib import Path

from splat_clearance.analysis import analyze
from splat_clearance.coords import Registration
from splat_clearance.joints import JOINTS, body_template, smpl_motion
from splat_clearance.model import load_case, parse_case


def tiny():
    return json.loads(
        (Path(__file__).resolve().parents[1] / "examples" / "thin-wall.json").read_text(
            encoding="utf8"
        )
    )


class CaseTests(unittest.TestCase):
    def test_bad_inputs_are_not_silently_repaired(self):
        changes = [
            (("format",), "legacy"),
            (("near_m",), -1),
            (("near_m",), True),
            (("uncertainty_m",), math.nan),
            (("scene",), []),
            (("body",), []),
            (("motions",), []),
            (("body", 0, "id"), "=SUM(A1)"),
            (("body", 0, "radius"), 0),
            (("body", 0, "radius"), ".2"),
            (("body", 0, "b"), "missing"),
            (("body", 0, "extra"), 1),
            (("scene", 0, "type"), "cube"),
            (("scene", 0, "rotation"), [0] * 4),
            (("scene", 0, "size"), [0, -1, 3]),
            (("scene", 0, "center"), [0, 1]),
            (("scene", 0, "center"), [0, math.inf, 0]),
            (("scene", 0, "color"), "red"),
            (("motions", 0, "frames", 1, "time"), 0),
            (("motions", 0, "frames", 0, "time"), -1),
            (("motions", 0, "frames", 0, "joints", "wrist"), [1, 2, True]),
            (("title",), "two\nlines"),
            (("near_mm",), 50),
        ]
        for path, value in changes:
            with self.subTest(path=path), self.assertRaises(ValueError):
                obj = tiny()
                target = obj
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                parse_case(obj)
        for key in ("scene", "body", "motions"):
            data = tiny()
            data[key] *= 2
            with self.subTest(duplicate=key), self.assertRaises(ValueError):
                parse_case(data)

    def test_duplicate_json_keys_and_nonfinite_tokens(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "sample.json"
            for bad, why in [('{"x":0,"x":1}', "Duplicate"), ('{"x":NaN}', "Non-finite")]:
                path.write_text(bad, encoding="utf8")
                with self.assertRaisesRegex(ValueError, why):
                    load_case(path)

    def test_unused_joints_excluded_from_output(self):
        obj = tiny()
        obj["motions"][0]["frames"][0]["joints"]["unused"] = [0, 1, 0]
        self.assertNotIn("unused", json.dumps(analyze(parse_case(obj))))

    def test_explicit_registration_for_ply_and_obj(self):
        obj = tiny()
        obj["splats"] = {"file": "capture.ply"}
        with self.assertRaisesRegex(ValueError, "registration"):
            parse_case(obj)
        obj = tiny()
        obj["scene"] = [{"type": "obj", "id": "wall", "file": "wall.obj"}]
        with self.assertRaisesRegex(ValueError, "registration"):
            parse_case(obj)

    def test_relative_filenames_only(self):
        obj = tiny()
        for file in (
            "../out.ply",
            "d:/root/file.ply",
            "/tmp/a.ply",
            "dir//test.ply",
            "dir/../x.ply",
            "https://example.invalid/x.ply",
            r"dir\file.ply",
            "case.json",
        ):
            obj["splats"] = {"file": file, "registration": {"scale_to_m": 1}}
            with self.subTest(file=file), self.assertRaisesRegex(ValueError, "relative"):
                parse_case(obj)

    def test_symlink_escape_refused_if_available(self):
        with tempfile.TemporaryDirectory() as td:
            sub = Path(td) / "nested"
            sub.mkdir()
            outer = Path(td) / "outer.obj"
            outer.touch()
            try:
                (sub / "alias.obj").symlink_to(outer)
            except (OSError, NotImplementedError):
                self.skipTest("File symlinks unavailable")
            obj = tiny()
            obj["scene"] = [
                {
                    "type": "obj",
                    "id": "wall",
                    "file": "alias.obj",
                    "registration": {"scale_to_m": 1},
                }
            ]
            with self.assertRaisesRegex(ValueError, "non-local"):
                parse_case(obj, sub)

    def test_obj_units_and_triangulated_indices(self):
        obj = tiny()
        obj["scene"] = [
            {
                "type": "obj",
                "id": "wall",
                "file": "wall.obj",
                "registration": {"scale_to_m": 0.001, "translation": [0, 1, 0]},
            }
        ]
        # Texture and material lines are never opened.
        source = "mtllib absent.mtl\nv 0 -1000 -1000\nv 0 1000 -1000\nv 0 0 1000\n"
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "wall.obj"
            for face in ("f 1 2 3", "f -3/3 -2/1 -1/2", "f 1//1 2//1 3//1 # ok"):
                path.write_text(source + face, encoding="utf8")
                case = parse_case(obj, td)
                self.assertEqual(case.scene[0].shape.vertices[0], (0, 0, -1))
                self.assertAlmostEqual(analyze(case)["motions"][0]["minimum"]["gap_m"], -0.04)
            for bad in ("f 1 2 3 4", "f 0 2 3", "f 1 1 2", "f 1 2 -4", "v 0 1 2 3", "l 1 2"):
                path.write_text(source + bad, encoding="utf8")
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    parse_case(obj, td)

    def test_mesh_integer_indices(self):
        for face in ([True, 1, 2], [0.0, 1, 2], [0, 1, -1], [0, 1, 3]):
            obj = tiny()
            obj["scene"] = [
                {
                    "type": "mesh",
                    "id": "s",
                    "vertices": [[0, 0, 0], [1, 0, 0], [0, 1, 0]],
                    "faces": [face],
                }
            ]
            with self.subTest(face=face), self.assertRaises(ValueError):
                parse_case(obj)


class JointTests(unittest.TestCase):
    def test_convert_first_22_positions_with_scale_rotation_translation(self):
        source = [[[1000 * i, 0, 0] for i in range(24)] for _ in range(2)]
        original = copy.deepcopy(source)
        # A 90-degree turn about Z maps positive X onto positive Y.
        reg = Registration(0.001, (1, 0, 0, 1), (1, 2, 3))
        motion = smpl_motion(source, fps=25, registration=reg, name="trial")
        self.assertEqual(source, original)
        self.assertEqual(motion["frames"][1]["time"], 0.04)
        joints = motion["frames"][0]["joints"]
        self.assertEqual(tuple(joints), JOINTS)
        self.assertAlmostEqual(joints["left_wrist"][1], 22)
        self.assertAlmostEqual(joints["head"][0], 1)
        self.assertAlmostEqual(joints["right_knee"][2], 3)
        obj = tiny()
        obj.update(body=body_template(), motions=[motion])
        parsed = parse_case(json.loads(json.dumps(obj)))
        self.assertEqual(len(parsed.body), 16)
        self.assertEqual(parsed.motions[0].id, "trial")

    def test_reject_angles_missing_joints_nonfinite_and_bad_scale(self):
        reg = Registration(1)
        for poses in (
            None,
            [],
            [[[0, 0, 0]] * 21],
            [[0] * 72],
            [[[0, 0]] * 22],
            [[[0, 0, math.nan]] * 22],
        ):
            with self.assertRaises(ValueError):
                smpl_motion(poses, fps=10, registration=reg)
        for field in (
            {"scale_to_m": 0},
            {"scale_to_m": -2},
            {"scale_to_m": 1, "rotation": [1, 2, 3]},
        ):
            with self.assertRaises(ValueError):
                Registration.parse(field)
        for fps in (0, math.inf, False):
            with self.assertRaises(ValueError):
                smpl_motion([[[0, 0, 0]] * 22], fps=fps, registration=reg)


if __name__ == "__main__":
    unittest.main()
