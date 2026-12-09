#!/usr/bin/env python3
"""Run check_rendered.py against a temporary copy of the site."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_rendered.py"
SITE = REPO_ROOT / "site"


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), "--check", str(root)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def test_real_site_is_rendered() -> None:
    result = run(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "rendered-ok=146" in combined, combined
    assert "missing-text=0" in combined, combined
    assert "text-differs=0" in combined, combined


def test_removed_article_fails() -> None:
    if not SITE.is_dir():
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        root.mkdir()
        shutil.copytree(SITE, root / "site")
        # Keep corpus and units so the checker can read them.
        shutil.copytree(REPO_ROOT / "vienna-1969", root / "vienna-1969")
        shutil.copytree(REPO_ROOT / "state-responsibility-2001", root / "state-responsibility-2001")
        target = root / "site" / "vienna-1969" / "article-5.html"
        target.unlink()
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "missing-text" in combined, combined
        assert "article 5" in combined, combined


def main() -> int:
    tests = [test_real_site_is_rendered, test_removed_article_fails]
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
