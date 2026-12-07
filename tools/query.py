#!/usr/bin/env python3
"""
Query the Vienna Convention corpus (JSONL) from the command line.

Usage:
    python tools/query.py <corpus> <article|search>
      corpus   path to units.jsonl
      article  article id: "preamble", "1".."85", "annex"
      search   one or more words; units whose text contains ALL words are printed

Prints the matching unit(s) as JSON (article, text, source), one per line,
followed by a blank line. Multiple matches (search) are printed in corpus order.
"""

import json
import sys
from pathlib import Path


def load_corpus(path: str) -> list[dict]:
    path = Path(path)
    if not path.is_file():
        sys.exit(f"corpus not found: {path}")
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.rstrip("\n")
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                sys.exit(f"invalid JSON on line {line_no} of {path}: {exc}")
    return rows


VALID_ARTICLES = {"preamble"} | {str(n) for n in range(1, 86)} | {"annex"}


def by_article(rows: list[dict], article: str) -> list[dict]:
    if article not in VALID_ARTICLES:
        sys.exit(
            f"unknown article: {article!r}. "
            f"Expected one of: preamble, 1..85, annex"
        )
    out = [r for r in rows if r.get("article") == article]
    if not out:
        # article valid but absent -> empty result, not an error
        return out
    return out


def by_words(rows: list[dict], words: list[str]) -> list[dict]:
    if not words:
        sys.exit("search requires at least one word")
    lower_words = [w.lower() for w in words]
    out = []
    for r in rows:
        text = r.get("text", "")
        if not text:
            continue
        low = text.lower()
        if all(w in low for w in lower_words):
            out.append(r)
    return out


def print_unit(unit: dict) -> None:
    print(json.dumps(unit, ensure_ascii=False, sort_keys=True))
    print()  # blank line between units


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(
            "usage: python tools/query.py <corpus> <article|search> [words...]\n"
            "\n"
            "  article mode:  python tools/query.py units.jsonl 41\n"
            "  search mode:   python tools/query.py units.jsonl 'pacta sunt'\n"
        )

    corpus_path = sys.argv[1]
    rows = load_corpus(corpus_path)

    second = sys.argv[2]

    # Article mode: second argument is a single article id.
    if second in VALID_ARTICLES:
        units = by_article(rows, second)
        if not units:
            print(f"no unit for article {second!r}", file=sys.stderr)
            sys.exit(0)
        for u in units:
            print_unit(u)
        return

    # Search mode: second argument plus any further arguments are search words.
    words = sys.argv[2:]
    units = by_words(rows, words)
    if not units:
        print("no unit contains all of: " + " ".join(words), file=sys.stderr)
        sys.exit(0)
    for u in units:
        print_unit(u)


if __name__ == "__main__":
    main()
