"""Analytic capsule queries in a common world frame, in metres."""

from __future__ import annotations

import itertools
from collections.abc import Iterable
from dataclasses import dataclass, field
from fractions import Fraction
from math import dist, hypot, isfinite, ulp
from numbers import Real
from sys import float_info

Point = tuple[float, float, float]
Frame = tuple[Point, Point, Point]
Face = tuple[int, int, int]
_IDENTITY: Frame = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _number(value, name: str) -> float:
    if isinstance(value, Real) and not isinstance(value, bool):
        try:
            if isfinite(value):
                return float(value)
        except OverflowError:
            pass
    raise ValueError(f"{name} must be a finite number")


def _triple(values, name: str):
    try:
        if isinstance(values, (dict, set, frozenset, bytes, bytearray)):
            raise TypeError
        x, y, z = values
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must have three ordered components") from exc
    return x, y, z


def _point(values, name: str) -> Point:
    x, y, z = _triple(values, name)
    return _number(x, name), _number(y, name), _number(z, name)


def _capsule(a: Point, b: Point, radius: float) -> tuple[Point, Point, float]:
    radius = _number(radius, "radius")
    if radius < 0:
        raise ValueError("radius must be nonnegative")
    return _point(a, "a"), _point(b, "b"), radius


def _sub(a, b):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _scaled(a, s):
    return a[0] * s, a[1] * s, a[2] * s


def _offset(a, d, t):
    return a[0] + d[0] * t, a[1] + d[1] * t, a[2] + d[2] * t


def _lerp(a, b, t):
    if t <= 0:
        return a
    if t >= 1:
        return b
    if t > 0.5:
        return _offset(b, _sub(a, b), 1 - t)
    return _offset(a, _sub(b, a), t)


def _unit(v):
    length = hypot(*v)
    if not length or not isfinite(length):
        raise ValueError("cannot normalize a zero or out-of-range vector")
    return v[0] / length, v[1] / length, v[2] / length


@dataclass(frozen=True, slots=True)
class Hit:
    """A gap and its world-space witnesses. Mesh face indices start at zero."""

    gap: float
    axis_point: Point
    body_point: Point
    scene_point: Point
    normal: Point
    feature: int | None


def _hit(distance, axis, scene, normal, radius, feature=None):
    body = _offset(axis, normal, -radius)
    if not all(map(isfinite, (distance - radius, *axis, *scene, *body, *normal))):
        raise ValueError("geometry exceeds floating-point range")
    return Hit(distance - radius, axis, body, scene, normal, feature)


def _frame(axes: Frame) -> Frame:
    x, y, z = (_point(v, "axis") for v in _triple(axes, "axes"))
    if (
        max(abs(hypot(*v) - 1) for v in (x, y, z)) > 1e-6
        or max(abs(_dot(x, y)), abs(_dot(x, z)), abs(_dot(y, z))) > 1e-6
        or _dot(_cross(x, y), z) <= 0
    ):
        raise ValueError("axes must form a right-handed orthonormal frame")
    # Remove roundoff in the supplied basis before using its transpose as inverse.
    x = _unit(x)
    z = _unit(_cross(x, y))
    return x, _cross(z, x), z


def _local(p, center, axes):
    v = _sub(p, center)
    return _dot(v, axes[0]), _dot(v, axes[1]), _dot(v, axes[2])


def _direction(v, axes):
    x, y, z = axes
    return _offset(_offset(_scaled(x, v[0]), y, v[1]), z, v[2])


def _clamp(p, h):
    return (
        max(-h[0], min(h[0], p[0])),
        max(-h[1], min(h[1], p[1])),
        max(-h[2], min(h[2], p[2])),
    )


def _box_parameter(a: Point, b: Point, h: Point) -> float:
    """Minimize the solid box signed distance on the local segment."""
    if a == b:
        return 0.0
    d = _sub(b, a)
    if not all(map(isfinite, d)):
        raise ValueError("box query exceeds floating-point range")
    cuts = [0.0, 1.0]
    enter, leave = 0.0, 1.0
    for i in range(3):
        if d[i] == 0:
            if abs(a[i]) > h[i]:
                enter = float("inf")
            continue
        t0 = (-h[i] - a[i]) / d[i]
        t1 = (h[i] - a[i]) / d[i]
        if t0 > t1:
            t0, t1 = t1, t0
        enter, leave = max(enter, t0), min(leave, t1)
        if 0 < t0 < 1:
            cuts.append(t0)
        if 0 < t1 < 1:
            cuts.append(t1)

    if enter <= leave:
        # Inside, distance is the upper envelope of six affine functions.
        planes = [(s * a[i] - h[i], s * d[i]) for i in range(3) for s in (-1, 1)]
        times = [enter, leave]
        for c, m in planes:
            if m < 0:
                for k, n in planes:
                    if n >= 0:
                        t = (c - k) / (n - m)
                        if enter < t < leave:
                            times.append(t)
        return min(times, key=lambda t: max(c + m * t for c, m in planes))

    # Outside, squared distance is quadratic between successive slab crossings.
    cuts.sort()
    best = float("inf")
    result = 0.0
    for left, right in itertools.pairwise(cuts):
        mid = _lerp(a, b, (left + right) / 2)
        active = [i for i in range(3) if d[i] and abs(mid[i]) > h[i]]
        t = left
        if active:
            # Rescale the derivative to avoid squaring the length scale.
            scale = max(abs(d[i]) for i in active)
            num = den = 0.0
            for i in active:
                speed = d[i] / scale
                bound = h[i] if mid[i] > 0 else -h[i]
                num += (bound - a[i]) * speed
                den += speed * speed
            t = max(left, min(right, (num / den) / scale))
        p = _lerp(a, b, t)
        distance = dist(p, _clamp(p, h))
        if distance < best:
            best, result = distance, t
    return result


@dataclass(frozen=True, slots=True)
class Box:
    """Solid oriented box. Each vector in axes is a local axis in world space."""

    center: Point
    half_extents: Point
    axes: Frame = _IDENTITY

    def __post_init__(self):
        center = _point(self.center, "center")
        half = _point(self.half_extents, "half_extents")
        if min(half) <= 0:
            raise ValueError("half_extents must be positive")
        object.__setattr__(self, "center", center)
        object.__setattr__(self, "half_extents", half)
        object.__setattr__(self, "axes", _frame(self.axes))

    def query(self, a: Point, b: Point, radius: float) -> Hit:
        """Return the minimum signed point-to-box distance minus radius."""
        a, b, radius = _capsule(a, b, radius)
        h = self.half_extents
        start = _local(a, self.center, self.axes)
        end = _local(b, self.center, self.axes)
        t = _box_parameter(start, end, h)
        p = _lerp(start, end, t)
        axis = _lerp(a, b, t)
        delta = _sub(p, _clamp(p, h))
        distance = hypot(*delta)
        if distance:
            normal = _unit(_direction(_unit(delta), self.axes))
        else:
            # On the medial axis several faces can have the same depth.
            i = max(range(3), key=lambda j: abs(p[j]) - h[j])
            distance = abs(p[i]) - h[i]
            normal = _scaled(self.axes[i], -1.0 if p[i] < 0 else 1.0)
        scene = _offset(axis, normal, -distance)
        return _hit(distance, axis, scene, normal, radius)


def _face(indices, count: int, index: int) -> Face:
    face = _triple(indices, f"face {index}")
    for v in face:
        if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v < count:
            raise ValueError(f"face {index} needs integer indices in [0, {count})")
    return face


def _face_normal(p, q, r, index):
    u, v = _sub(q, p), _sub(r, p)
    lengths = hypot(*u), hypot(*v), dist(q, r)
    shortest, size = min(lengths), max(lengths)
    cross = _cross(u, v)
    area2 = hypot(*cross)
    if shortest * shortest < float_info.min or not isfinite(size * size):
        raise ValueError(f"degenerate or out-of-range triangle at face {index}")
    orthogonality = max(abs(_dot(u, cross)), abs(_dot(v, cross)))
    if area2 < 1e-5 * size * size or orthogonality > 8 * float_info.epsilon * area2 * size:
        # Slivers amplify cancellation in the cross product. Recompute once
        # at construction, using exact differences of the supplied floats.
        x, y, z = (tuple(map(Fraction, v)) for v in (p, q, r))
        cross = tuple(map(float, _cross(_sub(y, x), _sub(z, x))))
        area2 = hypot(*cross)
    if not isfinite(area2) or area2 <= 1e-14 * size * size:
        raise ValueError(f"degenerate or ill-conditioned triangle at face {index}")
    return _unit(cross)


def _height(v, normal):
    # Cancellation can turn a coplanar intersection into a spurious tiny
    # separation with an unstable sign. Scale by the terms being cancelled.
    x, y, z = v[0] * normal[0], v[1] * normal[1], v[2] * normal[2]
    height = x + y + z
    if not isfinite(height):
        raise ValueError("geometry exceeds floating-point range")
    if abs(height) <= 8 * float_info.epsilon * (abs(x) + abs(y) + abs(z)):
        return 0.0
    return height


def _edge_pair(a, b, d, dd, p, q, normal):
    """Closest points on two segments, with the first allowed to be a point."""
    e = _sub(q, p)
    ee = _dot(e, e)
    u = _sub(p, a)
    on_edge = _lerp(p, q, -_dot(u, e) / ee)
    best = dist(a, on_edge), a, on_edge
    if not dd:
        direction = _unit(_sub(a, on_edge)) if best[0] else normal
        return best[0], a, on_edge, direction

    # Interior stationary pair. A cross product avoids subtracting two
    # nearly equal squared terms in the parallel case.
    n = _cross(d, e)
    length = hypot(*n)
    if length:
        unit = _unit(n)
        t = _dot(_cross(u, e), unit) / length
        s = _dot(_cross(u, d), unit) / length
        if 0 <= t <= 1 and 0 <= s <= 1:
            axis = _lerp(a, b, t)
            # Use the common perpendicular directly. Subtracting two
            # independently interpolated points loses the direction near zero.
            height = _height(u, unit)
            scene = _offset(axis, unit, height)
            if dist(scene, _lerp(p, q, s)) <= 16 * ulp(max(hypot(*d), hypot(*e))):
                direction = _scaled(unit, -1 if height > 0 else 1) if height else normal
                return abs(height), axis, scene, direction
            # Ill-conditioned line parameters. Project again before comparing
            # to the boundary so every candidate lies on the finite edge.
            scene = _lerp(p, q, _dot(_sub(axis, p), e) / ee)
            best = min(best, (dist(axis, scene), axis, scene))

    on_edge = _lerp(p, q, _dot(_sub(b, p), e) / ee)
    on_axis_p = _lerp(a, b, _dot(u, d) / dd)
    on_axis_q = _lerp(a, b, _dot(_sub(q, a), d) / dd)
    distance, axis, scene = min(
        best,
        (dist(b, on_edge), b, on_edge),
        (dist(on_axis_p, p), on_axis_p, p),
        (dist(on_axis_q, q), on_axis_q, q),
    )
    direction = _unit(_sub(axis, scene)) if distance else normal
    return distance, axis, scene, direction


def _triangle_pair(a, b, d, dd, p, q, r, normal):
    """Minimize over the plane first, then the three boundary edges."""
    ha = _height(_sub(a, p), normal)
    hb = _height(_sub(b, p), normal)
    if (ha < 0 < hb) or (hb < 0 < ha):
        axis = _lerp(a, b, ha / (ha - hb))
        height = 0.0
    elif abs(ha) <= abs(hb):
        axis, height = a, ha
    else:
        axis, height = b, hb

    scene = _offset(axis, normal, -height)
    edges = (p, q), (q, r), (r, p)
    for start, end in edges:
        if _dot(_cross(_sub(end, start), _sub(scene, start)), normal) < 0:
            break
    else:
        direction = normal if height >= 0 else _scaled(normal, -1)
        return abs(height), axis, scene, direction

    return min(_edge_pair(a, b, d, dd, x, y, normal) for x, y in edges)


@dataclass(frozen=True, slots=True)
class _Node:
    low: Point
    high: Point
    indices: tuple[int, ...] = ()
    children: tuple[_Node, ...] = ()

    def lower_bound(self, lo: Point, hi: Point) -> float:
        """Distance between the node bounds and the segment's bounds."""
        return hypot(
            max(0.0, self.low[0] - hi[0], lo[0] - self.high[0]),
            max(0.0, self.low[1] - hi[1], lo[1] - self.high[1]),
            max(0.0, self.low[2] - hi[2], lo[2] - self.high[2]),
        )


def _tree(bounds, indices) -> _Node:
    low = tuple(min(bounds[j][0][i] for j in indices) for i in range(3))
    high = tuple(max(bounds[j][1][i] for j in indices) for i in range(3))
    if len(indices) <= 4:
        return _Node(low, high, tuple(indices))
    axis = max(range(3), key=lambda i: high[i] - low[i])
    indices.sort(key=lambda j: bounds[j][0][axis] + bounds[j][1][axis])
    mid = len(indices) // 2
    children = _tree(bounds, indices[:mid]), _tree(bounds, indices[mid:])
    return _Node(low, high, children=children)


@dataclass(frozen=True, slots=True, init=False)
class Mesh:
    """Static two-sided triangle surface with a bounding volume hierarchy."""

    vertices: tuple[Point, ...]
    faces: tuple[Face, ...]
    _normals: tuple[Point, ...] = field(init=False, repr=False, compare=False)
    _root: _Node = field(init=False, repr=False, compare=False)

    def __init__(self, vertices: Iterable[Point], faces: Iterable[Face]):
        if any(isinstance(v, (dict, set, frozenset)) for v in (vertices, faces)):
            raise ValueError("vertices and faces must be ordered")
        try:
            points = tuple(_point(v, f"vertex {i}") for i, v in enumerate(vertices))
            triangles = tuple(_face(f, len(points), i) for i, f in enumerate(faces))
        except TypeError as exc:
            raise ValueError("vertices and faces must be iterable") from exc
        if not triangles:
            raise ValueError("mesh needs at least one triangle")
        normals = []
        bounds = []
        for i, (j, k, m) in enumerate(triangles):
            p, q, r = points[j], points[k], points[m]
            normals.append(_face_normal(p, q, r, i))
            low = tuple(map(min, p, q, r))
            high = tuple(map(max, p, q, r))
            bounds.append((low, high))
        object.__setattr__(self, "vertices", points)
        object.__setattr__(self, "faces", triangles)
        object.__setattr__(self, "_normals", tuple(normals))
        object.__setattr__(self, "_root", _tree(bounds, list(range(len(bounds)))))

    def bounds_distance(self, lo: Point, hi: Point) -> float:
        """Lower bound on the surface distance for points in a world-space box."""
        return self._root.lower_bound(lo, hi)

    def query(self, a: Point, b: Point, radius: float) -> Hit:
        """Return the minimum unsigned axis-to-surface distance minus radius."""
        a, b, radius = _capsule(a, b, radius)
        d = _sub(b, a)
        dd = _dot(d, d)
        if not isfinite(dd) or (dd == 0 and a != b):
            raise ValueError("capsule axis exceeds floating-point range")
        lo, hi = tuple(map(min, a, b)), tuple(map(max, a, b))
        best = float("inf")
        feature = len(self.faces)
        vertices = self.vertices
        # Roundoff at a box boundary must not hide coincident faces.
        slack = 16 * ulp(max(map(abs, (*lo, *hi, *self._root.low, *self._root.high))))
        stack = [(0.0, self._root)]
        while stack:
            bound, node = stack.pop()
            if bound > best + slack:
                continue
            if node.children:
                left, right = node.children
                dl, dr = left.lower_bound(lo, hi), right.lower_bound(lo, hi)
                if dl > dr:
                    dl, dr, left, right = dr, dl, right, left
                if dr <= best + slack:
                    stack.append((dr, right))
                if dl <= best + slack:
                    stack.append((dl, left))
                continue
            for i in node.indices:
                j, k, m = self.faces[i]
                distance, axis, scene, normal = _triangle_pair(
                    a, b, d, dd, vertices[j], vertices[k], vertices[m], self._normals[i]
                )
                if distance < best or (distance == best and i < feature):
                    best, feature = distance, i
                    result = axis, scene, normal
        if not isfinite(best):
            raise ValueError("geometry exceeds floating-point range")
        return _hit(best, *result, radius, feature)
