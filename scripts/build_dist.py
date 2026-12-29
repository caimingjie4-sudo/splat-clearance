"""Create a normalized sdist and build the wheel from its exact contents.

Use a clean checkout, CPython 3.12 and requirements/build-py312.txt. The build
runs offline with the tools installed in the active environment. Run only on
source code you trust.
"""

from __future__ import annotations

import argparse
import gzip
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]


def normalize(raw, dest, source, epoch):
    # Store only regular files. Parent directories are implicit.
    seen = set()
    with tarfile.open(raw, "r:gz") as original, dest.open("xb") as target:
        with gzip.GzipFile(filename="", fileobj=target, mode="wb", mtime=epoch) as out:
            with tarfile.open(fileobj=out, mode="w", format=tarfile.PAX_FORMAT) as archive:
                for entry in sorted(original.getmembers(), key=lambda e: e.name):
                    if entry.isdir():
                        continue
                    path = PurePosixPath(entry.name)
                    name = path.as_posix()
                    if (
                        not entry.isfile()
                        or path.is_absolute()
                        or ".." in path.parts
                        or "\\" in name
                        or ":" in name
                        or name in seen
                        or len(path.parts) < 2
                        or path.parts[0] != source.name
                    ):
                        raise ValueError(f"Unexpected source archive entry {name!r}")
                    seen.add(name)
                    extracted = source.joinpath(*path.parts[1:])
                    extracted.parent.mkdir(parents=True, exist_ok=True)
                    with original.extractfile(entry) as src, extracted.open("xb") as local:
                        shutil.copyfileobj(src, local)
                    record = tarfile.TarInfo(name)
                    record.size = entry.size
                    record.mtime = epoch
                    record.mode = 0o644
                    with extracted.open("rb") as data:
                        archive.addfile(record, data)


def build(root, kind, out, env):
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-B",
            "-m",
            "build",
            "--no-isolation",
            kind,
            "--outdir",
            str(out),
            str(root),
        ],
        cwd=root,
        env=env,
        check=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument(
        "--epoch",
        type=int,
        default=os.environ.get("SOURCE_DATE_EPOCH", "1704067200"),
        help="UTC Unix time for archive members, defaults to 2024-01-01",
    )
    args = parser.parse_args()
    if not 315532800 <= args.epoch <= 4294967295:
        parser.error("Use a timestamp compatible with ZIP and gzip")
    out = args.out.resolve()
    env = dict(os.environ, SOURCE_DATE_EPOCH=str(args.epoch), TZ="UTC", PYTHONHASHSEED="0")
    with tempfile.TemporaryDirectory(prefix="splat-build-") as work:
        work = Path(work)
        build(ROOT, "--sdist", work / "initial", env)
        (raw,) = (work / "initial").glob("*.tar.gz")
        source = work / raw.name.removesuffix(".tar.gz")
        sdist = work / raw.name
        normalize(raw, sdist, source, args.epoch)
        build(source, "--wheel", work / "wheel", env)
        (wheel,) = (work / "wheel").glob("*.whl")
        out.mkdir(parents=True, exist_ok=True)
        if any((out / f.name).exists() for f in (sdist, wheel)):
            raise FileExistsError("Choose an output folder without existing packages")
        for item in (sdist, wheel):
            with item.open("rb") as src, (out / item.name).open("xb") as dest:
                shutil.copyfileobj(src, dest)
            print(out / item.name)


if __name__ == "__main__":
    main()
