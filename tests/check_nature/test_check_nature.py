#!/usr/bin/env python3
"""Test the check_nature.py behavior on a modified copy of the site.

The tests copy the generated site into a temporary directory. One test
asserts that the unmodified copy passes; the other strips the
instrument-nature notice from one page that cites the non-binding
instrument and asserts that the check then fails with exit status 1,
listing the page and the source.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]


def copy_site(directory: str) -> Path:
    site_copy = Path(directory) / "site"
    shutil.copytree(REPO_ROOT / "site", site_copy)
    return site_copy


def run_check_nature(site_dir: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "tools" / "check_nature.py"),
            str(site_dir),
        ],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def test_pristine_site_passes_check() -> None:
    with tempfile.TemporaryDirectory() as directory:
        site_copy = copy_site(directory)
        result = run_check_nature(site_copy)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "all contain the recorded nature phrase" in result.stdout


def test_missing_nature_on_citing_page_fails_check() -> None:
    with tempfile.TemporaryDirectory() as directory:
        site_copy = copy_site(directory)
        target = site_copy / "index.html"
        kept = [
            line
            for line in target.read_text(encoding="utf-8").splitlines(keepends=True)
            if 'class="instrument-nature"' not in line
        ]
        assert len(kept) < len(
            target.read_text(encoding="utf-8").splitlines(keepends=True)
        ), "expected index.html to contain the nature notice"
        target.write_text("".join(kept), encoding="utf-8")
        result = run_check_nature(site_copy)
        assert result.returncode == 1, result.stdout + result.stderr
        assert "index.html" in result.stderr, result.stderr
        assert "state-responsibility-2001" in result.stderr, result.stderr


TESTS = [test_pristine_site_passes_check, test_missing_nature_on_citing_page_fails_check]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {test.__name__}: {exc}")
        else:
            print(f"PASS {test.__name__}")
    print()
    print(f"{len(TESTS) - failures}/{len(TESTS)} tests passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
