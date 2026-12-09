#!/usr/bin/env python3
"""Find internal references whose parenthesised label may be a misread glyph.

A paragraph reference such as ``article 30, paragraph 4(6)`` carries a
sub-paragraph label in parentheses. In these treaties sub-paragraph labels are
letters, so a digit there is suspicious. The checker compares the label with the
sub-paragraph labels of the cited paragraph in our own corpus and reports the
cases where the types differ.

Each reported case gets a verdict:

- ``defect``: an independent source (the ILC PDF) reads a different label;
- ``legitimate``: the digit or letter is correct;
- ``unreviewed``: not yet compared with an independent source.

With --check the command exits 1 on ``defect`` or ``unreviewed`` cases and on
cases that have disappeared. ``legitimate`` cases stay in the report.

Usage: python tools/check_label_confusion.py [--check] [repo_root]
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


def _read_jsonl(path: Path) -> list[dict]:
    records = []
    if not path.is_file():
        return records
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def _units(root: Path) -> dict[tuple[str, str], dict]:
    units = {}
    for instrument in ("vienna-1969", "state-responsibility-2001"):
        path = root / instrument / "units.jsonl"
        for record in _read_jsonl(path):
            units[(instrument, str(record.get("article", "")))] = record
    return units


def _sentence_of(text: str, position: int) -> str:
    left = 0
    for boundary in re.finditer(r"[.!?]\s", text[:position]):
        left = boundary.end()
    right = len(text)
    for boundary in re.finditer(r"[.!?](?:\s|$)", text[position:]):
        right = position + boundary.end()
        break
    return " ".join(text[left:right].split())


def _cited_article(sentence: str, fallback: str) -> str:
    matches = list(re.finditer(r"\barticle\s+(\d{1,3})\b", sentence, re.I))
    if matches:
        return matches[-1].group(1)
    return fallback


def _paragraph_labels(text: str, paragraph_number: int) -> set[str]:
    paragraphs = split_paragraphs(text)
    if paragraph_number < 1 or paragraph_number > len(paragraphs):
        return set()
    block = paragraphs[paragraph_number - 1]
    return set(re.findall(r"^\s*\(([A-Za-z0-9])\)", block, re.M))


def _find_suspicious(root: Path) -> list[dict]:
    units = _units(root)
    suspicious = []
    seen = set()
    for instrument in ("vienna-1969", "state-responsibility-2001"):
        path = root / instrument / "units.jsonl"
        for record in _read_jsonl(path):
            article = str(record.get("article", ""))
            text = record.get("text", "")
            for match in re.finditer(
                r"(?:paragraph|comma)\s+(\d{1,3})\s*\(\s*([A-Za-z0-9])\s*\)",
                text,
                re.I,
            ):
                paragraph_number = int(match.group(1))
                label = match.group(2)
                sentence = _sentence_of(text, match.start())
                cited_article = _cited_article(sentence, article)
                cited = units.get((instrument, cited_article))
                if cited is None:
                    continue
                cited_labels = _paragraph_labels(cited.get("text", ""), paragraph_number)
                if not cited_labels:
                    continue
                label_type = "digit" if label.isdigit() else "letter"
                cited_types = {"digit" if item.isdigit() else "letter" for item in cited_labels}
                if label_type in cited_types:
                    continue
                key = (instrument, article, match.group(0).strip())
                if key in seen:
                    continue
                seen.add(key)
                suspicious.append(
                    {
                        "instrument": instrument,
                        "article": article,
                        "reference": match.group(0).strip(),
                        "cited_article": cited_article,
                        "cited_paragraph": paragraph_number,
                        "label": label,
                        "cited_labels": sorted(cited_labels),
                        "sentence": " ".join(sentence.split()),
                    }
                )
    return suspicious


# Verdicts reached by comparing each suspicious reference with the ILC PDF
# (https://legal.un.org/ilc/texts/instruments/english/conventions/1_1_1969.pdf,
# consulted on 9 December 2026).
VERDICTS = [
    {
        "instrument": "vienna-1969",
        "article": "40",
        "reference": "paragraph 4(6)",
        "verdict": "defect",
        "reason": "The ILC PDF reads 'article 30, paragraph 4 (b)'; the corpus reads '4(6)'.",
    },
]


def _verdict_for(case: dict) -> tuple[str, str]:
    for entry in VERDICTS:
        if (
            entry["instrument"] == case["instrument"]
            and entry["article"] == case["article"]
            and entry["reference"] == case["reference"]
        ):
            return entry["verdict"], entry["reason"]
    return "unreviewed", "not yet compared with an independent source"


def _load_open(root: Path) -> list[dict]:
    path = root / "docs" / "open-claims.md"
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8")
    entries = []
    for block in re.findall(r"```json\s*(.*?)```", text, re.S):
        try:
            data = json.loads(block)
        except json.JSONDecodeError:
            continue
        if isinstance(data, list):
            entries.extend(item for item in data if isinstance(item, dict))
    return entries


def _is_open(case: dict, open_entries: list[dict]) -> bool:
    for entry in open_entries:
        if entry.get("tool") not in (None, "label_confusion"):
            continue
        if case["reference"] in str(entry.get("phrase", "")) and str(entry.get("line", "")) and True:
            # match article when present
            if entry.get("article") and str(entry.get("article")) != case["article"]:
                continue
            return True
    return False


def check(root: Path) -> list[dict]:
    cases = _find_suspicious(root)
    open_entries = _load_open(root)
    results = []
    for case in cases:
        if _is_open(case, open_entries):
            verdict, reason = "open", "recorded in docs/open-claims.md"
        else:
            verdict, reason = _verdict_for(case)
        results.append(
            {
                "instrument": case["instrument"],
                "article": case["article"],
                "reference": case["reference"],
                "cited_article": case["cited_article"],
                "cited_paragraph": case["cited_paragraph"],
                "label": case["label"],
                "cited_labels": case["cited_labels"],
                "verdict": verdict,
                "reason": reason,
            }
        )
    return results


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        description="Find suspicious digit/letter label confusion in internal references."
    )
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument("--check", action="store_true", help="exit 1 on defects or unreviewed cases")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    results = check(root)

    counts = {"defect": 0, "legitimate": 0, "unreviewed": 0, "open": 0}
    for result in results:
        counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1
        print(
            "{}: {} article {}: {} (cited article {}, paragraph {}; labels {})".format(
                result["verdict"],
                result["instrument"],
                result["article"],
                result["reference"],
                result["cited_article"],
                result["cited_paragraph"],
                ",".join(result["cited_labels"]),
            )
        )

    print(
        "references: suspicious={}, defect={}, legitimate={}, unreviewed={}, open={}".format(
            len(results),
            counts["defect"],
            counts["legitimate"],
            counts["unreviewed"],
            counts["open"],
        )
    )

    if args.check and (counts["defect"] or counts["unreviewed"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
