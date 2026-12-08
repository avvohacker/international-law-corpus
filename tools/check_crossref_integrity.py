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
  in the source article).

Usage: python tools/check_crossref_integrity.py [repo_root]

The default root is the repository that contains this script.
"""

import json
import sys
from pathlib import Path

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


def normalize(text: str) -> str:
    """Collapse line breaks and repeated spaces."""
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
    root = Path(argv[1]).resolve() if len(argv) > 1 else _default_root()
    units = load_units(root)
    failures = []
    total = 0
    invalid = 0
    for rel in CROSSREF_FILES:
        path = root / rel
        data = json.loads(path.read_text(encoding="utf-8"))
        instrument = data["instrument"]
        unit_texts = units[instrument]
        for from_article, refs in data["articles"].items():
            for ref in refs:
                total += 1
                problems = check_ref(instrument, from_article, ref, unit_texts)
                if problems:
                    invalid += 1
                    for problem in problems:
                        failures.append(f"{rel}: article {from_article} -> to {ref['to']!r}: {problem}")
    for line in failures:
        print(line)
    if failures:
        print(f"check_crossref_integrity: {invalid} of {total} cross-references are invalid")
        return 1
    print(f"check_crossref_integrity: all {total} cross-references are valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
