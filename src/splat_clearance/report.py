"""Export portable numerical results and a self-contained offline viewer."""

from __future__ import annotations

import csv
import json
from importlib.resources import files
from pathlib import Path

from .analysis import analyze


def _encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def viewer_html(report, preview=None, *, lang="en", demo=False):
    if lang not in {"en", "zh"}:
        raise ValueError("lang must be en or zh")
    folder = files("splat_clearance.viewer")

    def text(name):
        return folder.joinpath(name).read_text(encoding="utf-8")

    data = _encode({"report": report, "splats": preview, "language": lang, "demo": demo})
    for char in "<>&\u2028\u2029":
        data = data.replace(char, f"\\u{ord(char):04x}")
    script = "\n".join(text(name) for name in ("scene.js", "app.js"))
    return (
        text("index.html")
        .replace("@@LANG@@", lang)
        .replace("@@STYLE@@", text("style.css"))
        .replace("@@SCRIPT@@", script)
        .replace("@@PAYLOAD@@", data)
    )


def write_csv(directory, report):
    with (directory / "measurements.csv").open("x", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            [
                "motion",
                "time_s",
                "source",
                "obstacle",
                "part",
                "gap_m",
                "state",
                "nearest_in_frame",
                "face",
            ]
            + [f"{point}_{k}_m" for point in ("axis", "body", "scene") for k in "xyz"]
            + [f"normal_{k}" for k in "xyz"]
        )
        for motion in report["motions"]:
            for frame in motion["frames"]:
                for i, item in enumerate(frame["by_object"]):
                    writer.writerow(
                        [
                            motion["id"],
                            frame["time_s"],
                            frame["source"],
                            item["obstacle"],
                            item["part"],
                            item["gap_m"],
                            item["state"],
                            int(i == frame["nearest"]),
                            item["face"],
                            *item["axis"],
                            *item["body"],
                            *item["scene"],
                            *item["normal"],
                        ]
                    )
    with (directory / "intervals.csv").open("x", encoding="utf8", newline="") as f:
        cols = ["start_s", "end_s", "lower_m", "upper_m", "state", "probes", "within_tolerance"]
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["motion", *cols])
        for motion in report["motions"]:
            for item in motion["intervals"]:
                writer.writerow([motion["id"], *(item[k] for k in cols)])


def export(
    case,
    directory,
    *,
    tolerance_m=0.001,
    budget=128,
    lang="en",
    splat_limit=20000,
    data_only=False,
    demo=False,
):
    """Write new files. The CLI additionally stages output in a fresh directory."""
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError("The output directory must exist")
    targets = ["report.json", "measurements.csv", "intervals.csv"]
    if not data_only:
        targets.append("index.html")
    if any((directory / name).exists() for name in targets):
        raise FileExistsError("Output files already exist")
    report = analyze(case, tolerance_m=tolerance_m, budget=budget)
    html = None
    if not data_only:
        preview = case.splats.preview(splat_limit) if case.splats is not None else None
        html = viewer_html(report, preview, lang=lang, demo=demo)
    with (directory / "report.json").open("x", encoding="utf8", newline="\n") as f:
        f.write(_encode(report) + "\n")
    write_csv(directory, report)
    if html is not None:
        with (directory / "index.html").open("x", encoding="utf8", newline="\n") as f:
            f.write(html)
    return report
