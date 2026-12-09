#!/usr/bin/env python3
"""Run check_consulted.py against the real corpus and a temporary copy."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_consulted.py"


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), "--check", str(root)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def test_real_corpus_consulted() -> None:
    result = run(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "with-date=146" in combined, combined
    assert "sconosciuta=0" in combined, combined
    assert "missing=0" in combined, combined


def test_future_date_fails_and_is_named() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        (root / "vienna-1969").mkdir(parents=True)
        (root / "state-responsibility-2001").mkdir(parents=True)
        shutil.copy(
            REPO_ROOT / "vienna-1969" / "units.jsonl",
            root / "vienna-1969" / "units.jsonl",
        )
        shutil.copy(
            REPO_ROOT / "state-responsibility-2001" / "units.jsonl",
            root / "state-responsibility-2001" / "units.jsonl",
        )
        path = root / "vienna-1969" / "units.jsonl"
        lines = [
            json.dumps({**json.loads(line), "consulted": "2027-01-01"})
            if json.loads(line).get("article") == "5"
            else line
            for line in path.read_text(encoding="utf-8").splitlines()
        ]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "future-date" in combined, combined
        assert "article 5" in combined, combined


def main() -> int:
    tests = [test_real_corpus_consulted, test_future_date_fails_and_is_named]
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
