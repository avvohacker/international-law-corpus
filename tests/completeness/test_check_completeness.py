#!/usr/bin/env python3
"""Run check_completeness.py against a temporary copy of the corpus."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_completeness.py"
SOURCE_PDF = REPO_ROOT / ".tmp-source-pdfs" / "vienna-1969.pdf"


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), "--check", str(root)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def assert_expected_totals(tool: str, combined: str) -> None:
    path = Path(__file__).resolve().parents[1] / "expected_totals.txt"
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        if line.startswith(tool + ":"):
            for total in line.split(":", 1)[1].split(","):
                total = total.strip()
                assert total in combined, (
                    f"expected total {total!r} not found in output"
                )


def test_real_corpus_is_complete() -> None:
    result = run(REPO_ROOT)
    if not SOURCE_PDF.is_file():
        assert result.returncode == 0, result.stdout + result.stderr
        return
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "missing=0" in combined, combined
    assert "duplicated=0" in combined, combined
    assert_expected_totals("completeness", combined)


def test_removed_unit_fails_and_is_named() -> None:
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return
    if not SOURCE_PDF.is_file():
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        (root / "vienna-1969").mkdir(parents=True)
        (root / ".tmp-source-pdfs").mkdir(parents=True)
        shutil.copy(
            REPO_ROOT / "vienna-1969" / "units.jsonl",
            root / "vienna-1969" / "units.jsonl",
        )
        shutil.copy(
            REPO_ROOT / ".tmp-source-pdfs" / "vienna-1969.pdf",
            root / ".tmp-source-pdfs" / "vienna-1969.pdf",
        )
        # Remove the unit for article 5.
        path = root / "vienna-1969" / "units.jsonl"
        lines = [
            line
            for line in path.read_text(encoding="utf-8").splitlines()
            if json.loads(line).get("article") != "5"
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "missing" in combined, combined
        assert "article 5" in combined, combined


def main() -> int:
    tests = [test_real_corpus_is_complete, test_removed_unit_fails_and_is_named]
    failures = 0
    for test in tests:
        try:
            test()
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {test.__name__}: {exc}")
        else:
            print(f"PASS {test.__name__}")
    print()
    print(f"{len(tests) - failures}/{len(tests)} tests passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
