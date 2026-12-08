#!/usr/bin/env python3
"""Test the check_nature.py behavior on a modified copy of the site.

The tests copy the generated site into a temporary directory. One test
asserts that the unmodified copy passes; another strips the
instrument-nature notice from one page that cites the non-binding
instrument and asserts that the check then fails with exit status 1,
listing the page and the source. Two more tests use a synthetic
manifest: a source with binding "soft law" and no nature must make
the check fail, and a source with binding "treaty in force" and no
nature must not require the nature phrase.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
TOOL = REPO_ROOT / "tools" / "check_nature.py"


def copy_site(directory: str) -> Path:
    site_copy = Path(directory) / "site"
    shutil.copytree(REPO_ROOT / "site", site_copy)
    return site_copy


def run_check_nature(site_dir: Path, manifest: Path | None = None) -> subprocess.CompletedProcess:
    command = [sys.executable, str(TOOL)]
    if manifest is not None:
        command += ["--manifest", str(manifest)]
    if site_dir is not None:
        command.append(str(site_dir))
    return subprocess.run(
        command,
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def write_manifest(directory: Path, source: dict) -> Path:
    manifest = {
        "instruments": [
            {
                "instrument": "test-source",
                "label": "Test Source",
                "path": "test-source/units.jsonl",
                "source": source,
            }
        ]
    }
    path = directory / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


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
        original_lines = target.read_text(encoding="utf-8").splitlines(keepends=True)
        kept = [
            line
            for line in original_lines
            if 'class="instrument-nature"' not in line
        ]
        assert len(kept) < len(original_lines), "expected index.html to contain the nature notice"
        target.write_text("".join(kept), encoding="utf-8")
        result = run_check_nature(site_copy)
        assert result.returncode == 1, result.stdout + result.stderr
        assert "index.html" in result.stderr, result.stderr
        assert "state-responsibility-2001" in result.stderr, result.stderr


def test_soft_law_without_nature_fails_check() -> None:
    with tempfile.TemporaryDirectory() as directory:
        temp = Path(directory)
        manifest = write_manifest(temp, {"binding": "soft law"})
        result = run_check_nature(temp, manifest=manifest)
        assert result.returncode == 1, result.stdout + result.stderr
        assert "test-source" in result.stderr, result.stderr
        assert "no nature is recorded" in result.stderr, result.stderr


def test_treaty_in_force_does_not_require_nature() -> None:
    with tempfile.TemporaryDirectory() as directory:
        temp = Path(directory)
        manifest = write_manifest(temp, {"binding": "treaty in force"})
        result = run_check_nature(temp, manifest=manifest)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "0 page(s) cite a non-binding instrument" in result.stdout


TESTS = [
    test_pristine_site_passes_check,
    test_missing_nature_on_citing_page_fails_check,
    test_soft_law_without_nature_fails_check,
    test_treaty_in_force_does_not_require_nature,
]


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
