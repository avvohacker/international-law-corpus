#!/usr/bin/env python3
"""Check that citations with a sub-paragraph letter resolve on the site.

The tool reads the two unit corpora, finds every citation in the form
"article N, paragraph M (letter)" (or the equivalent parenthesised form),
and verifies, in order:

- the cited article exists in the corpus of the instrument;
- the cited paragraph exists in that article;
- the letter exists in that paragraph;
- the paragraph anchor is present in the generated site page.

Usage: python tools/check_citation_resolution.py [--check] [--json] [root]
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from build_site import split_paragraphs  # noqa: E402
from citations import _sentence  # noqa: E402

INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")

VERDICT_RESOLVED = "risolta"
VERDICT_ARTICLE = "articolo-inesistente"
VERDICT_PARAGRAPH = "paragrafo-inesistente"
VERDICT_LETTER = "lettera-inesistente"
VERDICT_ANCHOR = "ancora-mancante"

PATTERNS = (
    re.compile(r"(?i)\b(?:article|art\.?)\s*(\d{1,3})\s*\(\s*(\d{1,3})\s*\)\s*\(\s*([A-Za-z0-9])\s*\)"),
    re.compile(r"(?i)\b(?:article|art\.?)\s*(\d{1,3})[^.\n]{0,80}?\bparagraphs?\s+(\d{1,3})\s*\(\s*([A-Za-z0-9])\s*\)"),
    re.compile(r"(?i)\bparagraphs?\s+(\d{1,3})\s*\(\s*([A-Za-z0-9])\s*\)[^.\n]{0,80}?\bof\s+(?:the\s+)?(?:article|art\.?)\s*(\d{1,3})"),
)


def _default_root() -> Path:
    return REPO_ROOT


def _units(root: Path, instrument: str) -> list[dict]:
    path = root / instrument / "units.jsonl"
    if not path.is_file():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def _unit_map(root: Path, instrument: str) -> dict[str, str]:
    return {str(r.get("article")): r.get("text", "") for r in _units(root, instrument)}


def _infer_article(text: str, position: int, source: str) -> str | None:
    sentence = _sentence(text, position)
    matches = list(re.finditer(r"(?i)\barticle\s+(\d{1,3})\b", sentence))
    if matches:
        return matches[-1].group(1)
    return source


def _extract(root: Path) -> list[dict]:
    results = []
    for instrument in INSTRUMENTS:
        unit_texts = _unit_map(root, instrument)
        for record in _units(root, instrument):
            source = str(record.get("article", ""))
            text = record.get("text", "")
            matches = []
            for pattern in PATTERNS:
                for match in pattern.finditer(text):
                    if pattern is PATTERNS[0] or pattern is PATTERNS[1]:
                        article, paragraph, letter = match.group(1), match.group(2), match.group(3)
                    else:
                        paragraph, letter, article = match.group(1), match.group(2), match.group(3)
                    matches.append((match.start(), match.end(), article, paragraph, letter, match.group(0)))
            for match in re.finditer(r"(?i)\bparagraphs?\s+(\d{1,3})\s*\(\s*([A-Za-z0-9])\s*\)", text):
                if any(abs(match.start() - item[0]) < 2 for item in matches):
                    continue
                article = _infer_article(text, match.start(), source)
                if article is None:
                    continue
                matches.append((match.start(), match.end(), article, match.group(1), match.group(2), match.group(0)))
            # Remove matches contained in a longer match.
            filtered = []
            for item in matches:
                if any(
                    other is not item
                    and other[0] <= item[0]
                    and item[1] <= other[1]
                    and (other[0] < item[0] or item[1] < other[1])
                    for other in matches
                ):
                    continue
                filtered.append(item)
            seen = set()
            for start, end, article, paragraph, letter, citation in filtered:
                key = (start, article, paragraph, letter)
                if key in seen:
                    continue
                seen.add(key)
                results.append(
                    {
                        "instrument": instrument,
                        "source": source,
                        "article": article,
                        "paragraph": int(paragraph),
                        "letter": letter,
                        "citation": " ".join(citation.split()),
                        "location": f"{instrument}/units.jsonl (article {source})",
                    }
                )
    return results


def _verify(root: Path, item: dict) -> dict:
    instrument = item["instrument"]
    article = item["article"]
    paragraph = item["paragraph"]
    letter = item["letter"]
    unit_texts = _unit_map(root, instrument)
    result = dict(item)
    if article not in unit_texts:
        result["verdict"] = VERDICT_ARTICLE
        result["missing"] = f"article {article} is not in the corpus"
        return result
    paragraphs = split_paragraphs(unit_texts[article])
    if paragraph < 1 or paragraph > len(paragraphs):
        result["verdict"] = VERDICT_PARAGRAPH
        result["missing"] = (
            f"article {article} has {len(paragraphs)} paragraphs; "
            f"paragraph {paragraph} does not exist"
        )
        return result
    block = paragraphs[paragraph - 1]
    if re.search(r"\(\s*" + re.escape(letter) + r"\s*\)", block) is None:
        result["verdict"] = VERDICT_LETTER
        result["missing"] = (
            f"paragraph {paragraph} of article {article} has no sub-paragraph ({letter})"
        )
        return result
    page = root / "site" / instrument / f"article-{article}.html"
    html = page.read_text(encoding="utf-8") if page.is_file() else ""
    anchor = f'id="art-{article}-para-{paragraph}"'
    if anchor not in html:
        result["verdict"] = VERDICT_ANCHOR
        result["missing"] = f"anchor {anchor} is not present in {page}"
        return result
    result["verdict"] = VERDICT_RESOLVED
    result["missing"] = ""
    return result


def check(root: Path) -> list[dict]:
    return [_verify(root, item) for item in _extract(root)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check citation resolution to site anchors.")
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument("--check", action="store_true", help="exit 1 on any non-resolved citation")
    parser.add_argument("--json", action="store_true", help="print JSON")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else _default_root()
    results = check(root)
    from collections import Counter
    counts = Counter(r["verdict"] for r in results)
    summary = {
        "citations": len(results),
        "risolta": counts.get(VERDICT_RESOLVED, 0),
        "articolo-inesistente": counts.get(VERDICT_ARTICLE, 0),
        "paragrafo-inesistente": counts.get(VERDICT_PARAGRAPH, 0),
        "lettera-inesistente": counts.get(VERDICT_LETTER, 0),
        "ancora-mancante": counts.get(VERDICT_ANCHOR, 0),
    }
    if args.json:
        print(json.dumps({"summary": summary, "citations": results}, ensure_ascii=False, indent=2))
    else:
        for r in results:
            if r["verdict"] != VERDICT_RESOLVED:
                print(
                    f"{r['location']}  {r['verdict']}  {r['citation']}  "
                    f"-> {r['missing']}"
                )
        print(
            "citation resolution: " + ", ".join(f"{k}={v}" for k, v in summary.items())
        )
    if args.check and any(r["verdict"] != VERDICT_RESOLVED for r in results):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
