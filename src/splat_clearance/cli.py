"""Command-line workflow. All analysis and rendering run locally."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from . import __version__
from .coords import Registration
from .demo import write_studio
from .model import load_case
from .report import export
from .splats import SplatFile, fit_box


def _parser():
    parser = argparse.ArgumentParser(
        prog="splat-clearance", description="Inspect dynamic human clearance in a metric scene."
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(required=True, dest="command")
    demo = sub.add_parser("demo", help="Generate a walk, synthetic 3DGS PLY and report")
    demo.add_argument(
        "--opening", type=float, default=0.86, help="Aisle width in metres (0.5 to 2)"
    )
    demo.add_argument("--size", type=float, default=1.0, help="Body scale (0.92 to 1.12)")
    run = sub.add_parser("run", help="Evaluate a JSON case")
    run.add_argument("file", type=Path)
    for cmd in (run, demo):
        cmd.add_argument(
            "-o",
            "--out",
            type=Path,
            default=Path("clearance-demo" if cmd is demo else "clearance-report"),
            help="New output directory. Existing locations are never reused.",
        )
        cmd.add_argument(
            "--lang", choices=("en", "zh"), default="en", help="Initial report language"
        )
        cmd.add_argument("--tolerance-mm", type=float, default=1, help="Search tolerance in mm")
        cmd.add_argument(
            "--budget", type=int, default=128, help="Extra pair queries per input interval"
        )
        cmd.add_argument(
            "--splat-limit", type=int, default=20000, help="Maximum display splats (1 to 100000)"
        )
        cmd.add_argument("--data-only", action="store_true", help="Skip browser report and preview")
    fit = sub.add_parser(
        "fit-box", help="Draft a proxy from selected PLY centres for manual review"
    )
    fit.add_argument("file", type=Path)
    fit.add_argument("--scale-to-m", type=float, required=True)
    fit.add_argument(
        "--rotation", nargs=4, type=float, default=(1, 0, 0, 0), metavar=("W", "X", "Y", "Z")
    )
    fit.add_argument(
        "--translation", nargs=3, type=float, default=(0, 0, 0), metavar=("X", "Y", "Z")
    )
    fit.add_argument(
        "--roi",
        nargs=6,
        type=float,
        required=True,
        metavar=("X0", "Y0", "Z0", "X1", "Y1", "Z1"),
        help="World-space selection in metres",
    )
    fit.add_argument(
        "--box-rotation", nargs=4, type=float, default=(1, 0, 0, 0), metavar=("W", "X", "Y", "Z")
    )
    fit.add_argument("--min-alpha", type=float, default=0.5)
    fit.add_argument(
        "--trim", type=float, default=0.0, help="Fraction removed from each tail (0 to 0.25)"
    )
    return parser


def _run(args):
    if args.command == "fit-box":
        reg = Registration(args.scale_to_m, args.rotation, args.translation)
        obj, count = fit_box(
            SplatFile(args.file, reg),
            args.roi[:3],
            args.roi[3:],
            rotation=args.box_rotation,
            min_alpha=args.min_alpha,
            trim=args.trim,
        )
        print(
            f"Draft from {count} centres. Verify scale, coverage and dimensions before use.",
            file=sys.stderr,
        )
        print(json.dumps(obj, indent=2, allow_nan=False))
        return
    dest = args.out.absolute()
    if dest.exists() or dest.is_symlink():
        raise FileExistsError("Choose a new output directory")
    if not 1 <= args.splat_limit <= 100000:
        raise ValueError("splat-limit must be 1 to 100000")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".clearance-", dir=dest.parent) as temp:
        folder = Path(temp) / "result"
        folder.mkdir()
        demo = args.command == "demo"
        source = write_studio(folder, opening=args.opening, size=args.size) if demo else args.file
        case = load_case(source)
        report = export(
            case,
            folder,
            tolerance_m=args.tolerance_mm / 1000,
            budget=args.budget,
            lang=args.lang,
            splat_limit=args.splat_limit,
            data_only=args.data_only,
            demo=demo,
        )
        if dest.exists() or dest.is_symlink():
            raise FileExistsError("Output directory already exists")
        folder.rename(dest)
    for m in report["motions"]:
        low = m["minimum"]
        print(
            f"{m['id']}: {low['gap_m'] * 1000:.3f} mm at {low['time_s']:.6f} s "
            f"({low['part']} / {low['obstacle']}, path: {m['assessment']}). "
            f"Lower bound {low['lower_m'] * 1000:.3f} mm."
        )
        if m["unresolved_intervals"] or not low["within_tolerance"]:
            print(
                f"Review {m['id']}: {m['unresolved_intervals']} unresolved intervals, "
                f"minimum within tolerance: {low['within_tolerance']}.",
                file=sys.stderr,
            )
    print("Saved", args.out / ("report.json" if args.data_only else "index.html"))


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        _run(args)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        print(f"splat-clearance: {exc}", file=sys.stderr)
        return 2
    return 0
