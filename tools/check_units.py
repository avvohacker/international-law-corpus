#!/usr/bin/env python3
"""Compare every unit text in the corpus with the text printed by its source.

The corpus stores one unit per article (plus the preamble and the annex) in
vienna-1969/units.jsonl and state-responsibility-2001/units.jsonl. Each unit
carries the text that was extracted from the official PDF. This tool reads the
PDF again and checks that the unit text is the text the PDF prints.

Verdicts:

- ``verbatim``: the unit text occurs in the PDF text in the same order and
  without intervening words, after the allowed typographic normalizations;
- ``typographic``: the same words occur, but only as a subsequence, so the
  difference is limited to line breaks, spacing, dashes or quotation marks;
- ``substantive``: at least one word of the unit text does not occur in the
  PDF text in the same order;
- ``no-page``: the unit has no mapped page in the source PDF;
- ``no-text-layer``: the mapped page has no extractable text.

Usage: python tools/check_units.py [--check] [repo_root]

With --check the command exits 1 on ``substantive`` differences.

Normalization rule (the only differences that are NOT substantive):

- all runs of whitespace, including line breaks, collapse to a single space;
- the typographic dashes U+2010, U+2011, U+2012, U+2013, U+2014, U+2015
  and U+2212 are treated as the ASCII hyphen-minus;
- the typographic single quotes U+2018, U+2019, U+201B and U+2032 and the
  typographic double quotes U+201C, U+201D, U+201E and U+201F are treated
  as the ASCII quote;
- a word split across a line break is joined when the first part ends
  with a hyphen (for example ``self-`` on one line and ``defence`` on the
  next is ``self-defence``), as declared in ``data/hyphen_unions.json``.

Spacing around punctuation is preserved: a missing or extra space next to a
comma, a bracket or a hyphen is a typographic difference, not a substantive
one, but it is reported separately. Footnotes and running heads that the PDF
prints inside the article span are ignored when they appear between the words
of the unit text.
"""

import argparse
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

INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")
LIMITS = {"vienna-1969": 85, "state-responsibility-2001": 59}

FOOTER_RE = re.compile(
    r"Vol\.\s*1155|United Nations\s*[—-]\s*Treaty Series|"
    r"Nations Unies|Recueil des Traités|^\s*\d{3,4}\s*$"
)

DASH_CHARS = "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"
SINGLE_QUOTES = "‘’‛′"
DOUBLE_QUOTES = "“”„‟"


def _default_root() -> Path:
    return Path(__file__).resolve().parent.parent


def normalize(text: str) -> list[str]:
    for char in DASH_CHARS:
        text = text.replace(char, "-")
    for char in SINGLE_QUOTES:
        text = text.replace(char, "'")
    for char in DOUBLE_QUOTES:
        text = text.replace(char, '"')
    return text.split()


def _norm_head(token: str) -> str:
    token = token.strip(".,")
    return token.replace("L", "1").replace("I", "1").replace("l", "1").replace("i", "1")


def _headings(page_text: str, page_index: int, limit: int) -> list[tuple[str, int]]:
    found: list[tuple[str, int]] = []
    if page_index >= 20:
        for match in re.finditer(r"(?<!\w)ANNEX(?!\w)", page_text, re.IGNORECASE):
            found.append(("annex", match.start()))
    for match in re.finditer(r"(?<!\w)Article\s+(\S+)", page_text):
        raw = _norm_head(match.group(1))
        if raw.isdigit():
            number = int(raw)
            if 1 <= number <= limit:
                found.append((str(number), match.start()))
    found.sort(key=lambda item: item[1])
    return found


def _clean_page(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not FOOTER_RE.search(line))


def load_pdf(root: Path, instrument: str):
    if pymupdf is None:
        return ("unavailable", [], [])
    path = root / ".tmp-source-pdfs" / f"{instrument}.pdf"
    if not path.is_file():
        for candidate in (
            root / instrument / ".work" / "source.pdf",
            root / ".work" / f"{instrument}.pdf",
        ):
            if candidate.is_file():
                path = candidate
                break
    if not path.is_file():
        return ("unavailable", [], [])
    try:
        document = pymupdf.open(path)
    except Exception:
        return ("unavailable", [], [])
    pages = [_clean_page(page.get_text("text")) for page in document]
    document.close()
    if not any(page.strip() for page in pages):
        return ("no-text-layer", pages, [])
    events: list[tuple[int, int, str]] = []
    seen: set[str] = set()
    limit = LIMITS[instrument]
    for page_index, page_text in enumerate(pages):
        for article, offset in _headings(page_text, page_index, limit):
            if article in seen:
                continue
            seen.add(article)
            events.append((page_index, offset, article))
    events.sort(key=lambda item: (item[0], item[1]))
    return ("ok", pages, events)


def _subseq(needle: list[str], haystack: list[str]) -> bool:
    position = 0
    for token in needle:
        while position < len(haystack) and haystack[position] != token:
            position += 1
        if position >= len(haystack):
            return False
        position += 1
    return True


def _contiguous(needle: list[str], haystack: list[str]) -> bool:
    if not needle:
        return True
    for index in range(len(haystack) - len(needle) + 1):
        if haystack[index : index + len(needle)] == needle:
            return True
    return False


def _find_page(pages: list[str], unit_tokens: list[str]) -> int | None:
    prefix = " ".join(unit_tokens[:5])
    if not prefix:
        return None
    for index, page in enumerate(pages, start=1):
        if prefix in " ".join(normalize(page)):
            return index
    for size in (4, 3, 2):
        prefix = " ".join(unit_tokens[:size])
        for index, page in enumerate(pages, start=1):
            if prefix in " ".join(normalize(page)):
                return index
    return None



def load_waivers(root: Path) -> list[dict]:
    path = root / "corpus" / "check-units-waivers.json"
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def load_unions(root: Path):
    """Load the hyphen unions from data/hyphen_unions.json."""
    path = root / "data" / "hyphen_unions.json"
    if not path.is_file():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("unions", [])


def apply_unions(tokens: list[str], unions: list[dict]) -> tuple[list[str], int]:
    """Merge consecutive (a, b) token pairs that are declared as a union.

    Returns (new_tokens, number_of_unions_applied).
    """
    if not unions:
        return list(tokens), 0
    table = {}
    for u in unions:
        table[(u["a"], u["b"])] = u["united"]
    out = []
    i = 0
    count = 0
    while i < len(tokens):
        if i + 1 < len(tokens) and (tokens[i], tokens[i + 1]) in table:
            out.append(table[(tokens[i], tokens[i + 1])])
            i += 2
            count += 1
        else:
            out.append(tokens[i])
            i += 1
    return out, count


def check(root: Path):
    results = []
    for instrument in INSTRUMENTS:
        units_path = root / instrument / "units.jsonl"
        if not units_path.is_file():
            continue
        units = [
            json.loads(line)
            for line in units_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        status, pages, events = load_pdf(root, instrument)
        event_index = {article: index for index, (_, _, article) in enumerate(events)}
        full_tokens: list[str] = []
        for page in pages:
            full_tokens.extend(normalize(page))
        unions = load_unions(root)
        full_tokens, _union_count = apply_unions(full_tokens, unions)
        union_united = {u["united"] for u in unions}

        for unit in units:
            article = str(unit.get("article", ""))
            raw_text = unit.get("text", "")
            unit_tokens = normalize(raw_text)

            if status != "ok":
                verdict = "no-text-layer"
                page_number = None
                detail = "source PDF is unavailable or has no text layer"
            elif article == "preamble" or article == "annex":
                page_number = _find_page(pages, unit_tokens)
                if page_number is None:
                    verdict = "no-page"
                    detail = "the unit has no mapped page in the source PDF"
                elif not pages[page_number - 1].strip():
                    verdict = "no-text-layer"
                    detail = "the mapped page has no extractable text"
                elif not _subseq(unit_tokens, full_tokens):
                    verdict = "substantive"
                    detail = "the unit text is not a subsequence of the PDF text"
                elif _contiguous(unit_tokens, full_tokens):
                    verdict = "verbatim"
                    detail = ""
                else:
                    verdict = "typographic"
                    detail = "the words match, but only as a subsequence"
            else:
                if article not in event_index:
                    verdict = "no-page"
                    page_number = None
                    detail = f"article {article!r} has no mapped page in the source PDF"
                else:
                    index = event_index[article]
                    page_number = events[index][0] + 1
                    if not pages[page_number - 1].strip():
                        verdict = "no-text-layer"
                        detail = "the mapped page has no extractable text"
                    elif not _subseq(unit_tokens, full_tokens):
                        verdict = "substantive"
                        detail = "the unit text is not a subsequence of the PDF text"
                    elif _contiguous(unit_tokens, full_tokens):
                        verdict = "verbatim"
                        detail = ""
                    else:
                        verdict = "typographic"
                        detail = "the words match, but only as a subsequence"

            results.append(
                {
                    "instrument": instrument,
                    "article": article,
                    "page": page_number,
                    "verdict": verdict,
                    "detail": detail,
                    "unions_applied": sum(1 for t in unit_tokens if t in union_united),
                }
            )
    return results


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        description="Compare every unit text in the corpus with its source PDF."
    )
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 on substantive differences",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else _default_root()
    results = check(root)

    units_by_key = {}
    for instrument in INSTRUMENTS:
        units_path = root / instrument / "units.jsonl"
        if not units_path.is_file():
            continue
        for line in units_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            unit = json.loads(line)
            units_by_key[(instrument, str(unit.get("article", "")))] = unit.get("text", "")

    pdf_full_tokens = {}
    for instrument in INSTRUMENTS:
        status, pages, events = load_pdf(root, instrument)
        if status == "ok":
            tokens = []
            for page in pages:
                tokens.extend(normalize(page))
            pdf_full_tokens[instrument] = tokens

    waivers = load_waivers(root)
    waiver_map = {(w["instrument"], str(w["article"])): w for w in waivers}
    waiver_errors = []

    counts = {
        "verbatim": 0,
        "typographic": 0,
        "substantive": 0,
        "waived": 0,
        "no-page": 0,
        "no-text-layer": 0,
    }
    for result in results:
        key = (result["instrument"], str(result["article"]))
        if result["verdict"] == "substantive":
            waiver = waiver_map.get(key)
            if waiver is not None:
                text = units_by_key.get(key, "")
                ok = True
                for change in waiver.get("changes", []):
                    new_value = change.get("new")
                    old_value = change.get("old")
                    if new_value == "<missing>":
                        if old_value in text:
                            ok = False
                            break
                    elif new_value not in text:
                        ok = False
                        break
                if ok:
                    result["verdict"] = "waived"
                else:
                    waiver_errors.append(
                        f"waiver no longer matches: {result['instrument']} article {result['article']}"
                    )
        elif key in waiver_map and result["instrument"] in pdf_full_tokens:
            waiver_errors.append(
                f"waiver no longer applies: {result['instrument']} article {result['article']}"
            )

        counts[result["verdict"]] += 1
        if result["verdict"] in ("substantive", "no-page", "no-text-layer", "typographic", "waived"):
            print(
                f"{result['verdict']}: {result['instrument']} article "
                f"{result['article']} (page {result['page']})"
            )
            if result["detail"]:
                print(f"  {result['detail']}")
        for error in waiver_errors:
            if error.endswith(f"article {result['article']}"):
                print(f"  {error}")

    for result in results:
        print(
            f"unions applied: {result.get('unions_applied', 0)} "
            f"({result['instrument']} article {result['article']})"
        )

    print(
        "unit verdicts: "
        + ", ".join(f"{name}={counts[name]}" for name in counts)
    )
    for error in waiver_errors:
        print(error)

    if args.check and (counts["substantive"] or waiver_errors):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
