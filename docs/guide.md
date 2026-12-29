# Case format and measurement guide

[Overview](../README.md) · [中文](guide_zh.md) · [Geometry](geometry.md) · [Checks](validation.md)

## A minimal case

Start from [thin-wall.json](../examples/thin-wall.json). To inspect a larger working file, run `splat-clearance demo -o studio-run` and examine `studio-run/case.json` alongside `studio.ply`. Commands below assume the package is installed.

```json
{
  "format": "splat-clearance/1",
  "title": "Side pass",
  "near_m": 0.05,
  "uncertainty_m": 0.005,
  "scene": [{"id": "wall", "type": "box", "center": [0, 1, 0], "size": [0.1, 2, 3]}],
  "body": [{"id": "hand", "a": "wrist", "b": "wrist", "radius": 0.04}],
  "motions": [{"id": "slide", "frames": [
    {"time": 0, "joints": {"wrist": [0.15, 1, -0.5]}},
    {"time": 1, "joints": {"wrist": [0.15, 1,  0.5]}}
  ]}]
}
```

At any time the gap is `0.15 − 0.05 − 0.04 = 0.06 m`. Save the JSON as `slide.json` and run `splat-clearance run slide.json -o slide-report`. Use a fresh output directory. The Python equivalent is

```python
from splat_clearance.model import load_case
from splat_clearance.analysis import analyze

case = load_case("slide.json")
result = analyze(case, tolerance_m=0.001, budget=128)
print(result["motions"][0]["minimum"])
```

Use `parse_case(mapping, directory=".")` for in-memory input. `splat_clearance.report.export(case, existing_directory)` writes new files to an existing directory. The CLI stages output in a temporary directory before moving it into place.

## Coordinate contract

Use a **right-handed, Y-up world frame in metres** with the origin near the scene. Supply seconds from a common start. All inline positions, sizes, radii, thresholds and allowances are in metres. World axes are orthogonal. Quaternions use `[w, x, y, z]` and are normalized. The demo walks along +Z.

For each external file, supply `registration`. The transform is `world = translation + R(rotation) × (source × scale_to_m)`. Scale is required and positive. The rotation defaults to identity and translation to zero. Translation is in world metres. For millimetres use `0.001`. Resolve any handedness change before input. Use a measured baseline to establish scale and separate landmarks to verify orientation and offset. Check the pose against the scene throughout the recording. A visually plausible overlay can still be misregistered.

| Field | Requirements |
| --- | --- |
| `format` | Exactly `splat-clearance/1` |
| `title` | Optional printable text, 1–92 characters |
| `scene` | 1–2,048 static obstacles with unique IDs |
| `body` | 1–256 capsules with unique IDs. Each has `a` and `b` joint names and a fixed positive `radius`. Equal endpoints give a sphere |
| `motions` | 1–32 motions with unique IDs. Each needs 1–100,000 frames. Each frame supplies `time` in [0, 10⁷] and a `joints` object. Times increase by at least 10⁻⁸ s. Every referenced joint must be present. Extra joints are discarded |
| `near_m` | Optional illustrative near-distance threshold, default 0.05 |
| `uncertainty_m` | Optional absolute gap allowance for combined modelling errors, default 0 |
| `splats` | Optional local uncompressed 3DGS PLY with explicit registration |

Use IDs starting with an ASCII letter, followed by up to 63 ASCII letters, digits, hyphens or underscores. The case file has a 64 MiB limit. Use relative paths within its directory and forward slashes. Duplicate JSON keys, non-finite values in measured fields and unknown schema fields are rejected. Use trusted local files. Subsampling does not validate every PLY row.

## Measurements and appearance

Choose one of these `scene` entries per obstacle. The optional `color` is an RGB hex string. Include floors only when you intend to measure ground contact.

```json
[
  {"id":"box1","type":"box","center":[0,0.5,0],"size":[1,1,2],"rotation":[1,0,0,0]},
  {"id":"panel","type":"mesh","vertices":[[0,0,0],[0,2,0],[1,0,0]],"faces":[[0,1,2]]},
  {"id":"surface","type":"obj","file":"panel.obj","registration":{"scale_to_m":0.001}}
]
```

* `box` uses full local dimensions. The low-level `Box` constructor and exported `half_extents` use half dimensions. For a solid, minimize signed point-to-box distance along the axis and subtract the radius.
* `mesh` uses zero-based triangle indices. For `obj` export only triangulated geometry with xyz vertices. Face tokens may use signed OBJ indices and texture or normal suffixes. Material references are ignored. Meshes support up to one million vertices and one million faces each. They measure distance to a two-sided sheet minus the radius. A body wholly inside a closed mesh can therefore have a positive gap.
* For an appearance layer add this entry to the case root.

```json
{"splats":{"file":"scene.ply","registration":{"scale_to_m":1,"rotation":[1,0,0,0],"translation":[0,0,0]}}}
```

The reader accepts PLY 1.0 ASCII and little- or big-endian binary with one nonempty vertex element. Required floating-point properties are `x y z`, `f_dc_0..2`, `opacity`, `scale_0..2` and `rot_0..3`. Use raw opacity logits, logarithmic standard deviations and normalized WXYZ rotations. Additional scalar properties are skipped. Compressed formats and ordinary RGB point clouds are unsupported.

The WebGL 2 preview projects anisotropic Gaussian ellipses using an orthographic camera, depth sorting, alpha blending and DC colour. Higher-order view effects are omitted. Default systematic sampling shows up to 20,000 splats, adjustable to 100,000 using `--splat-limit`. The 2D fallback approximates splats with circles and may skip mesh faces when drawing large surfaces. Measurement always uses the full supplied proxies. Use `--data-only` to skip the viewer and splat decoding. Omit `splats` entirely if the PLY is unavailable.

Convention references include the upstream [PLY fields and parameter transforms](https://github.com/graphdeco-inria/gaussian-splatting/blob/main/scene/gaussian_model.py), [quaternion layout](https://github.com/graphdeco-inria/gaussian-splatting/blob/main/utils/general_utils.py) and [DC colour convention](https://github.com/graphdeco-inria/gaussian-splatting/blob/main/utils/sh_utils.py). No upstream renderer is required.

## Draft a box from an isolated region

```sh
splat-clearance fit-box studio-run/studio.ply --scale-to-m 1 --roi 0.4 -0.1 -0.77 1.21 1 0.77
```

The six ROI values are world minimum XYZ followed by maximum XYZ. Use `--rotation W X Y Z` and `--translation X Y Z` for source registration. `--box-rotation` specifies the orientation of the proposed box in the world. The command streams all vertices, keeps centres inside the ROI with alpha at least `--min-alpha` (default 0.5), and trims `floor(n × trim)` extremes on each end of each axis in the box frame. `--trim` defaults to 0 and accepts up to 0.25. Between eight and one million centres are required.

The demo selects 4,066 centres. Expect dimensions around `[0.76, 0.92, 1.52]` m. The command prints a draft to standard output. Inspect all sides against independent dimensions. Missing surfaces, background points and trimming can bias a fit. Give the accepted box a unique ID and add it to `scene` manually.

## Body input and time search

The [joint example](../examples/joint_positions.py) uses positions in the [first 22 joint slots](https://github.com/vchoutas/smplx/blob/main/smplx/joint_names.py) with explicit source scale and frames per second. Supply a sequence shaped `T × J × 3` with `J ≥ 22` in the listed order. Raw axis angles, shape coefficients, skeleton-local translations and model files need separate processing. `body_template()` supplies 16 illustrative capsules. Fit radii and any additional extremities to your own data. The studio adds two hands. Verify permissions independently.

1. For each pose evaluate every capsule against every static obstacle. The report retains the nearest part per obstacle, with axis, body and scene witnesses and a normal. Face indices are zero-based. See [the geometry derivation](geometry.md).
2. Assume linear joint positions between poses. For a fixed pair, let `D` be the larger endpoint displacement over a subinterval. With endpoint gaps `a` and `b`, the minimum over that subinterval is at least `(a + b − D) / 2`. Supporting planes for solids or bounding boxes for sheets can raise this bound. A small floating-point allowance is subtracted.
3. Bisect the pair and subinterval with the lowest bound. Stop when the bounds agree on nominal class and width is within `--tolerance-mm` (default 1), or at the numerical or query limit. `--budget` allows 0–4,096 additional pair probes per original interval, default 128. A retained improvement triggers one full evaluation at that time. Report at most one additional pose per original interval.
4. The smallest evaluated gap is an **upper bound on the minimum**. The reported time identifies that sample. There is no bound on timing error. Curves connect recorded samples and do not give exact times of contact, duration, forces or a physically constrained motion.

## Read the output

The JSON format is `splat-clearance/report-1`. Numerical distances use metres. The browser displays millimetres. `minimum.index` indexes the exported pose list including retained refinements. `source` distinguishes `input` and `refined`. For one pose there are no intervals.

* `overlap` means a margin below −10⁻⁸ m. `touch` covers ±10⁻⁸ m. Larger gaps are `near` up to `near_m` with a 10⁻¹⁰ m comparison allowance, and `clear` above it. A negative value is a local margin for the selected axis sphere. Its witness can lie inside the full capsule.
* `intervals.csv` brackets **the minimum** in each input interval. Its state is `separated`, `touch`, `overlap` or `unresolved`. Unresolved contact or overlap is shaded on the chart. `within_tolerance` is a separate check on numeric width. Read both. A confirmed overlap in one interval can coexist with uncertainty elsewhere.
* `assessment` uses the whole-motion bounds and can be `unresolved` even when the closest recorded pose is clear, for instance when the bounds straddle the near threshold. `minimum.uncertainty_range_m` expands the nominal interval by the supplied allowance on each end. This is a sensitivity range, with no probability attached. Check whether it crosses zero or the selected threshold.

The viewer and exports contain motion and scene data. Work locally, inspect every file before sharing, and avoid loading untrusted reports. These tests cover synthetic geometry. Registration accuracy, unobserved motion, soft tissue, contact forces, balance, and real-world safety require separate investigation.
