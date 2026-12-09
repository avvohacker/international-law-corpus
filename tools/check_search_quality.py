#!/usr/bin/env python3
"""Measure how well the site search answers natural-language questions.

Usage:
    python tools/check_search_quality.py [--check] [repo_root]

Reads ``corpus/search_queries.json`` and the search index embedded in
``site/search.html``. For every query the expected article (or articles, when
a question is genuinely ambiguous) must appear in the first page of results
to count as found.

Metrics printed:
    total, first (first result), top5 (in the first five), not_found.

With --check the command exits 1 when the share of queries whose expected
article is in the first five results is below ``threshold_top5``.
"""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
QUERIES_FILE = REPO_ROOT / "corpus" / "search_queries.json"
SEARCH_PAGE = REPO_ROOT / "site" / "search.html"
INDEX_RE = re.compile(r'<script\b[^>]*\bid="search-index"[^>]*>(.*?)</script>', re.DOTALL)


def _normalize(value: str) -> str:
    return " ".join(str(value).strip().lower().split())


def _load_index(root: Path) -> dict:
    page = root / "site" / "search.html"
    if not page.is_file():
        raise SystemExit(f"SEARCH INDEX MISSING: {page}")
    match = INDEX_RE.search(page.read_text(encoding="utf-8"))
    if not match:
        raise SystemExit(f"SEARCH INDEX NOT FOUND in {page}")
    return json.loads(match.group(1))


def _article_key(result_page: str, article: str) -> str:
    prefix = "/".join(result_page.split("/")[:-1])
    return f"{prefix}:{article}" if prefix else str(article)


def _search(index: dict, query: str) -> list[str]:
    """Return article keys in result order, mirroring the browser search."""
    normalized = _normalize(query)
    if not normalized:
        return []
    # Direct alias lookup.
    target = index.get("aliases", {}).get(normalized)
    if target is not None:
        key = _article_key(target.get("page", ""), str(target.get("article", "")))
        return [key]
    by_article = {}
    for unit in index.get("units", []):
        key = _article_key(unit.get("page", ""), str(unit.get("article", "")))
        by_article[key] = unit

    found_keys: list[str] = []
    for unit in index.get("units", []):
        key = _article_key(unit.get("page", ""), str(unit.get("article", "")))
        paragraphs = [
            paragraph
            for paragraph in unit.get("paragraphs", [])
            if normalized in _normalize(paragraph.get("text", ""))
        ]
        if paragraphs:
            for _ in paragraphs:
                found_keys.append(key)
        elif normalized in _normalize(f"{unit.get('title', '')} {unit.get('article', '')}"):
            found_keys.append(key)
    return found_keys


def check(root: Path) -> int:
    queries_path = root / "corpus" / "search_queries.json"
    if not queries_path.is_file():
        raise SystemExit(f"QUERIES FILE MISSING: {queries_path}")
    data = json.loads(queries_path.read_text(encoding="utf-8"))
    threshold = float(data.get("threshold_top5", 0.0))
    page_size = int(data.get("first_page_size", 10))
    index = _load_index(root)

    total = 0
    first = 0
    top5 = 0
    not_found = 0
    worst: list[tuple[int, str]] = []

    for item in data.get("queries", []):
        total += 1
        acceptable = set(item.get("acceptable") or [f"{item['instrument']}/{item['article']}"])
        results = _search(index, item["question"])
        position = None
        for idx, key in enumerate(results[:page_size]):
            if key in acceptable:
                position = idx
                break
        if position is None:
            not_found += 1
            worst.append((len(results), item["question"]))
        else:
            if position == 0:
                first += 1
            if position < 5:
                top5 += 1

    ratio = (top5 / total) if total else 0.0
    print(f"search quality: total={total} first={first} top5={top5} not_found={not_found}")
    print(f"threshold_top5={threshold:.4f} actual={ratio:.4f}")
    if worst:
        print("worst cases:")
        for _, question in sorted(worst)[:3]:
            print(f"  - {question}")

    if ratio < threshold:
        print("FAIL: top5 ratio below threshold")
        return 1
    print("OK")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    parser.add_argument("root", nargs="?", default=None)
    args = parser.parse_args()
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    status = check(root)
    if args.check:
        return status
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
PY