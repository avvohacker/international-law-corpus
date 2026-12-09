#!/usr/bin/env python3
"""Run check_verification_status.py against the real site and a temp copy."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_verification_status.py"
SITE = REPO_ROOT / "site"


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), "--check", str(root)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def test_real_page_is_valid() -> None:
    result = run(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "units=146" in combined, combined
    assert "garbling-fail=0" in combined, combined


def test_missing_unit_fails() -> None:
    if not SITE.is_dir():
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        root.mkdir()
        shutil.copytree(SITE, root / "site")
        shutil.copytree(REPO_ROOT / "corpus", root / "corpus")
        shutil.copytree(REPO_ROOT / "docs", root / "docs")
        shutil.copytree(REPO_ROOT / "vienna-1969", root / "vienna-1969")
        shutil.copytree(REPO_ROOT / "state-responsibility-2001", root / "state-responsibility-2001")
        # Remove one whole unit row from the table body.
        page = root / "site" / "verification-status.html"
        text = page.read_text(encoding="utf-8")
        import re
        m = re.search(r"<tbody>(.*?)</tbody>", text, re.S)
        rows = re.findall(r"<tr>.*?</tr>", m.group(1), re.S)
        # drop the first data row
        new_body = m.group(1).replace(rows[0], "", 1)
        text = text.replace(m.group(1), new_body, 1)
        page.write_text(text, encoding="utf-8")
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "missing unit" in combined or "row-count" in combined, combined


def test_wrong_total_fails() -> None:
    if not SITE.is_dir():
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        root.mkdir()
        shutil.copytree(SITE, root / "site")
        shutil.copytree(REPO_ROOT / "corpus", root / "corpus")
        shutil.copytree(REPO_ROOT / "docs", root / "docs")
        shutil.copytree(REPO_ROOT / "vienna-1969", root / "vienna-1969")
        shutil.copytree(REPO_ROOT / "state-responsibility-2001", root / "state-responsibility-2001")
        page = root / "site" / "verification-status.html"
        text = page.read_text(encoding="utf-8")
        text = text.replace("<strong>146</strong> units total:", "<strong>145</strong> units total:", 1)
        page.write_text(text, encoding="utf-8")
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr


def main() -> int:
    tests = [test_real_page_is_valid, test_missing_unit_fails, test_wrong_total_fails]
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
