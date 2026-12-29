# Reproducing the synthetic checks

[English overview](../README.md) · [中文首页](../README_zh.md) · [Measurement contract](guide.md)

## Run from an installed checkout

Use Python 3.10 or newer in a fresh virtual environment. From the repository root run

```sh
python -m pip install .
python -m unittest discover -s tests -v
python examples/joint_positions.py
python examples/compare_openings.py
python -m splat_clearance demo -o studio-a
python -m splat_clearance run examples/thin-wall.json -o wall-a
python -m splat_clearance run examples/thin-wall.json --budget 0 -o wall-b
```

If a system disallows symbolic links the corresponding local-file boundary test is skipped. No external body model or scan is needed. To test source directly on POSIX without installing it use `PYTHONPATH=src python -m unittest discover -s tests`. In PowerShell set `$env:PYTHONPATH = 'src'` before that test command.

| Check | Expected observation |
| --- | --- |
| Ordered joints in millimetres | Left forearm, −6.0 mm at 0.4 s |
| 760 / 860 / 960 mm openings | Offset path best measured margins −8.8572 / 41.1428 / 91.1428 mm |
| Studio with default options | 15,828 procedural splats, 4 obstacles, 18 capsules, 3 motions, 360 original intervals |
| Crossing, default search | Endpoints +250 mm, retained midpoint −50 mm |
| Crossing, zero budget | Measured minimum +250 mm, lower bound about −50 mm, unresolved |

## Verify a result by hand

At 1.6 seconds the offset walk's left wrist has X coordinate 0.3428572 m. Its Y and Z project inside the island's left face. That face lies at `0.81 − 0.76 / 2 = 0.43` m. The forearm has radius 0.046 m. Subtracting gives `0.43 − 0.3428572 − 0.046 = 0.0411428` m. Compare the exported witness pair with the chart and the row marked `nearest_in_frame=1`. Widening the aisle by 100 mm moves each side by 50 mm in this construction.

In the crossing example a radius-40 mm vertical capsule travels from −300 to +300 mm along X. The solid wall covers X from −10 to +10 mm. At each endpoint the gap is `300 − 10 − 40 = 250` mm. At time 0.5 s, the axis is at the middle of the wall, giving `−10 − 40 = −50` mm. Numerical results describe the input shapes under linear joint interpolation.

## Additional checks

* The geometry suite compares closest pairs with analytic fixtures, a convex-hull distance reference, a scalar convex minimization and full triangle traversal. See [geometry.md](geometry.md).
* The motion suite includes off-centre thin-wall crossings, tangency, changing nearest pairs, rotation, irregular times, budgets and model allowances.
* The workflow suite checks binary and ASCII files, sample limits, registration, planted feet, joint order, escaping, CSV witnesses and report consistency.
* In a browser open `studio-a/index.html` offline. Switch language, motion and rendering modes. Zoom the plot, drag the scene, seek across the chart, inspect closest points and export each file. Compare the CSV values with JSON as numbers. Repeat with WebGL disabled. In `wall-b` inspect the marked interval. The chart cannot certify a contact time.

## Reference package build

Use a clean checkout and a fresh Linux CPython 3.12 environment. The pinned tools are needed only for this reference build.

```sh
python -m pip install --require-hashes -r requirements/build-py312.txt
python scripts/build_dist.py --out dist
python -m pip install --no-index --no-deps dist/splat_clearance-0.1.0-py3-none-any.whl
python -m unittest discover -s tests
```

The script normalizes tar entries, builds the wheel from those contents and defaults to a fixed archive timestamp. For a repeat build, use a separate clean checkout, the same Python and pinned tools and an empty output directory. A local wheel can be installed offline without a build backend. Building from source requires setuptools.

## 复核要点

在新环境按上方命令安装并运行测试。默认示例的偏移路线中，1.6 秒时左手腕的 X 坐标为 0.3428572 米，柜面位于 0.43 米，前臂半径为 0.046 米，相减得到 41.1428 毫米。薄墙反例两端都是 250 毫米，正中间为 −50 毫米。关闭补查时应显示待复核。部分 Windows 环境会跳过需要符号链接权限的一项测试。以上检查使用程序生成的输入，不提供真实扫描或人体拟合的误差估计。
