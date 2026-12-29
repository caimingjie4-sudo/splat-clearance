"""Independent numerical checks using deterministic synthetic geometry."""

import unittest
from itertools import combinations
from math import dist, hypot, sqrt
from random import Random

from splat_clearance.geometry import Box, Mesh


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b, strict=True))


def _det(a, b, c):
    return sum(a[i] * (b[i - 2] * c[i - 1] - b[i - 1] * c[i - 2]) for i in range(3))


def _hull_distance(a, b, triangle):
    """Distance from the origin to the convex hull of six differences.

    The Minkowski difference of a segment and triangle is exactly this hull.
    Its closest point lies in a simplex with at most four vertices. All
    inclusion tests use integers, even for coplanar or repeated differences.
    """
    vertices = [_sub(x, y) for x in (a, b) for y in triangle]
    for p, q, r, s in combinations(vertices, 4):
        weights = _det(q, r, s), -_det(p, r, s), _det(p, q, s), -_det(p, q, r)
        if sum(weights) and (min(weights) >= 0 or max(weights) <= 0):
            return 0.0

    best = min(_dot(p, p) for p in vertices)
    for p, q in combinations(vertices, 2):
        u = _sub(q, p)
        uu, pu = _dot(u, u), _dot(p, u)
        if uu and 0 <= -pu <= uu:
            best = min(best, (_dot(p, p) * uu - pu * pu) / uu)
    for p, q, r in combinations(vertices, 3):
        u, v = _sub(q, p), _sub(r, p)
        uu, vv, uv = _dot(u, u), _dot(v, v), _dot(u, v)
        pu, pv = _dot(p, u), _dot(p, v)
        den = uu * vv - uv * uv
        x, y = uv * pv - vv * pu, uv * pu - uu * pv
        if den and x >= 0 and y >= 0 and x + y <= den:
            best = min(best, (_dot(p, p) * den + x * pu + y * pv) / den)
    return sqrt(best)


def _box_minimum(a, b, half):
    """Independent convex minimization of the point signed distance."""

    def value(t):
        offsets = [abs(x * (1 - t) + y * t) - h for x, y, h in zip(a, b, half, strict=True)]
        return min(max(offsets), 0) + hypot(*(max(d, 0) for d in offsets))

    start, stop = 0.0, 1.0
    for _ in range(96):
        first = (start * 2 + stop) / 3
        second = (start + stop * 2) / 3
        if value(first) < value(second):
            stop = second
        else:
            start = first
    return min(value(0), value(1), value((start + stop) / 2))


class ReferenceTests(unittest.TestCase):
    def check_witnesses(self, hit, a, b, radius):
        self.assertAlmostEqual(hypot(*hit.normal), 1, delta=1e-13)
        self.assertAlmostEqual(
            dist(a, hit.axis_point) + dist(b, hit.axis_point), dist(a, b), delta=1e-11
        )
        for axis, body, scene, normal in zip(
            hit.axis_point, hit.body_point, hit.scene_point, hit.normal, strict=True
        ):
            self.assertAlmostEqual(body, axis - radius * normal, delta=1e-11)
            self.assertAlmostEqual(body - scene, hit.gap * normal, delta=1e-11)

    def test_box_against_convex_minimization(self):
        rng = Random(5108)
        for case in range(240):
            a = tuple(rng.uniform(-5, 5) for _ in range(3))
            b = tuple(rng.uniform(-5, 5) for _ in range(3))
            half = tuple(rng.uniform(0.001, 3) for _ in range(3))
            radius = rng.random()
            box = Box((0, 0, 0), half)
            hit = box.query(a, b, radius)
            expected = _box_minimum(a, b, half) - radius
            with self.subTest(case=case):
                self.assertAlmostEqual(hit.gap, expected, delta=1e-12)
                self.check_witnesses(hit, a, b, radius)
                self.assertAlmostEqual(
                    max(abs(x) - h for x, h in zip(hit.scene_point, half, strict=True)),
                    0,
                    delta=1e-12,
                )

    def test_triangle_against_integer_hull(self):
        rng = Random(1938)

        def point():
            return tuple(rng.randrange(-24, 25) for _ in range(3))

        for case in range(320):
            tri = (point(), point(), point())
            a = point()
            b = a if case % 8 == 0 else point()
            radius = rng.random()
            mesh = Mesh(tri, [(0, 1, 2)])
            hit = mesh.query(a, b, radius)
            expected = _hull_distance(a, b, tri) - radius
            with self.subTest(case=case):
                self.assertAlmostEqual(hit.gap, expected, delta=1e-11)
                self.check_witnesses(hit, a, b, radius)
                self.assertAlmostEqual(mesh.query(b, a, radius).gap, expected, delta=1e-11)
                self.assertAlmostEqual(
                    mesh.query(hit.scene_point, hit.scene_point, 0).gap,
                    0,
                    delta=1e-11,
                )

    def test_bvh_matches_exhaustive_search_and_retains_face_ids(self):
        rng = Random(920)

        def point():
            return tuple(rng.uniform(-10, 10) for _ in range(3))

        vertices = []
        for _ in range(90):
            p = point()
            for _ in range(3):
                vertices.append(tuple(x + rng.uniform(-2, 2) for x in p))
        faces = [(i, i + 1, i + 2) for i in range(0, len(vertices), 3)]
        mesh = Mesh(vertices, faces)
        singles = [Mesh(vertices[i : i + 3], [(0, 1, 2)]) for i, _, _ in faces]
        for case in range(50):
            a, b, radius = point(), point(), rng.random()
            expected = min((m.query(a, b, radius).gap, i) for i, m in enumerate(singles))
            hit = mesh.query(a, b, radius)
            with self.subTest(case=case):
                self.assertEqual((hit.gap, hit.feature), expected)
                self.check_witnesses(hit, a, b, radius)

    def test_motion_bound(self):
        rng = Random(591)
        shapes = (
            Box((0, 1, 2), (0.1, 2.1, 1.6)),
            Mesh([(0, 0, -1), (-1, 2, 0), (3, 0, 1)], [(0, 1, 2)]),
        )

        def jitter(p, size):
            return tuple(x + rng.uniform(-size, size) for x in p)

        for _ in range(120):
            a, b = jitter((0, 0, 0), 3), jitter((0, 0, 0), 3)
            c, d = jitter(a, 0.1), jitter(b, 0.1)
            r, s = rng.random(), rng.random()
            bound = max(dist(a, c), dist(b, d)) + abs(r - s)
            for shape in shapes:
                gap1, gap2 = shape.query(a, b, r).gap, shape.query(c, d, s).gap
                self.assertLessEqual(abs(gap1 - gap2), bound + 1e-12)
