"""Input validation and the common right-handed, Y-up registration transform."""

from __future__ import annotations

import math
from dataclasses import dataclass
from numbers import Real

Vec = tuple[float, float, float]
Quat = tuple[float, float, float, float]
IDENTITY = (1.0, 0.0, 0.0, 0.0)
ZERO = (0.0, 0.0, 0.0)


def number(value, field: str, *, low=-1e9, high=1e9) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{field} must be a number")
    if not low <= value <= high or not math.isfinite(value):
        raise ValueError(f"{field} must be finite and in [{low}, {high}]")
    return float(value)


def integer(value, field: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{field} must be an integer in [{low}, {high}]")
    return value


def vec(values, field: str, *, low=-1e5, high=1e5) -> Vec:
    if not isinstance(values, (tuple, list)) or len(values) != 3:
        raise ValueError(f"{field} needs three coordinates")
    return tuple(number(x, field, low=low, high=high) for x in values)


def quaternion(values, field="rotation") -> Quat:
    if not isinstance(values, (tuple, list)) or len(values) != 4:
        raise ValueError(f"{field} needs a w,x,y,z quaternion")
    q = tuple(number(v, field) for v in values)
    norm = math.hypot(*q)
    if norm < 1e-12:
        raise ValueError(f"{field} cannot be a zero quaternion")
    return tuple(v / norm for v in q)


def compose(first: Quat, second: Quat) -> Quat:
    """Quaternion product. Apply second first to a column vector."""
    a, b, c, d = first
    e, f, g, h = second
    return (
        a * e - b * f - c * g - d * h,
        a * f + b * e + c * h - d * g,
        a * g - b * h + c * e + d * f,
        a * h + b * g - c * f + d * e,
    )


def basis(q: Quat) -> tuple[Vec, Vec, Vec]:
    """Return local X,Y,Z unit axes expressed in world coordinates."""
    w, x, y, z = q
    return (
        (1 - 2 * (y * y + z * z), 2 * (x * y + w * z), 2 * (x * z - w * y)),
        (2 * (x * y - w * z), 1 - 2 * (x * x + z * z), 2 * (y * z + w * x)),
        (2 * (x * z + w * y), 2 * (y * z - w * x), 1 - 2 * (x * x + y * y)),
    )


def transform(axes, position, offset=ZERO):
    a, b, c = position
    x, y, z = axes
    return tuple(a * x[i] + b * y[i] + c * z[i] + offset[i] for i in range(3))


def fields(obj, required: str, optional="", *, where="input"):
    if not isinstance(obj, dict) or not all(isinstance(k, str) for k in obj):
        raise ValueError(f"{where} must be a JSON object")
    missing = set(required.split()) - obj.keys()
    unknown = obj.keys() - set(required.split()) - set(optional.split())
    if missing:
        raise ValueError(f"{where} missing {sorted(missing)}")
    if unknown:
        raise ValueError(f"{where} has unknown fields {sorted(unknown)}")


@dataclass(frozen=True)
class Registration:
    """World position = translation (m) + rotation * (scale_to_m * source position)."""

    scale_to_m: float
    rotation: Quat = IDENTITY
    translation: Vec = ZERO

    def __post_init__(self):
        scale = number(self.scale_to_m, "scale_to_m", low=1e-12, high=1e9)
        q = quaternion(self.rotation)
        object.__setattr__(self, "rotation", q)
        object.__setattr__(self, "translation", vec(self.translation, "translation"))
        object.__setattr__(self, "scale_to_m", scale)
        object.__setattr__(
            self, "_matrix", tuple(tuple(x * scale for x in axis) for axis in basis(q))
        )

    def point(self, position) -> Vec:
        raw = vec(position, "source position", low=-1e12, high=1e12)
        return vec(transform(self._matrix, raw, self.translation), "world position")

    @classmethod
    def parse(cls, obj):
        fields(obj, "scale_to_m", "rotation translation", where="registration")
        return cls(**obj)
