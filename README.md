# Splat Clearance

[简体中文](README_zh.md) · [Input guide](docs/guide.md) · [How it works](docs/geometry.md) · [Reproduce the checks](docs/validation.md)

Find the smallest gap between a moving body and its surroundings in a calibrated 3D Gaussian splat scene, then replay the closest moment offline.

![Synthetic studio, left forearm passing 41.1 mm from the island at 1.600 seconds](docs/preview.png)

## Quick start

From the repository root, use Python 3.10 or newer in a fresh environment.

```sh
python -m pip install .
python -m splat_clearance demo
```

Open `clearance-demo/index.html` directly in a browser. Select **Edge** and **Minimum**, then switch between **Geometry** and **3DGS**. Drag to orbit, use the wheel to zoom and click the chart to inspect a pose. The report works offline and includes a Chinese interface. A simplified projection is available without WebGL 2.

Installation from source needs setuptools. The installed package uses only the Python standard library. The synthetic demo needs no scan, model download or GPU. Use `-o` with a **new** directory for each run.

## What changes when the path moves?

In this synthetic 860 mm aisle the same body follows three four-second walks. Each starts with 121 poses. The closest pair in all three is the left forearm and the island.

| Motion | Best measured gap | Time | Nominal result |
| --- | ---: | ---: | --- |
| Center | 99.0 mm | 1.433 s | Separated |
| Offset | 41.1 mm | 1.600 s | Within the example's 50 mm threshold |
| Edge | −29.9 mm | 1.767 s | Local overlap |

```sh
python -m splat_clearance demo --opening 0.96 --size 1.00 -o wider
python examples/compare_openings.py
python -m splat_clearance run examples/thin-wall.json -o crossing
```

The [thin wall](examples/thin-wall.json) is easy to miss. Both input poses have 250 mm of clearance. The search finds a −50 mm gap at 0.500 s. With `--budget 0` the bounds straddle contact and the interval is flagged for review.

## Use your own case

1. Register your PLY and optional triangular OBJ to a common right-handed, Y-up frame in metres. Check a known length and independent landmarks.
2. Supply measured solids or triangle surfaces. `fit-box` can draft one oriented box from an isolated region of splat centres. Verify the dimensions and coverage before using it.
3. Define capsule endpoints, radii and time-stamped joint positions. The [joint example](examples/joint_positions.py) accepts the first 22 ordered SMPL-family world-space joint positions. Model files and pose estimation stay outside the package.
4. Run `python -m splat_clearance run my-case.json -o inspection`. Keep reports with private geometry or motion local.

| File | What to inspect |
| --- | --- |
| `index.html` | 3D replay, gap plot, witnesses and downloadable results |
| `measurements.csv` | Nearest capsule per object at each input pose and retained search pose |
| `intervals.csv` | Lower and upper bounds, search effort and contact status between input poses |
| `report.json` | Measurement geometry, joints, signed margins, uncertainty and motion summaries |

## Interpreting a result

The PLY supplies visual context. Distances use explicit solids or two-sided triangle surfaces and capsule radii. A mesh does not classify its interior. Negative gaps describe local overlap. They cannot tell you how far to move the whole body. Search uses linear joint interpolation and can leave intervals unresolved.

The demo's 50 mm threshold and ±5 mm allowance are illustrative. These synthetic checks establish no real-scan accuracy, ergonomic standard or safety rating. See the [case format and limits](docs/guide.md) and [validation procedure](docs/validation.md).

## License

[Apache-2.0](LICENSE) covers this code, documentation and original synthetic example. Supply only inputs you have permission to use.
