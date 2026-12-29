"""Evaluate synthetic joint positions in millimetres, without any model assets."""

from splat_clearance.analysis import analyze
from splat_clearance.coords import Registration
from splat_clearance.joints import JOINTS, body_template, smpl_motion
from splat_clearance.model import parse_case


def synthetic_frames():
    # One upright toy pose in the first-22 joint order. Shift it sideways.
    pose = [
        (0, 930, 0),
        (85, 930, 0),
        (-85, 930, 0),
        (0, 1070, 0),
        (95, 510, 20),
        (-95, 510, 20),
        (0, 1210, 0),
        (98, 91, 0),
        (-98, 91, 0),
        (0, 1350, 0),
        (98, 60, 170),
        (-98, 60, 170),
        (0, 1490, 0),
        (85, 1400, 0),
        (-85, 1400, 0),
        (0, 1630, 20),
        (190, 1390, 0),
        (-190, 1390, 0),
        (240, 1100, 0),
        (-240, 1100, 0),
        (270, 850, 10),
        (-270, 850, 10),
    ]
    assert len(pose) == len(JOINTS)
    return [[(x + dx, y, z) for x, y, z in pose] for dx in (0, 50, 100)]


def main():
    frames = synthetic_frames()
    # Substitute your own world-space T x J x 3 positions, with J >= 22.
    motion = smpl_motion(frames, fps=5, registration=Registration(0.001), name="slide")
    case = parse_case(
        {
            "format": "splat-clearance/1",
            "body": body_template(),
            "motions": [motion],
            "scene": [
                {"id": "counter", "type": "box", "center": [0.79, 0.46, 0], "size": [0.76, 0.92, 1]}
            ],
        }
    )
    closest = analyze(case)["motions"][0]["minimum"]
    print(
        f"{closest['part']} / {closest['obstacle']}: {closest['gap_m'] * 1000:.1f} mm at {closest['time_s']:.1f} s"
    )
    # The wrist reaches x=0.37 m at the last sample. The left face is at 0.41 m.
    assert abs(closest["gap_m"] - (0.41 - 0.37 - 0.046)) < 1e-9


if __name__ == "__main__":
    main()
