#!/usr/bin/env python3
"""Check that building the site twice yields byte-identical output.

Usage:
    python tools/check_reproducible_build.py --check
"""
import argparse
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import build_site


def compare_dirs(first: Path, second: Path) -> list[str]:
    """Return a list of differences between two build directories."""
    differences = []
    first_files = {
        path.relative_to(first).as_posix()
        for path in first.rglob("*")
        if path.is_file()
    }
    second_files = {
        path.relative_to(second).as_posix()
        for path in second.rglob("*")
        if path.is_file()
    }
    for name in sorted(first_files - second_files):
        differences.append(f"missing in second build: {name}")
    for name in sorted(second_files - first_files):
        differences.append(f"missing in first build: {name}")
    for name in sorted(first_files & second_files):
        if (first / name).read_bytes() != (second / name).read_bytes():
            differences.append(f"differs: {name}")
    return differences


def build_twice() -> tuple[Path, Path, int]:
    with tempfile.TemporaryDirectory() as first_name, tempfile.TemporaryDirectory() as second_name:
        first = Path(first_name) / "site"
        second = Path(second_name) / "site"
        build_site.SITE_DIR = first
        build_site.build()
        build_site.SITE_DIR = second
        build_site.build()
        # Copy results out before temp dirs vanish.
        first_copy = Path(tempfile.mkdtemp()) / "first"
        second_copy = Path(tempfile.mkdtemp()) / "second"
        import shutil
        shutil.copytree(first, first_copy)
        shutil.copytree(second, second_copy)
        file_count = len(list(first_copy.rglob("*")))
        return first_copy, second_copy, file_count


def main(argv: list[str]) -> int:
    if "--check" not in argv:
        print("usage: python tools/check_reproducible_build.py --check", file=sys.stderr)
        return 2
    first, second, _ = build_twice()
    differences = compare_dirs(first, second)
    file_count = len([p for p in first.rglob("*") if p.is_file()])
    identical = file_count - len(
        [item for item in differences if item.startswith("differs:")]
    )
    print(f"files produced: {file_count}")
    print(f"identical between the two builds: {identical}")
    if differences:
        for item in differences:
            print(item)
        return 1
    print("reproducible: every file is byte-identical between the two builds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
