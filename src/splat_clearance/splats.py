"""Streaming import of uncompressed 3DGS PLY vertices. No renderer is required."""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from pathlib import Path

from .coords import (
    IDENTITY,
    Quat,
    Registration,
    Vec,
    basis,
    compose,
    integer,
    number,
    quaternion,
    transform,
    vec,
)

_C0 = 1.0 / math.sqrt(4.0 * math.pi)
_FIELDS = (
    "x",
    "y",
    "z",
    "f_dc_0",
    "f_dc_1",
    "f_dc_2",
    "opacity",
    "scale_0",
    "scale_1",
    "scale_2",
    "rot_0",
    "rot_1",
    "rot_2",
    "rot_3",
)
_TYPES = {
    "char": "b",
    "int8": "b",
    "uchar": "B",
    "uint8": "B",
    "short": "h",
    "int16": "h",
    "ushort": "H",
    "uint16": "H",
    "int": "i",
    "int32": "i",
    "uint": "I",
    "uint32": "I",
    "float": "f",
    "float32": "f",
    "double": "d",
    "float64": "d",
}


@dataclass(frozen=True)
class Gaussian:
    position: Vec
    rgb: tuple[int, int, int]
    alpha: float
    sigmas: Vec
    rotation: Quat


def _header(stream):
    if stream.readline(16).strip() != b"ply":
        raise ValueError("Expected a PLY file")
    fmt, count, vertex = None, None, False
    props = {}
    while stream.tell() < 131072:
        raw = stream.readline(4097)
        if not raw or len(raw) > 4096:
            raise ValueError("Missing or oversized PLY header line")
        line = raw.decode("ascii").split()
        if not line or line[0] in {"comment", "obj_info"}:
            continue
        if line == ["end_header"]:
            break
        if line[0] == "format" and len(line) == 3 and line[2] == "1.0" and not fmt:
            fmt = line[1]
        elif line[0] == "element" and len(line) == 3:
            vertex = line[1] == "vertex"
            n = int(line[2])
            if vertex and count is None:
                count = integer(n, "PLY vertex count", 1, 50_000_000)
            elif vertex or n != 0:
                raise ValueError("Expected a single non-empty vertex element in 3DGS PLY")
        elif line[0] == "property" and not vertex:
            if count is None:
                raise ValueError("Invalid PLY element order")
        elif line[0] == "property" and len(line) == 3 and line[1] in _TYPES:
            if line[2] in props or len(props) >= 512:
                raise ValueError("Duplicate or excessive PLY properties")
            props[line[2]] = _TYPES[line[1]]
        else:
            raise ValueError("Unsupported PLY header, expected scalar 3DGS vertex properties")
    else:
        raise ValueError("Oversized PLY header")
    if not count or fmt not in {"ascii", "binary_little_endian", "binary_big_endian"}:
        raise ValueError("Expected ASCII or binary PLY 1.0 with vertices")
    if not set(_FIELDS) <= props.keys():
        raise ValueError(f"Missing 3DGS PLY fields {sorted(set(_FIELDS) - props.keys())}")
    if any(props[k] not in "fd" for k in _FIELDS):
        raise ValueError("Expected floating-point coordinates and 3DGS coefficients")
    return fmt, count, props


def _decode(row, reg):
    x, y, z, red, green, blue, logit, sx, sy, sz, w, i, j, k = row
    if not all(map(math.isfinite, row)):
        raise ValueError("Non-finite splat")
    if min(sx, sy, sz) < -100 or max(sx, sy, sz) > 60:
        raise ValueError("Out-of-range log scale")
    pos = reg.point((x, y, z))
    rgb = tuple(round(255 * max(0, min(1, 0.5 + _C0 * dc))) for dc in (red, green, blue))
    alpha = 1.0 / (1.0 + math.exp(max(-100.0, -logit)))
    sizes = tuple(math.exp(v) * reg.scale_to_m for v in (sx, sy, sz))
    if max(sizes) > 1e6:
        raise ValueError("Unreasonable Gaussian extent in metres")
    q = compose(reg.rotation, quaternion((w, i, j, k), "splat rotation"))
    return Gaussian(pos, rgb, alpha, sizes, q)


class SplatFile:
    """PLY source, sampled for display or streamed in full for an explicit fit."""

    def __init__(self, path, registration: Registration):
        self.path = Path(path)
        self.registration = registration
        with self.path.open("rb") as f:
            self.format, self.count, self._props = _header(f)
            self._offset = f.tell()
        names = tuple(self._props)
        self._indices = tuple(names.index(key) for key in _FIELDS)
        order = ">" if self.format == "binary_big_endian" else "<"
        self._row = struct.Struct(order + "".join(self._props.values()))
        if self.format != "ascii":
            size = self._offset + self.count * self._row.size
            if size != self.path.stat().st_size:
                raise ValueError("Binary PLY length does not match the vertex count")

    def gaussians(self, limit=None):
        """Read a systematic sample. A full pass is requested by omitting limit."""
        size = (
            self.count
            if limit is None
            else min(self.count, integer(limit, "splat limit", 1, 50_000_000))
        )
        with self.path.open("rb") as stream:
            stream.seek(self._offset)
            cursor = 0
            for i in range(size):
                idx = ((2 * i + 1) * self.count) // (2 * size)
                if self.format == "ascii":
                    for _ in range(cursor, idx + 1):
                        raw = stream.readline(65537)
                        if not raw or len(raw) > 65536:
                            raise ValueError("Missing or oversized ASCII PLY record")
                    cursor = idx + 1
                    values = raw.split()
                    if len(values) != len(self._props):
                        raise ValueError("Incorrect ASCII PLY column count")
                    row = tuple(float(values[j]) for j in self._indices)
                else:
                    if idx != cursor:
                        stream.seek(self._offset + idx * self._row.size)
                    data = stream.read(self._row.size)
                    if len(data) != self._row.size:
                        raise ValueError("Truncated binary PLY")
                    raw_row = self._row.unpack(data)
                    row = tuple(raw_row[j] for j in self._indices)
                    cursor = idx + 1
                try:
                    yield _decode(row, self.registration)
                except ValueError as exc:
                    raise ValueError(f"PLY vertex {idx}: {exc}") from exc
            if self.format == "ascii":
                for _ in range(cursor, self.count):
                    raw = stream.readline(65537)
                    if not raw or len(raw) > 65536:
                        raise ValueError("Missing or oversized ASCII PLY record")
                if stream.read(65537).strip() or stream.read(1):
                    raise ValueError("Unexpected data after ASCII PLY vertices")

    def preview(self, limit=20000):
        """Compact world-space DC representation for an offline browser."""
        items = []
        for g in self.gaussians(limit):
            items.append(
                [
                    *(round(v, 6) for v in g.position),
                    *g.rgb,
                    round(g.alpha, 5),
                    *(float(f"{s:.6g}") for s in g.sigmas),
                    *(round(v, 7) for v in g.rotation),
                ]
            )
        return {"count": self.count, "items": items}


def fit_box(splats: SplatFile, lower, upper, *, rotation=IDENTITY, min_alpha=0.5, trim=0.0):
    """Draft a reviewable OBB from centres in a user-selected world ROI.

    The caller must isolate one object, observe its extrema and verify dimensions.
    Only an explicitly accepted box should enter the measurement scene.
    """
    lower = vec(lower, "ROI minimum")
    upper = vec(upper, "ROI maximum")
    if any(a >= b for a, b in zip(lower, upper, strict=True)):
        raise ValueError("ROI must have positive extents")
    q = quaternion(rotation)
    axes = basis(q)
    alpha = number(min_alpha, "min_alpha", low=0, high=1)
    trim = number(trim, "trim", low=0, high=0.25)
    columns = ([], [], [])
    for g in splats.gaussians():
        if g.alpha < alpha or not all(
            lo <= p <= hi for lo, p, hi in zip(lower, g.position, upper, strict=True)
        ):
            continue
        if len(columns[0]) >= 1_000_000:
            raise ValueError("Select a smaller ROI with at most one million centres")
        for column, axis in zip(columns, axes, strict=True):
            column.append(sum(a * v for a, v in zip(axis, g.position, strict=True)))
    n = len(columns[0])
    if n < 8:
        raise ValueError("Fewer than eight eligible centres in the ROI")
    cut = int(trim * n)
    mid, dimensions = [], []
    for column in columns:
        column.sort()
        lo, hi = column[cut], column[-cut - 1]
        if hi - lo < 1e-6:
            raise ValueError("Degenerate fit. Supply measured dimensions for missing surfaces.")
        mid.append((lo + hi) / 2)
        dimensions.append(hi - lo)
    return {
        "id": "draft-box",
        "type": "box",
        "center": transform(axes, mid),
        "size": dimensions,
        "rotation": q,
    }, n
