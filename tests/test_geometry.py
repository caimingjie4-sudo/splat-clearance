"""Analytic capsule queries, adversarial cases and input checks."""

import unittest
from dataclasses import FrozenInstanceError
from math import cos, dist, inf, nan, sin, sqrt

from splat_clearance.geometry import Box, Hit, Mesh

ORIGIN = (0, 0, 0)
UP = (0, 1, 0)
TRIANGLE = (ORIGIN, (0, 0, 3), (3, 0, 0))
FACE = ((0, 1, 2),)


class BoxTests(unittest.TestCase):
    def setUp(self):
        self.cube = Box(ORIGIN, (1, 1, 1))

    def test_sphere_tangent_and_inside(self):
        ball = (1.25, 0.75, 0.5)
        hit = self.cube.query(ball, ball, 0.25)
        self.assertEqual(hit, Hit(0, ball, (1, 0.75, 0.5), (1, 0.75, 0.5), (1, 0, 0), None))
        center = (0, 0, -0.75)
        hit = self.cube.query(center, center, 0.125)
        self.assertEqual(hit.gap, -0.375)
        self.assertEqual(hit.normal, (0, 0, -1))
        self.assertEqual(hit.body_point, (0, 0, -0.625))
        self.assertEqual(hit.scene_point, (0, 0, -1))

    def test_deepest_interior_point_is_not_an_endpoint(self):
        hit = self.cube.query((-3, 0, 0), (2, 0, 0), 0.25)
        self.assertEqual(hit.gap, -1.25)
        self.assertEqual(hit.axis_point, ORIGIN)
        self.assertEqual(hit.normal, (1, 0, 0))
        self.assertEqual(hit.scene_point, (1, 0, 0))
        self.assertIsNone(hit.feature)

    def test_crossing_slab_can_have_a_whole_interval_of_minima(self):
        box = Box(ORIGIN, (2, 1, 0.01))
        hit = box.query((-4, 0, 0), (3, 0, 0), 0)
        self.assertAlmostEqual(hit.gap, -0.01)
        self.assertLessEqual(abs(hit.axis_point[0]), 1.99 + 1e-14)

    def test_axis_parallel_to_a_face_and_corner_graze(self):
        on_face = self.cube.query((-2, 1, 0), (2, 1, 0), 0)
        self.assertEqual(on_face.gap, 0)
        at_edge = self.cube.query((0, 2, 0), (2, 0, 0), 0)
        self.assertEqual(at_edge.gap, 0)
        self.assertEqual(at_edge.scene_point, (1, 1, 0))

    def test_rounded_corner_is_not_an_inflated_box(self):
        point = (1.5, 1.5, 1.5)
        hit = self.cube.query(point, point, 0.6)
        self.assertAlmostEqual(hit.gap, sqrt(0.75) - 0.6)
        self.assertGreater(hit.gap, 0)
        self.assertLess(dist(hit.scene_point, (1, 1, 1)), 1e-15)

    def test_interior_stationary_point_outside_box_across_scales(self):
        for size in (1e-180, 1e-9, 1, 1e9, 1e180):
            box = Box(ORIGIN, (size, size, size))
            a, b = (size, 3 * size, 0), (3 * size, size, 0)
            hit = box.query(a, b, size / 4)
            with self.subTest(size=size):
                self.assertAlmostEqual(hit.gap / size, sqrt(2) - 0.25, delta=1e-14)
                self.assertLess(dist(hit.axis_point, (2 * size, 2 * size, 0)) / size, 1e-14)

    def test_oriented_box_uses_world_basis_vectors(self):
        c, s = cos(0.752), sin(0.752)
        axes = (c, 0, -s), UP, (s, 0, c)
        box = Box((4, -2, 7), (1, 2, 3), axes)
        a, b = (4 + 2 * c, -6, 7 - 2 * s), (4 + 2 * c, 2, 7 - 2 * s)
        hit = box.query(a, b, 0.4)
        self.assertAlmostEqual(hit.gap, 0.6, delta=1e-14)
        self.assertLess(dist(hit.normal, axes[0]), 1e-14)
        self.assertAlmostEqual(hit.scene_point[0], 4 + c, delta=1e-14)
        self.assertAlmostEqual(hit.scene_point[2], 7 - s, delta=1e-14)

    def test_rounded_axes_are_orthonormalized(self):
        box = Box(ORIGIN, (1, 1, 1), ((1.0000001, 0, 0), (1e-8, 1, 0), (0, 0, 1)))
        self.assertEqual(box.axes, self.cube.axes)


class MeshTests(unittest.TestCase):
    def setUp(self):
        self.mesh = Mesh(TRIANGLE, FACE)

    def test_faces_are_two_sided(self):
        for side in (-1, 1):
            hit = self.mesh.query((1, side, 1), (1, side * 2, 1), 0.75)
            self.assertEqual(hit.gap, 0.25)
            self.assertEqual(hit.normal, (0, side, 0))
            self.assertEqual(hit.scene_point, (1, 0, 1))
            self.assertEqual(hit.feature, 0)

    def test_closed_mesh_does_not_infer_solid_interior(self):
        tetra = Mesh(
            (ORIGIN, (4, 0, 0), (0, 4, 0), (0, 0, 4)),
            ((0, 2, 1), (1, 2, 3), (0, 3, 2), (0, 1, 3)),
        )
        center = (0.25, 0.25, 0.25)
        self.assertEqual(tetra.query(center, center, 0.125).gap, 0.125)

    def test_face_crossing_with_reversed_winding(self):
        a, b = (1, -3, 1), (1, 2, 1)
        first = self.mesh.query(a, b, 0.125)
        second = Mesh(TRIANGLE, [(0, 2, 1)]).query(b, a, 0.125)
        self.assertEqual(first.gap, second.gap)
        self.assertEqual(first.gap, -0.125)
        self.assertEqual(first.axis_point, first.scene_point)
        self.assertEqual(first.normal, UP)
        self.assertEqual(second.normal, (0, -1, 0))

    def test_coplanar_edge_crossing_and_tiny_signed_offsets(self):
        for height in (0, 1e-16, -1e-16):
            a, b = (-1.1, height, 1.21), (4.3, height, 1.72)
            hit = self.mesh.query(a, b, 0)
            self.assertEqual(hit.gap, abs(height))
            self.assertEqual(hit.normal, UP if height >= 0 else (0, -1, 0))
            self.assertEqual(hit.scene_point[1], 0)

    def test_nearest_to_edge_interior_and_vertex(self):
        edge = self.mesh.query((2, -2, 2), (2, 2, 2), 0.5)
        self.assertAlmostEqual(edge.gap, sqrt(0.5) - 0.5)
        self.assertLess(dist(edge.scene_point, (1.5, 0, 1.5)), 1e-14)
        self.assertLess(dist(edge.axis_point, (2, 0, 2)), 1e-14)
        vertex = self.mesh.query((4, 2, -1), (4, -2, -1), 0.5)
        self.assertAlmostEqual(vertex.gap, sqrt(2) - 0.5)
        self.assertEqual(vertex.scene_point, (3, 0, 0))

    def test_sphere_closest_to_an_edge(self):
        p = (2, 1, 2)
        hit = self.mesh.query(p, p, 0.25)
        self.assertEqual(hit.scene_point, (1.5, 0, 1.5))
        self.assertAlmostEqual(hit.gap, sqrt(1.5) - 0.25)

    def test_parallel_segment_overlaps_edge_and_near_parallel_is_interior(self):
        self.assertEqual(self.mesh.query((-2, 0, 0), (2, 0, 0), 0).gap, 0)
        hit = self.mesh.query((0.25, -1e-10, -1), (2.75, 1e-10, -1), 0.25)
        self.assertAlmostEqual(hit.gap, 0.75)
        self.assertLess(dist(hit.scene_point, (1.5, 0, 0)), 1e-12)

    def test_thin_triangle_has_a_stable_plane(self):
        q = (1.123456789, 1.234567891, 1.456789123)
        r = (0.97 * q[0], 0.97 * q[1], 0.97 * q[2] + 1e-12)
        mesh = Mesh((ORIGIN, q, r), FACE)
        centroid = tuple((x + y) / 3 for x, y in zip(q, r, strict=True))
        self.assertLess(mesh.query(centroid, centroid, 0).gap, 1e-14)

    def test_uniform_scaling_and_rotation(self):
        c, s = cos(0.345), sin(0.345)
        for size in (1e-10, 0.005, 1, 1e8):

            def transform(p, size=size):
                x, y, z = p
                return (x * c - y * s) * size, (x * s + y * c) * size, z * size

            mesh = Mesh(map(transform, TRIANGLE), FACE)
            hit = mesh.query(transform((1, -3, 1)), transform((1, -1, 1)), size / 4)
            self.assertAlmostEqual(hit.gap / size, 0.75, delta=1e-14)
            self.assertLess(dist(hit.normal, (s, -c, 0)), 1e-14)
            self.assertLess(dist(hit.scene_point, transform((1, 0, 1))) / size, 1e-14)

    def test_exact_ties_keep_first_original_face(self):
        faces = [(0, 2, 1)] + [(0, 1, 2)] * 9
        hit = Mesh(TRIANGLE, faces).query((1, -2, 1), (1, 2, 1), 0)
        self.assertEqual(hit.feature, 0)
        self.assertEqual(hit.normal, (0, -1, 0))


class ValidationTests(unittest.TestCase):
    def test_nonfinite_values_wrong_dimensions_and_negative_radius(self):
        for shape in (Box(ORIGIN, (1, 1, 1)), Mesh(TRIANGLE, FACE)):
            for radius in (-0.1, inf, nan, True, "1", 10**500):
                with self.assertRaises(ValueError):
                    shape.query(ORIGIN, UP, radius)
            for point in ((0,), (0, 1, 2, 3), (0, None, 0), (nan, 0, 0), (0, -inf, 0)):
                with self.assertRaises(ValueError):
                    shape.query(ORIGIN, point, 0)

    def test_bad_box_dimensions_and_frames(self):
        for half in ((1, 0, 1), (1, -1, 1), (1, nan, 1)):
            with self.assertRaises(ValueError):
                Box(ORIGIN, half)
        for axes in (
            (UP, UP, UP),
            ((-1, 0, 0), UP, (0, 0, 1)),
            ((1.1, 0, 0), UP, (0, 0, 1)),
            ((1, 0, 0), (0.01, 1, 0), (0, 0, 1)),
        ):
            with self.assertRaises(ValueError):
                Box(ORIGIN, (1, 1, 1), axes)

    def test_bad_mesh_and_degenerate_triangles(self):
        for face in ((0, 1, 3), (0, 1, -1), (0, 0, 1), (1, 2), (0, True, 2), (0, 1.0, 2)):
            with self.assertRaisesRegex(ValueError, "face 0"):
                Mesh(TRIANGLE, [face])
        for last in ((2, 0, 0), (2, 1e-15, 0)):
            with self.assertRaisesRegex(ValueError, "face 1"):
                Mesh((*TRIANGLE, last), [FACE[0], (0, 2, 3)])
        with self.assertRaises(ValueError):
            Mesh(TRIANGLE, [])
        with self.assertRaises(ValueError):
            Mesh((ORIGIN, UP, (0, nan, 0)), FACE)

    def test_input_snapshots_and_results_are_immutable(self):
        points = [list(p) for p in TRIANGLE]
        faces = [list(FACE[0])]
        box = Box(points[0], [1, 2, 3])
        mesh = Mesh(points, faces)
        points[0][0] = 12
        faces[0].clear()
        self.assertEqual(box.center, ORIGIN)
        self.assertEqual(mesh.vertices, TRIANGLE)
        self.assertEqual(mesh.faces, FACE)
        with self.assertRaises(FrozenInstanceError):
            box.center = UP
        with self.assertRaises(FrozenInstanceError):
            mesh.faces = ()
        hit = mesh.query(ORIGIN, UP, 0)
        with self.assertRaises(FrozenInstanceError):
            hit.gap = 3
