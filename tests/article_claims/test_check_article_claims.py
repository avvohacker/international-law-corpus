#!/usr/bin/env python3
"""Run check_article_claims.py against a temporary copy of the repository."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_article_claims.py"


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


def test_real_repository_claims() -> None:
    result = run(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "unsupported=0" in combined, combined
    assert "uncertain=0" in combined, combined
    assert_expected_totals("article_claims", combined)


def test_changed_article_phrase_fails_and_is_named() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        (root / "site").mkdir(parents=True)
        page = (REPO_ROOT / "site" / "citing.html").read_text(encoding="utf-8")
        page = page.replace("Article 44 has 5 numbered paragraphs.", "Article 44 has 9 numbered paragraphs.")
        (root / "site" / "citing.html").write_text(page, encoding="utf-8")
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "missing" in combined, combined
        assert "Article 44 has 5 numbered paragraphs." in combined, combined


def main() -> int:
    tests = [test_real_repository_claims, test_changed_article_phrase_fails_and_is_named]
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
