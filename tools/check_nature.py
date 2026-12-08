#!/usr/bin/env python3
"""Check that every generated site page that cites a non-binding corpus
instrument also contains the recorded nature phrase.

A page cites a non-binding instrument when its HTML contains the
instrument id or its label. For every such page the recorded nature
(source.nature in corpus/manifest.json) must appear in the page.

A source is non-binding when its binding value is one of
"un general assembly resolution", "ilc text", "soft law" or "unclassified";
every other allowed binding value is binding. A non-binding source must
record a nature: without it the check fails listing the source.

Usage:
    python3 tools/check_nature.py [SITE_DIR] [--manifest PATH]

SITE_DIR defaults to the repository's site/ directory.
--manifest defaults to corpus/manifest.json.

Exit status: 0 when every citing page contains the recorded nature
phrase and every non-binding source records a nature; 1 otherwise.
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

ALLOWED_BINDINGS = {
    "treaty in force",
    "treaty not in force",
    "un general assembly resolution",
    "ilc text",
    "eu regulation",
    "eu directive",
    "soft law",
    "unclassified",
}
NON_BINDING_BINDINGS = {
    "un general assembly resolution",
    "ilc text",
    "soft law",
    "unclassified",
}


def load_manifest(path: Path | None = None) -> dict:
    manifest_path = Path(path) if path is not None else REPO_ROOT / "corpus" / "manifest.json"
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def is_non_binding(source: dict) -> bool:
    return source.get("binding") in NON_BINDING_BINDINGS


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Check that pages citing a non-binding instrument "
        "contain its recorded nature phrase."
    )
    parser.add_argument(
        "site_dir",
        nargs="?",
        default=None,
        help="directory with the generated site HTML (default: the repository site/)",
    )
    parser.add_argument(
        "--manifest",
        default=None,
        help="manifest path (default: corpus/manifest.json)",
    )
    args = parser.parse_args()

    if args.site_dir is not None:
        site_dir = Path(args.site_dir)
    else:
        site_dir = REPO_ROOT / "site"
    if args.manifest is not None:
        manifest = load_manifest(Path(args.manifest))
    else:
        manifest = load_manifest()

    if not site_dir.is_dir():
        print(f"site directory not found: {site_dir}", file=sys.stderr)
        sys.exit(2)

    instruments = manifest.get("instruments", [])
    for inst in instruments:
        source = inst.get("source", {}) or {}
        binding = source.get("binding")
        if binding not in ALLOWED_BINDINGS:
            print(
                f"source {inst.get('instrument', '<unnamed>')}: "
                f"invalid binding value {binding!r}",
                file=sys.stderr,
            )
            sys.exit(1)

    failures = []
    citing = 0
    for inst in instruments:
        source = inst.get("source", {}) or {}
        if not is_non_binding(source):
            continue
        instrument = inst.get("instrument", "")
        nature = source.get("nature", "")
        if not nature:
            print(
                f"source {instrument!r}: binding is {source.get('binding')} "
                "but no nature is recorded",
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
