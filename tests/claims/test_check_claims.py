#!/usr/bin/env python3
"""Run check_claims.py against a temporary copy of the repository."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_claims.py"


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
    assert "claims: total=20" in combined, combined
    assert "true=13" in combined, combined
    assert "stale=3" in combined, combined
    assert "unsupported=4" in combined, combined


def test_changed_readme_number_fails_and_is_named() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        (root / "vienna-1969").mkdir(parents=True)
        readme = (REPO_ROOT / "vienna-1969" / "README.md").read_text(encoding="utf-8")
        readme = readme.replace("87 units", "88 units")
        (root / "vienna-1969" / "README.md").write_text(readme, encoding="utf-8")
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "stale" in combined, combined
        assert "87 units" in combined, combined


def main() -> int:
    tests = [test_real_repository_claims, test_changed_readme_number_fails_and_is_named]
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
