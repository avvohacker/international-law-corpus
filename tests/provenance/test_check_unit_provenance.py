#!/usr/bin/env python3
"""Run check_unit_provenance.py against a temporary copy of the corpus."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_unit_provenance.py"
SOURCE_PDF = REPO_ROOT / ".tmp-source-pdfs" / "vienna-1969.pdf"


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), "--check", str(root)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def test_real_corpus_is_complete() -> None:
    result = run(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "complete=146" in combined, combined
    assert "missing-field=0" in combined, combined
    assert "hash-mismatch=0" in combined, combined


def test_altered_hash_fails_and_is_named() -> None:
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return
    if not SOURCE_PDF.is_file():
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        (root / "vienna-1969").mkdir(parents=True)
        (root / "corpus").mkdir(parents=True)
        (root / ".tmp-source-pdfs").mkdir(parents=True)
        shutil.copy(
            REPO_ROOT / "vienna-1969" / "units.jsonl",
            root / "vienna-1969" / "units.jsonl",
        )
        shutil.copy(
            REPO_ROOT / "corpus" / "manifest.json",
            root / "corpus" / "manifest.json",
        )
        shutil.copy(
            SOURCE_PDF,
            root / ".tmp-source-pdfs" / "vienna-1969.pdf",
        )
        path = root / "vienna-1969" / "units.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines()
        records = [json.loads(line) for line in lines]
        records[0]["source"]["sha256"] = "0" * 64
        path.write_text(
            "\n".join(json.dumps(record) for record in records) + "\n",
            encoding="utf-8",
        )
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "hash-mismatch" in combined, combined
        assert f"article {records[0]['article']}" in combined, combined


def main() -> int:
    tests = [test_real_corpus_is_complete, test_altered_hash_fails_and_is_named]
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
