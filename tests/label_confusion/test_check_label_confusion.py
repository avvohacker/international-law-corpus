#!/usr/bin/env python3
"""Run check_label_confusion.py against a temporary copy of the repository."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_label_confusion.py"


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), "--check", str(root)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def test_real_repository_claims() -> None:
    result = run(REPO_ROOT)
    assert result.returncode == 1, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "references: suspicious=1" in combined, combined
    assert "defect=1" in combined, combined
    assert "legitimate=0" in combined, combined
    assert "unreviewed=0" in combined, combined


def test_changed_label_fails_and_is_named() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        (root / "vienna-1969").mkdir(parents=True)
        unit = (REPO_ROOT / "vienna-1969" / "units.jsonl").read_text(encoding="utf-8")
        unit = unit.replace("paragraph 4(6)", "paragraph 4(7)")
        (root / "vienna-1969" / "units.jsonl").write_text(unit, encoding="utf-8")
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "unreviewed" in combined, combined
        assert "paragraph 4(7)" in combined, combined


def main() -> int:
    tests = [test_real_repository_claims, test_changed_label_fails_and_is_named]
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
