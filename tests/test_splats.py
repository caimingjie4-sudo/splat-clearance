"""Fixtures deliberately vary property order, field types and byte order."""

import itertools
import math
import struct
import tempfile
import unittest
from pathlib import Path

from splat_clearance.coords import Registration
from splat_clearance.splats import SplatFile, fit_box


def ply(path, positions, fmt="ascii", transform=None):
    # An extra integer and higher-order coefficient should not shift the fields.
    names = "id opacity y f_dc_1 f_dc_2 x f_rest_1 z rot_3 rot_0 rot_1 rot_2 scale_2 scale_0 scale_1 f_dc_0".split()
    rows = [f"ply\nformat {fmt} 1.0\ncomment synthetic\nelement vertex {len(positions)}\n"]
    rows += [
        "property " + ("uchar" if key == "id" else "double") + " " + key + "\n" for key in names
    ]
    rows.append("element face 0\nproperty list uchar int vertex_indices\nend_header\n")
    with path.open("wb") as f:
        f.write("".join(rows).encode("ascii"))
        for i, (x, y, z) in enumerate(positions):
            row = [i, math.log(3), y, 0, -10, x, 12, z, 0, 2, 0, 0, math.log(3), 0, math.log(2), 10]
            if transform:
                transform(i, row)
            if fmt == "ascii":
                f.write((" ".join(map(str, row)) + "\n").encode("ascii"))
            else:
                order = ">" if "big" in fmt else "<"
                f.write(struct.pack(order + "B15d", *row))


class PLYTests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path = Path(td.name) / "demo.ply"

    def load(self):
        return SplatFile(self.path, Registration(1))

    def test_formats_and_coordinate_convention(self):
        reg = Registration(0.001, [1, 0, 0, 1], [2, 1, 0])
        for kind in ("ascii", "binary_little_endian", "binary_big_endian"):
            with self.subTest(kind=kind):
                ply(self.path, [(0, 1000, 30)], kind)
                reader = SplatFile(self.path, reg)
                g = next(reader.gaussians())
                self.assertAlmostEqual(g.position[0], 1)
                self.assertAlmostEqual(g.position[1], 1)
                self.assertAlmostEqual(g.position[2], 0.03)
                self.assertEqual(g.rgb, (255, 128, 0))
                self.assertAlmostEqual(g.alpha, 0.75)
                self.assertAlmostEqual(g.rotation[3], math.sqrt(0.5))
                self.assertLess(math.dist(g.sigmas, (0.001, 0.002, 0.003)), 1e-12)
                self.assertEqual(len(reader.preview()["items"][0]), 14)

    def test_systematic_display_subset_and_full_pass(self):
        for fmt in ("ascii", "binary_little_endian"):
            ply(self.path, [(i, 0, 0) for i in range(20)], fmt)
            reader = self.load()
            self.assertEqual([p.position[0] for p in reader.gaussians(4)], [2, 7, 12, 17])
            self.assertEqual(reader.preview(4)["count"], 20)
            self.assertEqual(len(list(reader.gaussians())), 20)
            with self.assertRaises(ValueError):
                reader.preview(0)

    def test_missing_or_repeated_properties_and_bad_counts(self):
        ply(self.path, [(0, 0, 0)], "binary_little_endian")
        good = self.path.read_bytes()
        for a, b in [
            (b"rot_2", b"q"),
            (b"rot_2", b"rot_0"),
            (b"double x", b"int x"),
            (b"face 0", b"face 1"),
            (b"vertex 1", b"vertex 0"),
            (b"1.0", b"2.0"),
        ]:
            self.path.write_bytes(good.replace(a, b))
            with self.subTest(a=a, b=b), self.assertRaises(ValueError):
                self.load()
        for bad in (good[:-1], good + b"x", b"ply\n", b""):
            self.path.write_bytes(bad)
            with self.assertRaises(ValueError):
                self.load()

    def test_reject_nonfinite_invalid_rotation_and_log_scale(self):
        for index, value in [(9, 0), (5, math.inf), (1, math.nan), (13, 999)]:

            def alter(_, r, i=index, x=value):
                r[i] = x

            ply(self.path, [(1, 2, 3)], transform=alter)
            with self.assertRaisesRegex(ValueError, "vertex 0"):
                self.load().preview()

    def test_truncated_or_excess_ascii_records(self):
        ply(self.path, [(1, 2, 3)] * 8)
        data = self.path.read_bytes()
        for bad in (data.rsplit(b"\n", 2)[0], data + b"x\n", data.rstrip() + b" 3\n"):
            self.path.write_bytes(bad)
            with self.assertRaises(ValueError):
                self.load().preview()

    def test_box_from_selected_centres_with_known_rotation(self):
        q = [math.cos(0.35), 0, math.sin(0.35), 0]
        c, s = math.cos(0.7), math.sin(0.7)
        corners = [
            (c * x + s * z + 2, y + 1, -s * x + c * z - 1)
            for x, y, z in itertools.product((-0.3, 0.3), (-0.2, 0.2), (-0.55, 0.55))
        ]

        def faint(i, row):
            if i == 8:
                row[1] = -20

        ply(self.path, corners + [(1.1, 1, 0), (50, 0, 0)], transform=faint)
        box, n = fit_box(self.load(), [1, 0, -2], [3, 2, 0], rotation=q)
        self.assertEqual(n, 8)
        self.assertLess(math.dist(box["center"], (2, 1, -1)), 1e-12)
        self.assertLess(math.dist(box["size"], (0.6, 0.4, 1.1)), 1e-12)

    def test_trim_and_reject_missing_coverage(self):
        corners = list(itertools.product((-1, 1), repeat=3))
        ply(self.path, corners + [(-5, -5, -5), (5, 5, 5)])
        box, n = fit_box(self.load(), [-6] * 3, [6] * 3, trim=0.1)
        self.assertEqual(n, 10)
        self.assertEqual(box["size"], [2, 2, 2])
        for lo, hi in [([0] * 3, [2] * 3), ([2] * 3, [2] * 3)]:
            with self.assertRaises(ValueError):
                fit_box(self.load(), lo, hi)
        ply(self.path, [(0, y, z) for y, z in itertools.product((-1, 1), repeat=2)] * 2)
        with self.assertRaisesRegex(ValueError, "Degenerate"):
            fit_box(self.load(), [-2] * 3, [2] * 3)


if __name__ == "__main__":
    unittest.main()
