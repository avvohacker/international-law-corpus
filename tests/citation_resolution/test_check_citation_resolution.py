#!/usr/bin/env python3
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
TOOL = REPO_ROOT / "tools" / "check_citation_resolution.py"


def run(*args):
    return subprocess.run(
        [sys.executable, str(TOOL), *[str(a) for a in args]],
        capture_output=True,
        text=True,
    )


def test_all_resolved() -> None:
    result = run("--check", "--json", REPO_ROOT)
    assert result.returncode == 0, result.stdout + result.stderr
    import json as _json
    payload = _json.loads(result.stdout)
    assert payload["summary"]["citations"] == 5
    assert payload["summary"]["risolta"] == 5
    for key in ("articolo-inesistente", "paragrafo-inesistente",
                "lettera-inesistente", "ancora-mancante"):
        assert payload["summary"][key] == 0


def test_negative_temp_copy() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        shutil.copytree(REPO_ROOT, root, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        path = root / "vienna-1969" / "units.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines()
        out = []
        for line in lines:
            if '"article": "41"' in line:
                line = line.replace("paragraph 1 (a)", "paragraph 9 (a)")
            out.append(line)
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
        result = run("--check", str(root))
        assert result.returncode == 1, result.stdout + result.stderr
        assert "paragrafo-inesistente" in result.stdout + result.stderr


if __name__ == "__main__":
    failures = 0
    for test in (test_all_resolved, test_negative_temp_copy):
        try:
            test()
            print(f"PASS {test.__name__}")
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {test.__name__}: {exc}")
    raise SystemExit(1 if failures else 0)
