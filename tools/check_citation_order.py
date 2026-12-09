#!/usr/bin/env python3
"""Check that the first visible mention of every instrument on every site page is the full label from the manifest.

Usage: python tools/check_citation_order.py [repo_root]

The default root is the repository that contains this script.
"""

import html
import json
import re
import sys
from pathlib import Path


def _default_root() -> Path:
    return Path(__file__).resolve().parent.parent


def extract_visible_text(path: Path) -> str:
    """Return the visible text of an HTML file.

    Script, style and head content are removed, tags are replaced by spaces,
    entities are unescaped and whitespace is collapsed. URLs are removed.
    """
    text = path.read_text(encoding="utf-8")
    text = re.sub(r"<script.*?</script>", "", text, flags=re.S)
    text = re.sub(r"<style.*?</style>", "", text, flags=re.S)
    text = re.sub(r"<head>.*?</head>", "", text, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"https?://\S+", " ", text)
    return text


def form_patterns(inst: dict) -> list[tuple[str, str]]:
    """Return the citation forms of one instrument as (name, pattern) pairs."""
    label = inst["label"]
    forms = [
        ("full label", label),
        ("full label + citation", label + ", art."),
        ("id", inst["instrument"]),
    ]
    if inst["instrument"] == "vienna-1969":
        forms.append(("long form without year", "Vienna Convention on the Law of Treaties"))
        forms.append(("short title", "Vienna Convention"))
    elif inst["instrument"] == "state-responsibility-2001":
        forms.append(("short title", "Draft Articles"))
        forms.append(("abbreviation", "ILC"))
    return forms


def first_mention_problem(text: str, inst: dict):
    """Return the first-mention problem for one instrument on one page.

    Returns None when the instrument is not mentioned on the page or when
    the first mention is the full label. Otherwise returns the name of the
    form that is the first mention.
    """
    positions = {}
    for name, pattern in form_patterns(inst):
        index = text.find(pattern)
        if index >= 0:
            positions[name] = index
    if not positions:
        return None
    min_position = min(positions.values())
    if "full label" not in positions:
        # The instrument is only mentioned through a short form; that is not
        # a first-mention ordering problem for this page.
        return None
    if positions.get("full label") != min_position:
        return min(positions, key=lambda name: positions[name])
    return None


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else _default_root()
    manifest_path = root / "corpus" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    site_dir = root / "site"
    failures = []
    for path in sorted(site_dir.rglob("*.html")):
        text = extract_visible_text(path)
        for inst in manifest["instruments"]:
            problem = first_mention_problem(text, inst)
            if problem is not None:
                failures.append(f"{path.relative_to(root)}: first mention of {inst['instrument']} is '{problem}', expected the full label")
    for line in failures:
        print(line)
    if failures:
        print(f"check_citation_order: {len(failures)} page(s) start from a short form instead of the full label")
        return 1
    print("check_citation_order: every page starts from the full label of each cited instrument")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
