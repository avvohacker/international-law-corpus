#!/usr/bin/env python3
"""Check every quoted passage in the corpus against its declared source.

The corpus sometimes reproduces a passage of a source between quotation
marks. This tool extracts each such passage from vienna-1969/units.jsonl and
state-responsibility-2001/units.jsonl, finds the PDF page that carries the
article that contains it, and compares the passage with the text of that page.

Verdicts:

- ``verbatim``: the passage occurs in the source text after the allowed
  normalizations;
- ``differs``: a close passage occurs, but with one or more differences;
- ``not-found``: no close passage occurs;
- ``no-source``: the article has no mapped page in the source PDF (or the
  PDF is unavailable).

Usage: python tools/check_quotes.py [--check] [repo_root]

The default root is the repository that contains this script. With --check,
the command exits 1 on ``differs`` or ``not-found``.

Normalization rule (the only differences that are NOT reported):

- all runs of whitespace, including line breaks, collapse to a single space;
- the typographic dashes U+2010, U+2011, U+2012, U+2013, U+2014, U+2015
  and U+2212 are treated as the ASCII hyphen-minus. A typographic dash in
  place of a short hyphen is therefore not a difference;
- letter case is ignored, so a passage that differs only in capitalization is
  not a difference.

Everything else, including spelling, punctuation and additional or missing
words, is a difference.
"""

import argparse
import difflib
import json
import re
import sys
from pathlib import Path

try:
    import pymupdf
except ImportError:  # pragma: no cover - optional dependency
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None

CROSSREF_FILES = ()  # kept for symmetry with the other checkers

INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")

PDF_PATHS = {
    "vienna-1969": (".tmp-source-pdfs", "vienna-1969.pdf"),
    "state-responsibility-2001": (".tmp-source-pdfs", "state-responsibility-2001.pdf"),
}

QUOTE_RE = re.compile(r'“([^”]+)”|"([^"]+)"')

DASH_CHARS = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"


def _default_root() -> Path:
    return Path(__file__).resolve().parent.parent


def normalize(text: str) -> str:
    for char in DASH_CHARS:
        text = text.replace(char, "-")
    return " ".join(text.split()).casefold()


def _article_headings(page_text: str, page_index: int) -> list[tuple[str, int]]:
    found: list[tuple[str, int]] = []
    if page_index >= 20:
        for match in re.finditer(r"(?<!\w)ANNEX(?!\w)", page_text, re.IGNORECASE):
            found.append(("annex", match.start()))
    for match in re.finditer(r"(?<!\w)Article\s+(\d{1,2}|[lL])(?!\w)", page_text):
        raw = match.group(1)
        number = 1 if raw.lower() == "l" else int(raw)
        if 1 <= number <= 85 or (page_index < 20 and number <= 59):
            # accept any heading found; the upper bound is checked by callers
            found.append((str(number), match.start()))
    found.sort(key=lambda item: item[1])
    return found


def load_pdf(root: Path, instrument: str):
    if pymupdf is None:
        return ("unavailable", [], [])
    candidates = (
        root / ".tmp-source-pdfs" / f"{instrument}.pdf",
        root / instrument / ".work" / "source.pdf",
        root / ".work" / f"{instrument}.pdf",
    )
    path = None
    for candidate in candidates:
        if candidate.is_file():
            path = candidate
            break
    if path is None:
        return ("unavailable", [], [])
    try:
        document = pymupdf.open(path)
    except Exception:
        return ("unavailable", [], [])
    pages = [page.get_text("text") for page in document]
    document.close()
    if not any(page.strip() for page in pages):
        return ("no-text-layer", pages, [])
    events: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    for page_index, page_text in enumerate(pages):
        for article, offset in _article_headings(page_text, page_index):
            if article in seen:
                continue
            seen.add(article)
            events.append((page_index, offset, article))
    events.sort(key=lambda item: (item[0], item[1]))
    return ("ok", pages, events)


def _article_span(events, pages, article):
    index = next((i for i, event in enumerate(events) if event[2] == article), None)
    if index is None:
        return None
    start_page, start_offset, _ = events[index]
    if index + 1 < len(events):
        end_page, end_offset, _ = events[index + 1]
    else:
        end_page, end_offset = len(pages) - 1, len(pages[-1])
    owned: list[str] = []
    for page_number in range(start_page, end_page + 1):
        if start_page == end_page:
            owned.append(pages[page_number][start_offset:end_offset])
        elif page_number == start_page:
            owned.append(pages[page_number][start_offset:])
        elif page_number == end_page:
            owned.append(pages[page_number][:end_offset])
        else:
            owned.append(pages[page_number])
    return "".join(owned)


def _best_window(quote: str, source: str):
    """Return (best_text, ratio) for the closest window in source."""
    quote_norm = normalize(quote)
    source_norm = normalize(source)
    if not quote_norm or not source_norm:
        return "", 0.0
    words_quote = quote_norm.split()
    words_source = source_norm.split()
    length = len(words_quote)
    if length == 0:
        return "", 0.0
    best_ratio = 0.0
    best_text = ""
    # Try windows whose length is close to the quote length.
    for window_length in (length, max(1, length - 1), length + 1):
        if window_length > len(words_source):
            continue
        for start in range(len(words_source) - window_length + 1):
            window = " ".join(words_source[start : start + window_length])
            ratio = difflib.SequenceMatcher(None, quote_norm, window).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_text = window
    return best_text, best_ratio


def check(root: Path):
    results = []  # list of dicts
    for instrument in INSTRUMENTS:
        units_path = root / instrument / "units.jsonl"
        if not units_path.is_file():
            continue
        units = []
        for line in units_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                units.append(json.loads(line))
        pdf_status, pages, events = load_pdf(root, instrument)
        for unit in units:
            article = str(unit.get("article", ""))
            text = unit.get("text", "")
            for match in QUOTE_RE.finditer(text):
                quote = match.group(1) if match.group(1) is not None else match.group(2)
                quote = quote.strip()
                if not quote:
                    continue
                if pdf_status != "ok":
                    verdict = "no-source"
                    detail = "source PDF is unavailable or has no text layer"
                    found = ""
                else:
                    span = _article_span(events, pages, article)
                    if span is None:
                        verdict = "no-source"
                        detail = f"article {article!r} has no mapped page in the source PDF"
                        found = ""
                    else:
                        norm_quote = normalize(quote)
                        norm_span = normalize(span)
                        if norm_quote in norm_span:
                            verdict = "verbatim"
                            detail = ""
                            found = quote
                        else:
                            found, ratio = _best_window(quote, span)
                            if ratio >= 0.5:
                                verdict = "differs"
                                detail = (
                                    f"expected {quote!r}; found {found!r} "
                                    f"(similarity {ratio:.2f})"
                                )
                            else:
                                verdict = "not-found"
                                detail = "the passage does not occur in the source text"
                                found = ""
                results.append(
                    {
                        "instrument": instrument,
                        "article": article,
                        "quote": quote,
                        "verdict": verdict,
                        "detail": detail,
                    }
                )
    return results


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        description="Check quoted passages in the corpus against their sources."
    )
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 on differs or not-found",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else _default_root()
    results = check(root)
    counts = {"verbatim": 0, "differs": 0, "not-found": 0, "no-source": 0}
    for result in results:
        counts[result["verdict"]] += 1
        if result["verdict"] in ("differs", "not-found", "no-source"):
            print(
                f"{result['verdict']}: {result['instrument']} article "
                f"{result['article']}: {result['quote']!r}"
            )
            if result["detail"]:
                print(f"  {result['detail']}")
    print(
        "quoted passages: "
        + ", ".join(f"{name}={counts[name]}" for name in counts)
    )
    if args.check and (counts["differs"] or counts["not-found"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
PY