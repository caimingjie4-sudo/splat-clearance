"""Helpers for user-owned world-space joint trajectories. No model files needed."""

from .coords import Registration, number
from .model import identifier

JOINTS = (
    "pelvis",
    "left_hip",
    "right_hip",
    "spine1",
    "left_knee",
    "right_knee",
    "spine2",
    "left_ankle",
    "right_ankle",
    "spine3",
    "left_foot",
    "right_foot",
    "neck",
    "left_collar",
    "right_collar",
    "head",
    "left_shoulder",
    "right_shoulder",
    "left_elbow",
    "right_elbow",
    "left_wrist",
    "right_wrist",
)


def body_template():
    """Illustrative metre radii. Inspect joint centres and fit your own template."""

    def part(key, a, b, radius):
        return {"id": key, "a": a, "b": b, "radius": radius}

    body = [
        part("head", "head", "head", 0.108),
        part("neck", "neck", "head", 0.065),
        part("chest", "spine2", "spine3", 0.149),
        part("shoulders", "left_shoulder", "right_shoulder", 0.069),
        part("torso", "pelvis", "spine2", 0.129),
        part("hips", "left_hip", "right_hip", 0.095),
    ]
    for side in ("left_", "right_"):
        for name, a, b, r in [
            ("arm", "shoulder", "elbow", 0.055),
            ("forearm", "elbow", "wrist", 0.046),
            ("thigh", "hip", "knee", 0.087),
            ("shin", "knee", "ankle", 0.061),
            ("foot", "ankle", "foot", 0.056),
        ]:
            body.append(part(side + name, side + a, side + b, r))
    return body


def smpl_motion(poses, *, fps, registration: Registration, name="walk"):
    """Convert ordered SMPL-family xyz joint positions (first 22), not pose parameters."""
    fps = number(fps, "fps", low=1e-6, high=100000)
    if not isinstance(registration, Registration):
        raise ValueError("Supply a Registration with an explicit scale_to_m")
    frames = []
    try:
        for i, pose in enumerate(poses):
            if i >= 100000 or i / fps > 1e7:
                raise ValueError("Split the motion into shorter sequences")
            if isinstance(pose, (dict, set, frozenset)):
                raise ValueError("Expected ordered joint positions")
            joints = {
                key: registration.point(list(v)) for key, v in zip(JOINTS, pose, strict=False)
            }
            if len(joints) != len(JOINTS):
                raise ValueError(f"Expected at least {len(JOINTS)} joints per frame")
            frames.append({"time": i / fps, "joints": joints})
    except TypeError as exc:
        raise ValueError("Expected frames of ordered xyz joint positions") from exc
    if not frames:
        raise ValueError("Motion cannot be empty")
    return {"id": identifier(name), "frames": frames}
