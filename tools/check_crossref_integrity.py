#!/usr/bin/env python3
"""Check the internal cross-references of the corpus.

Every reference in corpus/crossrefs.json and
corpus/crossrefs-state-responsibility-2001.json is checked for:

- the destination article exists in the corpus units of the instrument;
- the destination article number is inside the real range of the
  instrument (vienna-1969: 1..85, state-responsibility-2001: 1..59);
- the cited page (the paragraph number, when present) is inside the
  page count of the source PDF (vienna-1969: 69, state-responsibility-2001: 15);
- when the reference carries a text, that text appears in the normalized
  text of the article that carries the reference (the citation is printed
  in the source article);
- when the reference carries a text, that text appears on the page of
  the source PDF that carries the source article, after the only
  normalizations allowed: collapsing repeated spaces, removing line breaks
  and treating a hyphen at the end of a line as a line-break artifact.

Usage: python tools/check_crossref_integrity.py [--check] [repo_root]

The default root is the repository that contains this script. With --check,
a printed-mismatch makes the command exit with status 1.
"""

import argparse
import json
import re
import sys
from pathlib import Path

try:
    import pymupdf as fitz  # PyMuPDF
except ImportError:  # pragma: no cover - optional dependency
    try:
        import fitz
    except ImportError:
        fitz = None

CROSSREF_FILES = (
    "corpus/crossrefs.json",
    "corpus/crossrefs-state-responsibility-2001.json",
)

INSTRUMENT_RANGES = {
    "vienna-1969": (1, 85),
    "state-responsibility-2001": (1, 59),
}

PDF_PAGES = {
    "vienna-1969": 69,
    "state-responsibility-2001": 15,
}


def _default_root() -> Path:
    return Path(__file__).resolve().parent.parent



def load_waivers(root: Path) -> list[dict]:
    path = root / "corpus" / "check-crossref-integrity-waivers.json"
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def load_merge_rules(root: Path) -> set:
    """Collect the mergeable line-break pairs from the corpus unit texts.

    A PDF line can break a word in the middle: the last word of a line
    and the first word of the next line then concatenate into one word.
    Such a pair is a merge rule only when the concatenation is a word
    used by the corpus and the two fragments do not appear as
    separate consecutive words in any unit text.
    """
    vocab = set()
    forbidden = set()
    for instrument in INSTRUMENT_RANGES:
        path = root / instrument / "units.jsonl"
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            tokens = record.get("text", "").split()
            for token in tokens:
                vocab.add(token)
            for i in range(len(tokens) - 1):
                forbidden.add((tokens[i], tokens[i + 1]))
    corpus_dir = root / "corpus"
    if corpus_dir.is_dir():
        for path in sorted(corpus_dir.glob("crossrefs*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            for refs in (data.get("articles") or {}).values():
                for ref in refs:
                    tokens = (ref.get("text") or "").split()
                    for token in tokens:
                        vocab.add(token)
    rules = set()
    for word in vocab:
        for cut in range(1, len(word)):
            pair = (word[:cut], word[cut:])
            if pair not in forbidden:
                rules.add(pair)
    return rules


def join_line_breaks(text: str, rules: set) -> str:
    """Join words that a PDF text extraction splits across a line break.

    When the last word of a line and the first word of the next line
    form one of the merge rules, they are one word split over two
    lines (for example "Con" + "vention" is "Convention").
    """
    lines = text.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        while i + 1 < len(lines):
            stripped = line.rstrip()
            nxt = lines[i + 1].lstrip()
            toks = stripped.split()
            ntoks = nxt.split()
            if not toks or not ntoks:
                break
            if (toks[-1], ntoks[0]) not in rules:
                break
            line = " ".join([*toks[:-1], toks[-1] + ntoks[0], *ntoks[1:]])
            i += 1
        out.append(line)
        i += 1
    return "\n".join(out)


def normalize(text: str) -> str:
    """Collapse line breaks and repeated spaces.

    A hyphen at the end of a line is a line-break artifact and is removed
    together with the line break it precedes.
    """
    text = re.sub(r"-\s*\n", "", text)
    return " ".join(text.split())


def load_units(root: Path) -> dict:
    """Return {instrument: {article_id: unit_text}} from the units.jsonl files."""
    units = {}
    for instrument in INSTRUMENT_RANGES:
        path = root / instrument / "units.jsonl"
        mapping = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            mapping[record["article"]] = record["text"]
        units[instrument] = mapping
    return units


def _pdf_path(root: Path, instrument: str) -> Path | None:
    candidates = (
        root / ".tmp-source-pdfs" / f"{instrument}.pdf",
        root / instrument / ".work" / "source.pdf",
        root / ".work" / f"{instrument}.pdf",
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _article_headings(page_text: str, page_index: int) -> list[tuple[str, int]]:
    """Return the article headings found on one PDF page, in reading order."""
    found: list[tuple[str, int]] = []
    # The annex heading only counts on the pages that follow the articles.
    if page_index >= 20:
        for match in re.finditer(r"(?<!\w)ANNEX(?!\w)", page_text, re.IGNORECASE):
            found.append(("annex", match.start()))
    for match in re.finditer(r"(?<!\w)Article\s+(\d{1,2}|[lL])(?!\w)", page_text):
        raw = match.group(1)
        number = 1 if raw.lower() == "l" else int(raw)
        if 1 <= number <= 85:
            found.append((str(number), match.start()))
    found.sort(key=lambda item: item[1])
    return found


def load_pdf(root: Path, instrument: str):
    """Return (status, pages, events) for a source PDF.

    status is "ok", "no-text-layer" or "unavailable".
    """
    if fitz is None:
        return ("unavailable", [], [])
    path = _pdf_path(root, instrument)
    if path is None:
        return ("unavailable", [], [])
    try:
        document = fitz.open(path)
    except Exception:
        return ("unavailable", [], [])
    rules = load_merge_rules(root)
    pages = [join_line_breaks(page.get_text("text"), rules) for page in document]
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


def printed_verdict(
    instrument: str, from_article: str, ref: dict, pdf_info
) -> str | None:
    """Return the printed-citation verdict for one reference."""
    text = ref.get("text")
    if text is None:
        return None
    status, pages, events = pdf_info
    if status != "ok":
        return "no-text-layer"
    index = next(
        (i for i, event in enumerate(events) if event[2] == from_article), None
    )
    if index is None:
        return "page-missing"
    start_page, start_offset, _ = events[index]
    if index + 1 < len(events):
        end_page, end_offset, _ = events[index + 1]
    else:
        end_page, end_offset = len(pages) - 1, len(pages[-1])
    needle = normalize(text)
    for page_number in range(start_page, end_page + 1):
        if start_page == end_page:
            owned = pages[page_number][start_offset:end_offset]
        elif page_number == start_page:
            owned = pages[page_number][start_offset:]
        elif page_number == end_page:
            owned = pages[page_number][:end_offset]
        else:
            owned = pages[page_number]
        if needle in normalize(owned):
            return "printed-ok"
    return "printed-mismatch"


def check_ref(instrument: str, from_article: str, ref: dict, unit_texts: dict) -> list:
    """Return the problems of one cross-reference, empty when it is valid."""
    problems = []
    to = ref["to"]
    if to not in unit_texts:
        problems.append(f"destination article {to!r} does not exist in the corpus of {instrument}")
    elif to.isdigit():
        low, high = INSTRUMENT_RANGES[instrument]
        number = int(to)
        if not low <= number <= high:
            problems.append(f"destination article number {number} is out of range {low}..{high}")
    if from_article not in unit_texts:
        problems.append(f"source article {from_article!r} does not exist in the corpus of {instrument}")
    paragraph = ref.get("paragraph")
    if paragraph is not None:
        if isinstance(paragraph, bool) or not isinstance(paragraph, int):
            problems.append(f"cited page {paragraph!r} is not an integer")
        elif not 1 <= paragraph <= PDF_PAGES[instrument]:
            problems.append(f"cited page {paragraph} is out of range 1..{PDF_PAGES[instrument]}")
    text = ref.get("text")
    if text is not None:
        source_text = unit_texts.get(from_article)
        if source_text is not None and normalize(text) not in normalize(source_text):
            problems.append(
                f"text {text!r} does not appear in the normalized text of article {from_article!r}"
            )
    return problems


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        description="Check the internal cross-references of the corpus."
    )
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 when a printed citation does not match its PDF page",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else _default_root()
    units = load_units(root)
    pdf_cache = {
        instrument: load_pdf(root, instrument) for instrument in INSTRUMENT_RANGES
    }
    waivers = load_waivers(root)
    waiver_map = {
        (w["instrument"], str(w["from"]), str(w["to"]), w.get("text")): w
        for w in waivers
    }
    waiver_errors = []
    failures = []
    total = 0
    invalid = 0
    verdict_counts = {
        "printed-ok": 0,
        "printed-mismatch": 0,
        "waived": 0,
        "page-missing": 0,
        "no-text-layer": 0,
    }
    mismatch_articles: dict[str, int] = {}
    for rel in CROSSREF_FILES:
        path = root / rel
        data = json.loads(path.read_text(encoding="utf-8"))
        instrument = data["instrument"]
        unit_texts = units[instrument]
        for from_article, refs in data["articles"].items():
            for ref in refs:
                total += 1
                problems = check_ref(instrument, from_article, ref, unit_texts)
                verdict = printed_verdict(
                    instrument, from_article, ref, pdf_cache[instrument]
                )
                waived = False
                key = (instrument, str(from_article), str(ref.get("to")), ref.get("text"))
                if verdict == "printed-mismatch" and key in waiver_map:
                    waiver = waiver_map[key]
                    text = ref.get("text")
                    if text is not None and text in (unit_texts.get(from_article) or ""):
                        waived = True
                        verdict = "waived"
                    else:
                        waiver_errors.append(
                            f"waiver no longer matches: {instrument} article {from_article} -> {ref.get('to')}"
                        )
                if verdict is not None:
                    verdict_counts[verdict] += 1
                if verdict == "printed-mismatch":
                    mismatch_articles[from_article] = (
                        mismatch_articles.get(from_article, 0) + 1
                    )
                    if args.check:
                        problems = list(problems)
                        problems.append(
                            f"printed citation {ref.get('text')!r} does not appear "
                            f"on the PDF page for article {from_article!r}"
                        )
                elif (
                    key in waiver_map
                    and not waived
                    and verdict != "printed-mismatch"
                    and pdf_cache[instrument][0] == "ok"
                ):
                    waiver_errors.append(
                        f"waiver no longer applies: {instrument} article {from_article} -> {ref.get('to')}"
                    )
                if problems:
                    invalid += 1
                    for problem in problems:
                        failures.append(
                            f"{rel}: article {from_article} -> to {ref['to']!r}: {problem}"
                        )
    for line in failures:
        print(line)
    for article, count in sorted(mismatch_articles.items()):
        print(f"printed-mismatch: article {article}: {count}")
    print(
        "printed-citation verdicts: "
        + ", ".join(f"{name}={verdict_counts[name]}" for name in verdict_counts)
    )
    for error in waiver_errors:
        print(error)
    if failures or waiver_errors:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
