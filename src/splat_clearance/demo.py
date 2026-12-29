"""Generate an original articulated walk and a small analytic 3DGS scene."""

from __future__ import annotations

import json
import math
import random
import struct
from pathlib import Path

from .coords import IDENTITY, basis, number, transform
from .joints import body_template
from .model import FORMAT


def _knee(hip, ankle, size):
    # Intersect two equal leg-length spheres in the plane of forward travel.
    delta = tuple(a - h for h, a in zip(hip, ankle, strict=True))
    length = math.hypot(*delta)
    axis = tuple(d / length for d in delta)
    forward = (-axis[0] * axis[2], -axis[1] * axis[2], 1 - axis[2] * axis[2])
    bend = math.sqrt((0.455 * size) ** 2 - (length / 2) ** 2) / math.hypot(*forward)
    return tuple((h + a) * 0.5 + d * bend for h, a, d in zip(hip, ankle, forward, strict=True))


def _pose(t, shift, size):
    # Walking along +Z. A shoe is fixed on the floor during its stance phase.
    z = -2.1 + t * 1.05
    phase = (z + 2.1) / 1.2
    swing = math.sin(math.tau * phase)
    lift = math.cos(2 * math.tau * phase)

    def drift(depth):
        return shift * math.exp(-(((depth + 0.04) / 0.87) ** 2))

    root = drift(z) + 0.016 * swing
    height = 0.937 - 0.016 * lift
    points = {}

    def at(x, y, dz=0.0):
        return (root + x * size, size * (height + y), z + dz * size)

    points.update(
        pelvis=at(0, 0),
        spine2=at(0, 0.268, 0.013),
        spine3=at(0, 0.418, 0.022),
        neck=at(0, 0.563, 0.028),
        head=at(0, 0.697, 0.05),
    )
    for side, sign in (("left_", 1), ("right_", -1)):
        p = (phase + (0.5 if sign == -1 else 0.0)) % 1
        stride = math.cos(math.tau * p)
        hip = at(sign * 0.084, 0, 0.022 * stride)
        u = min(1.0, max(0.0, (p - 0.54) / 0.46))
        foot_z = z + 1.2 * (0.27 - p + u * u * (3 - 2 * u))
        foot_y = size * (0.092 + 0.123 * math.sin(math.pi * u) ** 2)
        foot_x = drift(foot_z) + sign * 0.104 * size
        ankle = (foot_x, foot_y, foot_z)
        for key, value in [
            ("hip", hip),
            ("knee", _knee(hip, ankle, size)),
            ("ankle", ankle),
            ("foot", (foot_x + 0.014 * sign * size, foot_y - 0.035 * size, foot_z + 0.17 * size)),
        ]:
            points[side + key] = value
        shoulder = at(sign * 0.192, 0.456, 0.018 - 0.034 * stride)
        angle = -0.33 * stride - 0.09
        arm = (sign * 0.054, -0.293 * math.cos(angle), 0.293 * math.sin(angle))
        elbow = tuple(v + size * d for v, d in zip(shoulder, arm, strict=True))
        angle += 0.29 - 0.09 * stride
        lower = (sign * 0.023, -0.249 * math.cos(angle), 0.249 * math.sin(angle))
        wrist = tuple(v + size * d for v, d in zip(elbow, lower, strict=True))
        hand = (
            wrist[0],
            wrist[1] - 0.121 * size * math.cos(angle),
            wrist[2] + 0.121 * size * math.sin(angle),
        )
        for key, value in [
            ("shoulder", shoulder),
            ("elbow", elbow),
            ("wrist", wrist),
            ("hand", hand),
        ]:
            points[side + key] = value
    return {name: [round(x, 7) for x in xyz] for name, xyz in points.items()}


def studio(*, opening=0.86, size=1.0):
    """Return the exact proxy volumes and three comparable four-second walks."""
    opening = number(opening, "opening", low=0.5, high=2.0)
    size = number(size, "body scale", low=0.92, high=1.12)
    w = opening / 2
    scene = [
        {
            "id": "island",
            "type": "box",
            "center": [w + 0.38, 0.46, 0],
            "size": [0.76, 0.92, 1.52],
            "color": "#ddae78",
        },
        {
            "id": "bench",
            "type": "box",
            "center": [-w - 0.39, 0.385, -0.12],
            "size": [0.78, 0.77, 2.0],
            "color": "#789b93",
        },
        {
            "id": "screen",
            "type": "box",
            "center": [-w - 0.835, 0.795, -0.12],
            "size": [0.11, 1.59, 2.0],
            "color": "#b4c8bc",
        },
        {
            "id": "cabinet",
            "type": "box",
            "center": [w + 0.58, 0.70, -1.37],
            "size": [0.79, 1.4, 0.51],
            "rotation": [math.cos(0.11), 0, -math.sin(0.11), 0],
            "color": "#a3b2b6",
        },
    ]
    body = body_template()
    for side in ("left_", "right_"):
        body.append({"id": side + "hand", "a": side + "wrist", "b": side + "hand", "radius": 0.044})
    for part in body:
        part["radius"] = round(part["radius"] * size, 7)
    motions = []
    for key, offset in (("center", 0), ("offset", 0.078), ("edge", 0.158)):
        frames = [
            {"time": round(i / 30, 9), "joints": _pose(i / 30, offset, size)} for i in range(121)
        ]
        motions.append({"id": key, "frames": frames})
    return {
        "format": FORMAT,
        "title": "Studio aisle",
        "near_m": 0.05,
        "uncertainty_m": 0.005,
        "scene": scene,
        "body": body,
        "motions": motions,
        "splats": {"file": "studio.ply", "registration": {"scale_to_m": 1.0}},
    }


def _paint(name, rgb, axis, sign, p, size, noise):
    """Surface colour only. Edges, pulls and wood grain do not change geometry."""
    x, y, z = (q + d / 2 for q, d in zip(p, size, strict=True))
    h = size[1]
    if axis == 1 and sign > 0:
        noise += 10 + 3 * math.sin(x * 120 + math.sin(z * 8))
        if name in ("island", "bench"):
            rgb = (223, 192, 151) if name == "island" else (179, 202, 188)
    elif axis != 1:
        across = z if axis == 0 else x
        if y < 0.07:
            rgb = (71, 83, 78)
        elif h - y < 0.045:
            noise += 24
        elif h - y < 0.065:
            noise -= 52
        elif name == "screen":
            noise += math.sin(across * 58) * 12
        elif name == "island":
            noise += math.sin(across * 88) * 9 + 3 * math.sin(across * 15 + y * 3)
            if abs(across - 0.38) < 0.011 or abs(across - 1.14) < 0.011:
                noise -= 18
        elif name in ("bench", "cabinet"):
            if abs((across + 0.012) % 0.39 - 0.012) < 0.012 or abs(y - h * 0.62) < 0.012:
                noise -= 38
            if abs(across % 0.39 - 0.2) < 0.075 and abs(h - y - 0.127) < 0.012:
                rgb = (64, 79, 73)
    return [max(20, min(245, c + noise)) for c in rgb]


def write_ply(path: Path, scene):
    """Bake procedural anisotropic Gaussians over six faces of each known solid."""
    rng = random.Random(137)
    rows = bytearray()
    step = 0.041
    record = struct.Struct("<14f")
    for box in scene:
        dims, center = box["size"], box["center"]
        q = box.get("rotation", IDENTITY)
        axes = basis(q)
        rgb = bytes.fromhex(box["color"][1:])
        for axis in range(3):
            u, v = (axis + 1) % 3, (axis + 2) % 3
            nx, ny = math.ceil(dims[u] / step), math.ceil(dims[v] / step)
            scales = [math.log(0.002)] * 3
            scales[u], scales[v] = math.log(0.7 * dims[u] / nx), math.log(0.69 * dims[v] / ny)
            for side in (-1, 1):
                for i in range(nx):
                    for j in range(ny):
                        p = [0.0, 0.0, 0.0]
                        p[axis] = side * dims[axis] / 2
                        p[u] = dims[u] * ((i + 0.5 + rng.uniform(-0.07, 0.07)) / nx - 0.5)
                        p[v] = dims[v] * ((j + 0.5 + rng.uniform(-0.07, 0.07)) / ny - 0.5)
                        col = _paint(box["id"], rgb, axis, side, p, dims, rng.uniform(-4, 4))
                        dc = [(c / 255 - 0.5) * math.sqrt(4 * math.pi) for c in col]
                        rows.extend(record.pack(*transform(axes, p, center), *dc, 3.8, *scales, *q))
    fields = "x y z f_dc_0 f_dc_1 f_dc_2 opacity scale_0 scale_1 scale_2 rot_0 rot_1 rot_2 rot_3"
    header = f"ply\nformat binary_little_endian 1.0\nelement vertex {len(rows) // record.size}\n"
    header += "".join(f"property float {key}\n" for key in fields.split()) + "end_header\n"
    with path.open("xb") as f:
        f.write(header.encode("ascii"))
        f.write(rows)


def write_studio(directory, *, opening=0.86, size=1.0):
    directory = Path(directory)
    obj = studio(opening=opening, size=size)
    file = directory / "case.json"
    if file.exists() or (directory / "studio.ply").exists():
        raise FileExistsError("Choose an empty location for the example")
    write_ply(directory / "studio.ply", obj["scene"])
    with file.open("x", encoding="utf8", newline="\n") as f:
        json.dump(obj, f, separators=(",", ":"), allow_nan=False)
        f.write("\n")
    return file
