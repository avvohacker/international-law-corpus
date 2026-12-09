#!/usr/bin/env python3
"""Run check_quotes.py against a temporary copy of the corpus.

The negative test changes one word inside a quotation and checks that the
checker exits 1 and names that quotation.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_quotes.py"


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), "--check", str(root)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def test_real_corpus_is_all_verbatim() -> None:
    result = run(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "verbatim=15" in (result.stdout + result.stderr), result.stdout + result.stderr
    assert "differs=0" in (result.stdout + result.stderr), result.stdout + result.stderr
    assert "not-found=0" in (result.stdout + result.stderr), result.stdout + result.stderr
    assert "no-source=0" in (result.stdout + result.stderr), result.stdout + result.stderr


def test_changed_quotation_fails_and_is_named() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        (root / "vienna-1969").mkdir(parents=True)
        shutil.copy(REPO_ROOT / "vienna-1969" / "units.jsonl", root / "vienna-1969" / "units.jsonl")
        (root / ".tmp-source-pdfs").mkdir(parents=True)
        shutil.copy(
            REPO_ROOT / ".tmp-source-pdfs" / "vienna-1969.pdf",
            root / ".tmp-source-pdfs" / "vienna-1969.pdf",
        )
        path = root / "vienna-1969" / "units.jsonl"
        text = path.read_text(encoding="utf-8")
        text = text.replace('\\"Treaty\\"', '\\"Tretay\\"')
        path.write_text(text, encoding="utf-8")
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "'Tretay'" in combined, combined
        assert "differs" in combined, combined


def main() -> int:
    tests = [test_real_corpus_is_all_verbatim, test_changed_quotation_fails_and_is_named]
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
PY