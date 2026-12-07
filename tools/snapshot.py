#!/usr/bin/env python3
"""
Create, check and compare a snapshot of the corpus JSONL.

Usage:
    python tools/snapshot.py write [--jsonl PATH] [--snapshot PATH]
    python tools/snapshot.py diff --old PATH --new PATH
    python tools/snapshot.py --check [--jsonl PATH] [--snapshot PATH]

A snapshot records, for every unit, the SHA-256 of the full text and the
SHA-256 of every top-level paragraph. It also keeps the full text so that
`diff` can print the changed lines without needing the old JSONL file.
The file is UTF-8 JSON, generated deterministically, and uses only the Python
standard library.

Exit status: 0 success, 1 snapshot mismatch or invalid diff input, 2 usage or
file error.
"""

import difflib
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from build_site import _load_jsonl, split_paragraphs  # noqa: E402

DEFAULT_JSONL = REPO_ROOT / "vienna-1969" / "units.jsonl"
DEFAULT_SNAPSHOT = REPO_ROOT / "corpus" / "snapshot.json"
SNAPSHOT_SCHEMA = "international-law-corpus/snapshot/1"


def text_sha256(text: str) -> str:
    """Return the lowercase SHA-256 of a UTF-8 string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _source_label(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return str(path)


def build_snapshot(jsonl_path: Path = DEFAULT_JSONL) -> dict:
    """Build a snapshot object from one JSONL corpus."""
    path = Path(jsonl_path)
    records = _load_jsonl(path)
    units = []
    paragraph_count = 0
    for record in records:
        article = record.get("article", "")
        text = record.get("text", "")
        paragraphs = split_paragraphs(text)
        paragraph_count += len(paragraphs)
        units.append(
            {
                "article": article,
                "text_sha256": text_sha256(text),
                "paragraphs": [text_sha256(paragraph) for paragraph in paragraphs],
                "text": text,
            }
        )
    return {
        "schema": SNAPSHOT_SCHEMA,
        "instrument": "vienna-1969",
        "source": _source_label(path),
        "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "counts": {
            "units": len(units),
            "paragraphs": paragraph_count,
        },
        "units": units,
    }


def dump_snapshot(snapshot: dict) -> str:
    return json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def write_snapshot(
    jsonl_path: Path = DEFAULT_JSONL, snapshot_path: Path = DEFAULT_SNAPSHOT
) -> dict:
    """Write a fresh snapshot and return its summary."""
    snapshot = build_snapshot(jsonl_path)
    path = Path(snapshot_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_snapshot(snapshot), encoding="utf-8")
    return snapshot


def check_snapshot(
    jsonl_path: Path = DEFAULT_JSONL, snapshot_path: Path = DEFAULT_SNAPSHOT
) -> list[str]:
    """Return errors if the committed snapshot does not match the JSONL."""
    path = Path(snapshot_path)
    if not path.is_file():
        return [f"snapshot not found: {path}"]
    try:
        actual = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"{path} is not valid JSON: {exc}"]
    try:
        expected = build_snapshot(jsonl_path)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        return [f"cannot read {jsonl_path}: {exc}"]
    if actual != expected:
        return [
            f"{path} differs from {jsonl_path}; "
            f"expected {expected['counts']['units']} units and "
            f"{expected['counts']['paragraphs']} paragraphs"
        ]
    return []


def _unit_map(snapshot: dict, label: str) -> dict[str, dict]:
    units = snapshot.get("units")
    if not isinstance(units, list):
        raise ValueError(f"{label} has no units array")
    result: dict[str, dict] = {}
    for unit in units:
        if not isinstance(unit, dict) or not isinstance(unit.get("article"), str):
            raise ValueError(f"{label} has a unit without an article identifier")
        article = unit["article"]
        if article in result:
            raise ValueError(f"{label} has duplicate article {article!r}")
        result[article] = unit
    return result


def diff_snapshots(old_path: Path, new_path: Path) -> str:
    """Return a readable article-level and line-level diff of two snapshots."""
    old_snapshot = json.loads(Path(old_path).read_text(encoding="utf-8"))
    new_snapshot = json.loads(Path(new_path).read_text(encoding="utf-8"))
    old_units = _unit_map(old_snapshot, str(old_path))
    new_units = _unit_map(new_snapshot, str(new_path))

    added = [article for article in new_units if article not in old_units]
    removed = [article for article in old_units if article not in new_units]
    modified = [
        article
        for article in new_units
        if article in old_units
        and new_units[article].get("text_sha256")
        != old_units[article].get("text_sha256")
    ]

    lines: list[str] = []
    for article in added:
        lines.append(f"added: {article}")
    for article in removed:
        lines.append(f"removed: {article}")
    for article in modified:
        lines.append(f"modified: {article}")
        old_text = old_units[article].get("text")
        new_text = new_units[article].get("text")
        if not isinstance(old_text, str) or not isinstance(new_text, str):
            lines.append("  text unavailable in one of the snapshots")
            continue
        diff = difflib.unified_diff(
            old_text.splitlines(),
            new_text.splitlines(),
            fromfile=f"old:{article}",
            tofile=f"new:{article}",
            lineterm="",
            n=0,
        )
        lines.extend(diff)
    if not lines:
        return "no changes"
    return "\n".join(lines)


def _usage() -> str:
    return (
        "usage: python tools/snapshot.py write [--jsonl PATH] [--snapshot PATH]\n"
        "       python tools/snapshot.py diff --old PATH --new PATH\n"
        "       python tools/snapshot.py --check [--jsonl PATH] [--snapshot PATH]"
    )


def _value(args: list[str], name: str) -> str | None:
    if name in args:
        position = args.index(name)
        if position + 1 >= len(args):
            raise ValueError(f"{name} needs a path")
        return args[position + 1]
    return None


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    try:
        jsonl = Path(_value(args, "--jsonl") or DEFAULT_JSONL)
        snapshot = Path(_value(args, "--snapshot") or DEFAULT_SNAPSHOT)

        if "--check" in args:
            errors = check_snapshot(jsonl, snapshot)
            if errors:
                for error in errors:
                    print(f"ERROR: {error}", file=sys.stderr)
                return 1
            actual = json.loads(snapshot.read_text(encoding="utf-8"))
            units = actual["counts"]["units"]
            paragraphs = actual["counts"]["paragraphs"]
            print(
                f"snapshot check passed: {units} units, {paragraphs} paragraphs, "
                f"{units + paragraphs} content hashes."
            )
            return 0

        if not args or args[0] not in ("write", "diff"):
            print(_usage(), file=sys.stderr)
            return 2

        if args[0] == "write":
            result = write_snapshot(jsonl, snapshot)
            units = result["counts"]["units"]
            paragraphs = result["counts"]["paragraphs"]
            print(
                f"snapshot written: {snapshot} "
                f"({units} units, {paragraphs} paragraphs, "
                f"{units + paragraphs} content hashes)."
            )
            return 0

        old = _value(args, "--old")
        new = _value(args, "--new")
        if not old or not new:
            print(_usage(), file=sys.stderr)
            return 2
        print(diff_snapshots(Path(old), Path(new)))
        return 0
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
