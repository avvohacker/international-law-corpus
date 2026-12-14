#!/usr/bin/env python3
"""Run check_ilc_text.py against a temporary copy of the repository."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_ilc_text.py"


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


def test_real_repository() -> None:
    result = run(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert_expected_totals("ilc_text", combined)


def test_changed_word_fails_and_is_named() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        (root / "vienna-1969").mkdir(parents=True)
        (root / "corpus").mkdir(parents=True)
        unit = (REPO_ROOT / "vienna-1969" / "units.jsonl").read_text(encoding="utf-8")
        unit = unit.replace("applies in relation to such State", "applys in relation to such State")
        (root / "vienna-1969" / "units.jsonl").write_text(unit, encoding="utf-8")
        shutil.copy(REPO_ROOT / "corpus" / "ilc-vienna-1969.txt", root / "corpus" / "ilc-vienna-1969.txt")
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "article 40" in combined, combined
        assert "applys" in combined, combined


def main() -> int:
    tests = [test_real_repository, test_changed_word_fails_and_is_named]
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
EOF