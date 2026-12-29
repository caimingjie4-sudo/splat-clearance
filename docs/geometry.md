# Capsule clearance

A query measures one capsule against one static object at a single instant.
All points must share a right-handed, Y-up frame in metres. Load and register
your scene and motion before querying. The calculation uses the supplied solid
boxes or triangle surfaces. Gaussian positions, colours and opacity have no
effect on the gap.

## Choose a scene representation

| Object | What the query measures | Example use |
| --- | --- | --- |
| `Box(center, half_extents, axes)` | Signed distance to a solid, minus the capsule radius | A measured cabinet, wall or door leaf with thickness |
| `Mesh(vertices, faces)` | Unsigned distance to a two-sided surface, minus the capsule radius | A surveyed surface or a thin partition |

A capsule is the union of radius-`r` balls centred on the closed segment
from `a` to `b`. Equal endpoints give a sphere. A zero radius gives a segment
or point. Both shapes implement `query(a, b, radius) -> Hit`.

```python
from splat_clearance.geometry import Box, Mesh

wall = Box((0, 1, 0), (0.25, 1, 2))
panel = Mesh([(0, 0, -2), (0, 2, 0), (0, 0, 2)], [(0, 1, 2)])
a, b = (0.5, 0.5, 0), (0.5, 1.5, 0)
assert wall.query(a, b, 0.125).gap == 0.125
assert panel.query(a, b, 0.125).gap == 0.375

# A segment through the centre shows the difference between the models.
a, b = (-1, 1, 0), (1, 1, 0)
assert wall.query(a, b, 0.125).gap == -0.375
assert panel.query(a, b, 0.125).gap == -0.125
```

A sphere entirely inside a closed mesh can have a **positive** gap. Mesh
queries make no inside/outside inference. A zero-radius segment crossing a
triangle has gap zero, just like a point touching it. Use a solid model when
occupancy or wall thickness matters.

Coordinates and the nonnegative radius must be finite numbers. Box
half-extents must be positive. The optional `axes` are the local X, Y and Z
unit vectors expressed in world coordinates, in that order. They default to
the world axes. Supply a right-handed orthonormal frame. Length errors and
pairwise dot products of magnitude up to `1e-6` are accepted and the frame
is orthonormalized, preserving the X direction and XY plane.

Each face contains three zero-based integer indices into `vertices`. A mesh
needs at least one face. Repeated or collinear vertices within a triangle are
invalid. Triangles with twice the area at most `1e-14` times their longest
squared edge length are also rejected. Invalid faces raise `ValueError` with
the original face index. Objects keep immutable snapshots of their inputs.

## Read a hit

The returned `Hit` contains world-space witnesses. The sign of `gap` describes
nominal separation, contact or overlap. The geometry layer returns the numeric
gap. The motion analysis applies its own touch tolerance and uncertainty model.

| Field | Meaning |
| --- | --- |
| `gap` | Minimum axis distance under the selected model, minus radius, in metres |
| `axis_point` | One minimizing point on the axis segment |
| `scene_point` | Corresponding point on the box boundary or triangle surface |
| `normal` | Outward unit vector for a box, or a unit vector from a mesh towards the axis when separated |
| `body_point` | Point on the selected axis ball in direction `-normal` |
| `feature` | Original zero-based triangle index, or `None` for a box |

Up to floating-point roundoff the witnesses satisfy

```text
body_point = axis_point - radius * normal
body_point - scene_point = gap * normal
```

For positive gaps the points witness Euclidean clearance. During overlap the
selected ball's radial point may lie inside the full capsule. **A negative
gap does not specify the minimum translation needed to separate the objects.**
The most negative gap for a mesh is `-radius`.

Multiple witnesses may attain the same minimum. For exact box face ties at
an interior or boundary point, local X precedes Y and Z, with the positive
face chosen at a zero coordinate. For exact mesh distance ties the lowest face
index wins. At zero axis-to-triangle distance the normal follows the winding
`unit((q - p) × (r - p))`. Reversing the winding changes this convention.
Reversing a segment or rounding input values may select another minimizer.

## Solid box algorithm

Transform the segment into the box frame. At local point `x` with half-extents
`h`, set `q = abs(x) - h` component by component. The signed Euclidean
distance is

```text
D(x) = length(max(q, 0)) + min(max(q.x, q.y, q.z), 0)
gap  = min over 0 <= t <= 1 of D(a + t * (b - a)) - radius
```

Clip the segment against the three slabs of the box.

1. If there is an interior or boundary interval, its minimum dominates all
   exterior points. Within this interval the distance is the maximum of
   six affine signed face offsets. Check the interval ends and the crossings
   of falling lines with flat or rising lines. These include a minimizer
   even when a whole interval attains the minimum.
2. Otherwise, split at all slab crossings. Each open piece has a fixed set
   of coordinates outside their slabs. Its squared distance is a sum of
   squared affine offsets. Evaluate the stationary point clamped to that
   piece, or one endpoint if the distance is constant. Choose the smallest
   distance over all pieces.

The number of candidates is bounded independently of segment length. Both
time and working space are constant. This accounts for rounded Euclidean
clearance around edges and corners, including minima between the endpoints.

## Triangle surface algorithm

For a triangle, minimize absolute signed height above its plane along the
axis. A crossing gives zero height. Otherwise an endpoint is optimal.
Project the chosen point onto the plane. If the projection is inside the
triangle, the plane lower bound is attained.

Otherwise a minimizing pair exists on one of the three edges. For a segment
parallel to the plane whose projection enters the face, the same minimum is
attained at the entry edge. For each edge, solve the two-line common
perpendicular when it lies on both finite segments. Boundary candidates
come from projecting endpoints onto the opposite segment and clamping.
These also handle parallel segments, endpoints, vertices and point queries.

The mesh builds a bounding volume hierarchy (BVH). At each split it sorts
triangle bounds along the widest node axis and divides at the median. A leaf
contains at most four triangles. The distance between the segment's axis-aligned
bounds and a node's bounds is a lower bound for the entire subtree. Search
nearer nodes first and prune when that bound exceeds the best axis distance
plus a roundoff allowance. All faces that survive pruning use the analytic
query above.

With `V` vertices and `F` faces the implementation takes
`O(V + F log² F)` build time and `O(V + F)` storage. Query work scales with
visited nodes, up to `O(F)`, with `O(log F)` traversal space. Overlapping
triangles or long diagonal segments with large bounds can reduce pruning.
Reuse the mesh for successive poses.

## Numerical and modelling limits

Queries use binary64 floating-point arithmetic and finite candidate sets.
They do not discretize the capsule axis. Thin triangles or cross products
with a large orthogonality residual trigger a one-time rational recomputation
of the cross product from the input floats. The stored normal remains
floating point. Plane and common-perpendicular dot products within
`8 * machine_epsilon * sum(abs(products))` of zero are treated as zero to
limit sign changes caused by cancellation. The BVH adds 16 units in the
last place of the largest coordinate magnitude to its pruning threshold.
This allowance only affects traversal.

Keep the origin near the scene. Large offsets can erase small gaps, and
squared lengths and intermediate products must fit the floating-point range.
Directions near zero distance or at tied features can be sensitive to
roundoff. These calculations cannot establish the accuracy of registration,
body radii, motion interpolation or reconstructed surfaces.

For corresponding endpoints moving from `a, b` to `c, d`, a fixed segment
parameter moves by at most `max(distance(a, c), distance(b, d))`. Both
point-distance functions are 1-Lipschitz. Taking the minimum over the axis
preserves this bound on change in gap at fixed radius. Add the absolute
change in radius if it varies. A single query has no time interval and cannot
rule out a collision between two poses.

## Verify locally

With the package installed, run
`python -m unittest discover -s tests -p "test_geometry*.py" -v` from the
repository root. The tests include analytic cases, immutable inputs, scale
and rotation checks, comparisons to exhaustive face queries and independent
reference calculations. The box reference minimizes a convex function of
one parameter numerically. The triangle reference finds the closest point
to the origin in the convex hull of six endpoint–vertex differences, using
integer simplex inclusion tests on synthetic coordinates.
