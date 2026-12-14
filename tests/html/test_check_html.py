#!/usr/bin/env python3
"""Run check_html.py against the real site and a temporary copy."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_html.py"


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


def test_real_html_valid() -> None:
    result = run(REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert_expected_totals("html", combined)


def test_removed_closing_tag_fails_and_names_page() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        shutil.copytree(
            REPO_ROOT,
            root,
            ignore=shutil.ignore_patterns(".git", ".work", "__pycache__"),
        )
        path = root / "site" / "index.html"
        text = path.read_text(encoding="utf-8")
        # Remove the first closing </p> to unbalance tags.
        text = text.replace("</p>", "", 1)
        path.write_text(text, encoding="utf-8")
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "tag-sbilanciato" in combined, combined
        assert "index.html" in combined, combined


def main() -> int:
    tests = [test_real_html_valid, test_removed_closing_tag_fails_and_names_page]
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
