#!/usr/bin/env python3
"""Check that every generated site page that cites a non-binding corpus
instrument also contains the recorded nature phrase.

A page cites a non-binding instrument when its HTML contains the
instrument id or its label. For every such page the recorded nature
(source.nature in corpus/manifest.json) must appear in the page.

Usage:
    python3 tools/check_nature.py [SITE_DIR]

SITE_DIR defaults to the repository's site/ directory.

Exit status: 0 when every citing page contains the recorded nature
phrase; 1 when a page is missing it (page and source are listed).
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent


def load_manifest() -> dict:
    manifest_path = REPO_ROOT / "corpus" / "manifest.json"
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def main() -> None:
    args = sys.argv[1:]
    if len(args) > 1:
        print("usage: python3 tools/check_nature.py [SITE_DIR]", file=sys.stderr)
        sys.exit(2)
    if args:
        site_dir = Path(args[0])
    else:
        site_dir = REPO_ROOT / "site"
    if not site_dir.is_dir():
        print(f"site directory not found: {site_dir}", file=sys.stderr)
        sys.exit(2)

    manifest = load_manifest()
    failures = []
    citing = 0
    for inst in manifest.get("instruments", []):
        source = inst.get("source", {}) or {}
        if source.get("binding") != "non-binding text":
            continue
        instrument = inst.get("instrument", "")
        nature = source.get("nature", "")
        if not nature:
            print(
                f"source {instrument!r}: binding is non-binding text but "
                "no nature is recorded",
                file=sys.stderr,
            )
            sys.exit(1)
        tokens = [t for t in (instrument, inst.get("label", "")) if t]
        for path in sorted(site_dir.rglob("*.html")):
            text = path.read_text(encoding="utf-8")
            if not any(t in text for t in tokens):
                continue
            citing += 1
            if nature not in text:
                failures.append((path, instrument))
    if failures:
        for path, instrument in failures:
            print(
                f"page {path.relative_to(site_dir)} lacks the nature phrase "
                f"for non-binding source {instrument}",
                file=sys.stderr,
            )
        sys.exit(1)
    print(
        f"check_nature: {citing} page(s) cite a non-binding instrument, "
        "all contain the recorded nature phrase"
    )


if __name__ == "__main__":
    main()
