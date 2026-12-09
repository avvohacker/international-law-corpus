#!/usr/bin/env python3
"""Run check_published.py against the real site and a temporary copy."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_published.py"


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), "--check", str(root)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def test_real_published_coincides() -> None:
    result = run(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "coincide=440" in combined, combined
    assert "manca=0" in combined, combined
    assert "diverso=0" in combined, combined
    assert "in-piu=0" in combined, combined


def test_changed_character_fails_and_names_field() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        shutil.copytree(
            REPO_ROOT,
            root,
            ignore=shutil.ignore_patterns(".git", ".work", "__pycache__"),
        )
        path = root / "site" / "data" / "vienna-1969-corpus.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["units"][0]["text"] = data["units"][0]["text"][:-1] + "X"
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "diverso" in combined, combined
        assert "field text" in combined, combined


def main() -> int:
    tests = [test_real_published_coincides, test_changed_character_fails_and_names_field]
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
