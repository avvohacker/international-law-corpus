#!/usr/bin/env python3
"""Check that the published site renders every corpus unit faithfully.

For each of the 146 units this tool opens the generated article page in site/
and checks that:

- the page contains the article number;
- the full text of the unit appears on the page, unchanged;
- the source URL, source SHA-256 and formal citation appear on the page;
- the unit is present in the embedded search index, with a phrase from its
  text, so that a reader can find it by searching.

Verdicts:

- ``rendered-ok``: every check passes;
- ``missing-text``: the unit text is absent from the page;
- ``text-differs``: the page text differs from the unit text;
- ``missing-source``: a source field is absent from the page;
- ``missing-ref``: the unit is absent from the search index.

Usage: python tools/check_rendered.py [--check] [repo_root]

With --check the command exits 1 on any verdict other than ``rendered-ok``.
"""

import argparse
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from build_site import _slugify  # noqa: E402

INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")


def _default_root() -> Path:
    return REPO_ROOT


def _normalize(text: str) -> str:
    return " ".join(text.split())


def _article_filename(article: str) -> str:
    if article == "preamble":
        return "article-preamble.html"
    if article == "annex":
        return "article-annex.html"
    return f"article-{article}.html"


def _page_article_number(html_text: str, article: str) -> bool:
    # The article number appears in the title and heading. Accept the literal
    # article id for numbered articles and the words for the two specials.
    if article == "preamble":
        return "Preamble" in html_text or "preamble" in html_text.lower()
    if article == "annex":
        return "Annex" in html_text or "annex" in html_text.lower()
    return f"— {article} —" in html_text or f"art. {article}" in html_text.lower()


def _extract_page_text(html_text: str) -> str:
    match = re.search(r'<article class="full-text">(.*?)</article>', html_text, re.S)
    if not match:
        return ""
    paragraphs = re.findall(
        r'<p class="treaty-paragraph"[^>]*>(.*?)</p>', match.group(1), re.S
    )
    if not paragraphs:
        paragraphs = [match.group(1)]
    text = "\n".join(html.unescape(re.sub(r"<[^>]+>", "", paragraph)) for paragraph in paragraphs)
    return text


def _source_present(html_text: str, unit: dict) -> bool:
    source = unit.get("source", {})
    citation = source.get("citation", "")
    url = source.get("url", "")
    sha = source.get("sha256", "")
    if citation and citation not in html_text:
        return False
    if url and url not in html_text:
        return False
    if sha and sha not in html_text:
        return False
    return True


def _load_search_index(site_dir: Path) -> dict | None:
    search_path = site_dir / "search.html"
    if not search_path.is_file():
        return None
    text = search_path.read_text(encoding="utf-8")
    match = re.search(r'<script\b[^>]*\bid="search-index"[^>]*>(.*?)</script>', text, re.S)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except (json.JSONDecodeError, ValueError):
        return None


def check(root: Path):
    site_dir = root / "site"
    results = []
    search_index = _load_search_index(site_dir)
    index_units = []
    if isinstance(search_index, dict):
        index_units = search_index.get("units", [])
    # Build a lookup from (instrument, article) to concatenated paragraph text.
    index_text = {}
    for entry in index_units:
        # The index entry does not carry the instrument explicitly, but the
        # page path does. Infer the instrument from the page path.
        page = entry.get("page", "")
        instrument = page.split("/", 1)[0] if "/" in page else ""
        article = str(entry.get("article", ""))
        paragraphs = entry.get("paragraphs", [])
        joined = "\n".join(
            paragraph.get("text", "")
            for paragraph in paragraphs
            if isinstance(paragraph, dict)
        )
        index_text.setdefault((instrument, article), "")
        index_text[(instrument, article)] += "\n" + joined

    for instrument in INSTRUMENTS:
        units_path = root / instrument / "units.jsonl"
        if not units_path.is_file():
            continue
        for line in units_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            unit = json.loads(line)
            article = str(unit.get("article", ""))
            page_path = site_dir / instrument / _article_filename(article)
            verdict = "rendered-ok"
            detail = ""

            if not page_path.is_file():
                verdict = "missing-text"
                detail = "page file missing"
                results.append(
                    {
                        "instrument": instrument,
                        "article": article,
                        "verdict": verdict,
                        "detail": detail,
                    }
                )
                continue

            html_text = page_path.read_text(encoding="utf-8")
            unit_text = _normalize(unit.get("text", ""))
            page_text = _normalize(_extract_page_text(html_text))

            if not page_text:
                verdict = "missing-text"
                detail = "no article text on page"
            elif page_text != unit_text:
                verdict = "text-differs"
                # Show the first point of difference.
                for index, (left, right) in enumerate(zip(page_text, unit_text)):
                    if left != right:
                        detail = (
                            f"first difference at character {index}: "
                            f"page={page_text[max(0, index - 20):index + 20]!r}, "
                            f"unit={unit_text[max(0, index - 20):index + 20]!r}"
                        )
                        break
                else:
                    detail = (
                        f"length differs: page={len(page_text)}, "
                        f"unit={len(unit_text)}"
                    )
            elif not _page_article_number(html_text, article):
                verdict = "missing-text"
                detail = "article number not found on page"
            elif not _source_present(html_text, unit):
                verdict = "missing-source"
                detail = "source URL, SHA-256 or citation missing"
            else:
                # Search index check.
                indexed = index_text.get((instrument, article), "")
                if not indexed.strip():
                    verdict = "missing-ref"
                    detail = "unit absent from search index"
                else:
                    words = unit.get("text", "").split()
                    phrase = " ".join(words[:8])
                    if phrase and _normalize(phrase) not in _normalize(indexed):
                        verdict = "missing-ref"
                        detail = "unit text not searchable"

            results.append(
                {
                    "instrument": instrument,
                    "article": article,
                    "verdict": verdict,
                    "detail": detail,
                }
            )

    return results


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        description="Check that the published site renders every corpus unit."
    )
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 on any verdict other than rendered-ok",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else _default_root()
    results = check(root)

    counts = {
        "rendered-ok": 0,
        "missing-text": 0,
        "text-differs": 0,
        "missing-source": 0,
        "missing-ref": 0,
    }
    for result in results:
        counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1

    for result in results:
        if result["verdict"] != "rendered-ok":
            suffix = f" ({result['detail']})" if result["detail"] else ""
            print(
                f"{result['verdict']}: {result['instrument']} article "
                f"{result['article']}{suffix}"
            )

    print(
        "rendered: "
        f"rendered-ok={counts['rendered-ok']}, "
        f"missing-text={counts['missing-text']}, "
        f"text-differs={counts['text-differs']}, "
        f"missing-source={counts['missing-source']}, "
        f"missing-ref={counts['missing-ref']}"
    )

    if args.check and any(
        result["verdict"] != "rendered-ok" for result in results
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
