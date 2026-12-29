"""Hold body and motions fixed. Slide the cabinets apart symmetrically."""

from splat_clearance.analysis import analyze
from splat_clearance.demo import studio
from splat_clearance.model import parse_case


def main():
    print("opening_m,motion,lower_mm,measured_mm,time_s,part,obstacle,assessment")
    for opening in (0.76, 0.86, 0.96):
        data = studio(opening=opening)
        # Only explicit measurement geometry is needed for a numeric study.
        del data["splats"]
        report = analyze(parse_case(data))
        for motion in report["motions"]:
            m = motion["minimum"]
            print(
                f"{opening:.2f},{motion['id']},{m['lower_m'] * 1000:.4f},"
                f"{m['gap_m'] * 1000:.4f},{m['time_s']:.6f},{m['part']},"
                f"{m['obstacle']},{motion['assessment']}"
            )


if __name__ == "__main__":
    main()
