#!/usr/bin/env python3
"""Test the snapshot diff on a simulated change to one article.

The test copies the corpus into a temporary directory, changes one line of
article 41, writes old and new snapshots, and asserts that the diff names only
article 41 and shows exactly the changed line. It does not touch the committed
corpus or the reference snapshot.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import snapshot  # noqa: E402

UNITS = REPO_ROOT / "vienna-1969" / "units.jsonl"


def test_modified_article_reports_only_that_article_and_lines() -> None:
    records = [
        json.loads(line)
        for line in UNITS.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    target = next(record for record in records if record["article"] == "41")
    old_text = target["text"]
    lines = old_text.splitlines()
    old_line = next(
        line for line in lines if "Two or more of the parties" in line
    )
    new_line = old_line.replace(
        "Two or more of the parties", "Two or more of the States", 1
    )
    assert old_line != new_line
    lines[lines.index(old_line)] = new_line
    target["text"] = "\n".join(lines)

    with tempfile.TemporaryDirectory() as directory:
        modified_jsonl = Path(directory) / "units.jsonl"
        modified_jsonl.write_text(
            "\n".join(json.dumps(record, ensure_ascii=False) for record in records)
            + "\n",
            encoding="utf-8",
        )
        old_snapshot = Path(directory) / "old.json"
        new_snapshot = Path(directory) / "new.json"
        old_snapshot.write_text(
            snapshot.dump_snapshot(snapshot.build_snapshot(UNITS)),
            encoding="utf-8",
        )
        new_snapshot.write_text(
            snapshot.dump_snapshot(snapshot.build_snapshot(modified_jsonl)),
            encoding="utf-8",
        )
        result = subprocess.run(
            [
                sys.executable,
                str(REPO_ROOT / "tools" / "snapshot.py"),
                "diff",
                "--old",
                str(old_snapshot),
                "--new",
                str(new_snapshot),
            ],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )

    assert result.returncode == 0, result.stdout + result.stderr
    output = result.stdout
    assert "modified: 41" in output, output
    assert output.count("modified:") == 1, output
    assert f"-{old_line}" in output, output
    assert f"+{new_line}" in output, output
    assert "added:" not in output, output
    assert "removed:" not in output, output
    print(output)


TESTS = [test_modified_article_reports_only_that_article_and_lines]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {test.__name__}: {exc}")
        else:
            print(f"PASS {test.__name__}")
    print()
    print(f"{len(TESTS) - failures}/{len(TESTS)} tests passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
