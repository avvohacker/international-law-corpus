#!/usr/bin/env python3
"""Run check_crossref_coverage.py against a temporary copy of the corpus."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_crossref_coverage.py"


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


def test_real_corpus_has_no_missing() -> None:
    result = run(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "missing=0" in combined, combined
    assert_expected_totals("crossref_coverage", combined)


def test_removed_crossref_fails_and_is_named() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        (root / "vienna-1969").mkdir(parents=True)
        (root / "corpus").mkdir(parents=True)
        shutil.copy(
            REPO_ROOT / "vienna-1969" / "units.jsonl",
            root / "vienna-1969" / "units.jsonl",
        )
        crossrefs = json.loads(
            (REPO_ROOT / "corpus" / "crossrefs.json").read_text(encoding="utf-8")
        )
        # Remove the cross-reference from article 8 to article 7.
        crossrefs["articles"]["8"] = [
            reference
            for reference in crossrefs["articles"].get("8", [])
            if reference.get("to") != "7"
        ]
        (root / "corpus" / "crossrefs.json").write_text(
            json.dumps(crossrefs), encoding="utf-8"
        )
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "missing" in combined, combined
        assert "article 8" in combined, combined
        assert "7" in combined, combined


def main() -> int:
    tests = [test_real_corpus_has_no_missing, test_removed_crossref_fails_and_is_named]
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