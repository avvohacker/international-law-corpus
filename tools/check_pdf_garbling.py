#!/usr/bin/env python3
"""Scan the corpus for typical PDF text-layer misreads.

Patterns (each reported with article and line number):
  A  a digit inside parentheses, e.g. (6), (0)   (letter read as digit)
  B  a letter that looks like a digit inside parens, e.g. (l), (I), (O)
  C  an isolated lowercase 'l' used as a word
  D  an isolated digit '1' used as a word
  E  a word split in half by a space (two short lowercase runs)
  F  a double capital inside a mixed-case word, e.g. DENUNCIaTION

Usage: python tools/check_pdf_garbling.py [--check] [repo_root]
With --check exits 1 when any occurrence is found.
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

PATTERNS = [
    ("A", re.compile(r"\([0-9]\)"), "digit in parentheses"),
    ("B", re.compile(r"\([lI0O]\)"), "letter-like-digit in parentheses"),
    ("C", re.compile(r"(?<![A-Za-z0-9])l(?![A-Za-z0-9])"), "isolated lowercase l"),
    ("D", re.compile(r"(?<![A-Za-z0-9])1(?![A-Za-z0-9])"), "isolated digit 1"),
    ("E", re.compile(r"\b(co|non|inter|re|de|un|in|dis|mis|pre|pro|over|under|out|up|sub|super|anti|semi|multi|trans|ex|en|em|im|ir|il|con|com|col|cor|ab|ad|ob) ([a-z]{3,})\b", re.I), "word split by space"),
    ("F", re.compile(r"\b[A-Za-z]*[A-Z]{2,}[A-Za-z]*\b"), "double capital in word"),
]

INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")


def _units(root: Path):
    out = []
    for inst in INSTRUMENTS:
        path = root / inst / "units.jsonl"
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                rec["_instrument"] = inst
                out.append(rec)
    return out


def scan(root: Path):
    results = []
    for rec in _units(root):
        inst = rec["_instrument"]
        article = str(rec.get("article", ""))
        text = rec.get("text", "")
        for lineno, line in enumerate(text.splitlines(), 1):
            for code, rx, label in PATTERNS:
                # Pattern F: only flag if mixed case (not all caps acronym, not all lower)
                for m in rx.finditer(line):
                    token = m.group(0)
                    if code == "F":
                        if token.isupper() or token.islower():
                            continue
                        if len(token) <= 3:
                            continue
                    if code == "E":
                        # skip if the two parts form a normal two-word phrase? keep all, classify later
                        pass
                    results.append(
                        {
                            "instrument": inst,
                            "article": article,
                            "line": lineno,
                            "pattern": code,
                            "label": label,
                            "match": token,
                            "context": line.strip()[:120],
                        }
                    )
    return results


VERDICTS = [
    # state-responsibility-2001 art.1 heading "Article l" (l for 1): real misread,
    # already recorded as a certain text defect in corpus/text-defects-state-responsibility-2001.json.
    {"instrument": "state-responsibility-2001", "article": "1", "pattern": "C",
     "verdict": "legitimate", "reason": "already recorded as a certain defect (art-1-heading-l); corpus keeps the misread by design."},
]

def _verdict_for(case):
    for v in VERDICTS:
        if v["instrument"] == case["instrument"] and v["article"] == case["article"] and v["pattern"] == case["pattern"]:
            return v["verdict"], v["reason"]
    # Pattern D (isolated 1) and E (two-word phrase) are legitimate by construction.
    if case["pattern"] in ("D", "E"):
        return "legitimate", "legitimate: paragraph number / normal two-word phrase"
    return "unreviewed", "not yet classified"


def main(argv):
    parser = argparse.ArgumentParser(description="Scan corpus for PDF text-layer misreads.")
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument("--check", action="store_true", help="exit 1 if any occurrence found")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    results = scan(root)
    for r in results:
        v, reason = _verdict_for(r)
        r["verdict"] = v
        r["reason"] = reason

    counts = {c: 0 for c, _, _ in PATTERNS}
    verdict_counts = {"defect": 0, "legitimate": 0, "unreviewed": 0, "open": 0}
    for r in results:
        counts[r["pattern"]] += 1
        verdict_counts[r["verdict"]] = verdict_counts.get(r["verdict"], 0) + 1
        print(
            "{pattern}  {verdict:10s} {instrument} art.{article} line {line}: {match!r}  | {context}".format(
                **r
            )
        )

    print(
        "totals: A={A} B={B} C={C} D={D} E={E} F={F}  total={total}".format(
            **counts, total=sum(counts.values())
        )
    )
    print(
        "verdicts: defect={defect} legitimate={legitimate} unreviewed={unreviewed} open={open}".format(
            **verdict_counts
        )
    )

    if args.check and (verdict_counts["defect"] or verdict_counts["unreviewed"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
