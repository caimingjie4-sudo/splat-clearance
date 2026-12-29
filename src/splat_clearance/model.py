"""Strict case reader. Coordinates and all distances in a case are in metres."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

from .coords import IDENTITY, Registration, Vec, basis, fields, number, quaternion, vec
from .geometry import Box, Mesh
from .splats import SplatFile

FORMAT = "splat-clearance/1"
_ID = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}")
DEFAULT_COLOR = "#99ada6"


def identifier(x):
    if not isinstance(x, str) or not _ID.fullmatch(x):
        raise ValueError(
            "An ID must start with a letter and use 1-64 ASCII letters, digits, _ or -"
        )
    return x


def _array(x, name, maximum):
    if not isinstance(x, (list, tuple)) or not 1 <= len(x) <= maximum:
        raise ValueError(f"{name} needs 1 to {maximum} entries")
    return x


def _unique(rows, name):
    if len({r.id for r in rows}) != len(rows):
        raise ValueError(f"Duplicate {name} id")
    return tuple(rows)


def _local(root, filename, suffix):
    if (
        not isinstance(filename, str)
        or not filename.lower().endswith(suffix)
        or ":" in filename
        or "\\" in filename
        or PureWindowsPath(filename).drive
        or any(x in {"", ".", ".."} for x in filename.split("/"))
    ):
        raise ValueError(f"Use a local relative {suffix} path without traversal")
    file = (root / filename).resolve()
    if not file.is_relative_to(root) or not file.is_file():
        raise ValueError(f"Missing or non-local {suffix} file")
    return file


def _obj(path, registration):
    """Read triangulated geometry, ignoring all texture and material references."""
    points, faces = [], []
    with path.open(encoding="utf-8-sig") as fh:
        for n, line in enumerate(fh, 1):
            if len(line) > 65536:
                raise ValueError("Oversized OBJ line")
            tokens = line.partition("#")[0].split()
            if not tokens or tokens[0] in {"o", "g", "s", "vn", "vt", "mtllib", "usemtl"}:
                continue
            if tokens[0] == "v" and len(tokens) == 4:
                points.append(registration.point([float(x) for x in tokens[1:]]))
            elif tokens[0] == "f" and len(tokens) == 4:
                face = []
                for token in tokens[1:]:
                    k = int(token.split("/")[0])
                    if not k or not -len(points) <= k <= len(points):
                        raise ValueError(f"Bad OBJ face index on line {n}")
                    face.append(k - 1 if k > 0 else len(points) + k)
                faces.append(tuple(face))
            else:
                raise ValueError(f"Expected triangulated OBJ with xyz vertices on line {n}")
            if max(len(points), len(faces)) > 1_000_000:
                raise ValueError("Simplify measurement mesh below one million faces and vertices")
    return Mesh(points, faces)


@dataclass(frozen=True)
class Obstacle:
    id: str
    shape: Box | Mesh
    color: str


@dataclass(frozen=True)
class Part:
    id: str
    a: str
    b: str
    radius: float


@dataclass(frozen=True)
class Frame:
    time: float
    joints: dict[str, Vec]


@dataclass(frozen=True)
class Motion:
    id: str
    frames: tuple[Frame, ...]


@dataclass(frozen=True)
class Case:
    title: str
    scene: tuple[Obstacle, ...]
    body: tuple[Part, ...]
    motions: tuple[Motion, ...]
    near_m: float
    uncertainty_m: float
    splats: SplatFile | None


def _obstacle(obj, directory):
    if not isinstance(obj, dict):
        raise ValueError("Expected obstacle object")
    color = obj.get("color", DEFAULT_COLOR)
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", color):
        raise ValueError("Expected an #rrggbb color")
    name = identifier(obj.get("id"))
    kind = obj.get("type")
    if kind == "box":
        fields(obj, "id type center size", "rotation color", where=name)
        c = vec(obj["center"], "center")
        dimensions = vec(obj["size"], "full box size", low=1e-6)
        axes = basis(quaternion(obj.get("rotation", IDENTITY)))
        shape = Box(c, tuple(v / 2 for v in dimensions), axes)
    elif kind == "mesh":
        fields(obj, "id type vertices faces", "color", where=name)
        pts = [vec(v, "vertex") for v in _array(obj["vertices"], "vertices", 1_000_000)]
        tris = _array(obj["faces"], "faces", 1_000_000)
        if any(
            not isinstance(f, (tuple, list))
            or len(f) != 3
            or any(type(i) is not int or not 0 <= i < len(pts) for i in f)
            for f in tris
        ):
            raise ValueError("Each face needs three zero-based integer vertex indices")
        shape = Mesh(pts, tris)
    elif kind == "obj":
        fields(obj, "id type file registration", "color", where=name)
        shape = _obj(
            _local(directory, obj["file"], ".obj"), Registration.parse(obj["registration"])
        )
    else:
        raise ValueError("Expected box, mesh or obj")
    return Obstacle(name, shape, color)


def _part(p):
    fields(p, "id a b radius", where="capsule")
    return Part(
        identifier(p["id"]),
        identifier(p["a"]),
        identifier(p["b"]),
        number(p["radius"], "radius", low=1e-6, high=100),
    )


def _motion(row, used):
    fields(row, "id frames", where="motion")
    frames = []
    for frame in _array(row["frames"], "frames", 100000):
        fields(frame, "time joints", where="frame")
        t = number(frame["time"], "time", low=0, high=1e7)
        if frames and t - frames[-1].time < 1e-8:
            raise ValueError("Frame times must increase by at least 1e-8 seconds")
        joints = frame["joints"]
        if not isinstance(joints, dict) or len(joints) > 1024:
            raise ValueError("Expected a dictionary of at most 1024 joint positions")
        if used - joints.keys():
            raise ValueError(f"Missing joints {sorted(used - joints.keys())} at {t} s")
        points = {identifier(k): vec(v, "joint") for k, v in joints.items() if k in used}
        frames.append(Frame(t, points))
    return Motion(identifier(row["id"]), tuple(frames))


def parse_case(obj, directory=".") -> Case:
    """Validate a JSON-compatible mapping. Resolve file references below directory."""
    fields(obj, "format scene body motions", "title splats near_m uncertainty_m", where="case")
    if obj["format"] != FORMAT:
        raise ValueError(f"Expected case format {FORMAT}")
    directory = Path(directory).resolve()
    title = obj.get("title", "Clearance study")
    if (
        not isinstance(title, str)
        or not title.strip()
        or len(title) > 92
        or any(not c.isprintable() for c in title)
    ):
        raise ValueError("Case title must be 1 to 92 printable characters")
    scene = _unique([_obstacle(x, directory) for x in _array(obj["scene"], "scene", 2048)], "scene")
    body = _unique([_part(x) for x in _array(obj["body"], "body", 256)], "part")
    used = {v for p in body for v in (p.a, p.b)}
    motions = _unique([_motion(x, used) for x in _array(obj["motions"], "motions", 32)], "motion")
    splats = None
    if "splats" in obj:
        spec = obj["splats"]
        fields(spec, "file registration", where="splats")
        splats = SplatFile(
            _local(directory, spec["file"], ".ply"), Registration.parse(spec["registration"])
        )
    return Case(
        title.strip(),
        scene,
        body,
        motions,
        number(obj.get("near_m", 0.05), "near_m", low=0, high=100),
        number(obj.get("uncertainty_m", 0.0), "uncertainty_m", low=0, high=100),
        splats,
    )


def _object(pairs):
    obj = {}
    for k, v in pairs:
        if k in obj:
            raise ValueError(f"Duplicate JSON key {k!r}")
        obj[k] = v
    return obj


def _invalid(token):
    raise ValueError(f"Non-finite JSON token {token}")


def load_case(path) -> Case:
    path = Path(path).resolve()
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("Case exceeds 64 MiB. Split the motion or move geometry to OBJ.")
    data = json.loads(
        path.read_text(encoding="utf-8-sig"), object_pairs_hook=_object, parse_constant=_invalid
    )
    return parse_case(data, path.parent)
