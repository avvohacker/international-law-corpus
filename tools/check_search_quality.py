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


STOPWORDS = {
    "a","an","the","of","to","in","for","and","or","by","with","is","are","be","as","at","on","from","that","this","these","those","it","its","was","were","will","would","shall","should","may","can","not","no","if","then","than","so","such","any","all","each","every","other","into","under","over","up","out","about","between","among","through","during","before","after","above","below","again","further","once","here","there","when","where","why","how","what","which","who","whom","whose","been","being","have","has","had","do","does","did","but","nor","yet","too","very","just","only","own","same","too","also","more","most","some","any","both","few","more","other","such","no","nor","not",
}


def _stem(word: str) -> str:
    if len(word) <= 3:
        return word
    for suffix in ("ation","ations","ment","ments","ness","ities","ity","ies","ied","ing","edly","ed","es","s"):
        if word.endswith(suffix):
            word = word[: -len(suffix)]
            break
    if len(word) < 3:
        return word
    return word


def _tokenize(text: str) -> list[str]:
    tokens = []
    for raw in re.split(r"[^a-z0-9]+", str(text).lower()):
        if raw and raw not in STOPWORDS:
            tokens.append(_stem(raw))
    return tokens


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
    base_tokens = _tokenize(normalized)
    query_tokens = []
    synonyms = index.get("synonyms", {})
    for qt in base_tokens:
        query_tokens.append(qt)
        for syn in synonyms.get(qt, []):
            query_tokens.append(syn)
    if not query_tokens:
        return []

    # document frequency
    df = {}
    for unit in index.get("units", []):
        doc_text = " ".join(
            [unit.get("title", ""), str(unit.get("article", ""))]
            + [p.get("text", "") for p in unit.get("paragraphs", [])]
        )
        for token in set(_tokenize(doc_text)):
            df[token] = df.get(token, 0) + 1
    n = len(index.get("units", []))
    import math
    def idf(token):
        return math.log((n + 1) / (df.get(token, 0) + 1)) + 1

    scored = []
    for unit in index.get("units", []):
        key = _article_key(unit.get("page", ""), str(unit.get("article", "")))
        doc_text = " ".join(
            [unit.get("title", ""), str(unit.get("article", ""))]
            + [p.get("text", "") for p in unit.get("paragraphs", [])]
        )
        doc_tokens = _tokenize(doc_text)
        tf = {}
        for token in doc_tokens:
            tf[token] = tf.get(token, 0) + 1
        score = 0
        for qt in query_tokens:
            if qt in tf:
                score += tf[qt] * idf(qt)
        title_tokens = _tokenize(unit.get("title", ""))
        for qt in query_tokens:
            if qt in title_tokens:
                score += 3 * idf(qt)
        if score > 0:
            scored.append((key, score))
    scored.sort(key=lambda item: item[1], reverse=True)
    return [key for key, _ in scored]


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
        raw_acceptable = item.get("acceptable") or [f"{item['instrument']}/{item['article']}"]
        acceptable = set(value.replace("/", ":") for value in raw_acceptable)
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
