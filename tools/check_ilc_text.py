#!/usr/bin/env python3
"""Compare the Vienna Convention units with the ILC PDF text.

The comparison ignores line breaks, repeated spaces, page numbers and PDF
headings. After that, two normalized texts are either identical, differ only
in spacing, or differ in words. Word differences are printed with the word in
our unit, the word in the ILC text and the position.

Usage:
    python tools/check_ilc_text.py [--check] [repo_root]

With --check the command exits 1 when at least one unit has word differences.
"""

import argparse
import json
import re
import sys
import difflib
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

sys.path.insert(0, str(HERE))
from build_crossrefs import split_heading  # noqa: E402

SOURCE_NAME = "ilc-vienna-1969.txt"


def _source_path(root: Path) -> Path:
    primary = root / "corpus" / SOURCE_NAME
    if primary.is_file():
        return primary
    fallback = REPO_ROOT / "corpus" / SOURCE_NAME
    return fallback


def _load_source(root: Path) -> dict[str, str]:
    path = _source_path(root)
    text = path.read_text(encoding="utf-8")
    # remove page numbers and pdf headings
    lines = [ln for ln in text.splitlines() if not re.fullmatch(r"\s*\d+\s*", ln)]
    lines = [ln for ln in lines if "Vienna Convention on the Law of Treaties" not in ln]
    lines = [ln for ln in lines if "Copyright" not in ln]
    text = "\n".join(lines)

    result: dict[str, str] = {}
    # preamble: from "The States Parties" to "Article 1"
    pre_start = text.find("The States Parties")
    art1 = text.find("Article 1")
    if pre_start != -1 and art1 != -1:
        result["preamble"] = text[pre_start:art1]

    # articles
    parts = re.split(r"(?m)^Article\s+(\d+)\s*$", text)
    for index in range(1, len(parts), 2):
        number = parts[index]
        body = parts[index + 1]
        block_lines = body.splitlines()
        idx = 0
        while idx < len(block_lines) and block_lines[idx].strip() == "":
            idx += 1
        # drop the article title (one or more non-empty lines)
        while idx < len(block_lines) and block_lines[idx].strip() != "":
            idx += 1
        while idx < len(block_lines) and block_lines[idx].strip() == "":
            idx += 1
        body = "\n".join(block_lines[idx:])
        if number == "85":
            annex_pos = body.find("ANNEX")
            if annex_pos != -1:
                body = body[:annex_pos]
        result[number] = body

    # annex
    annex_pos = text.find("ANNEX")
    if annex_pos != -1:
        result["annex"] = text[annex_pos:]

    return result


def _read_units(root: Path) -> list[dict]:
    path = root / "vienna-1969" / "units.jsonl"
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()



def _fix_hyphens(text: str) -> str:
    return re.sub(r"(\w+)\s*-\s*\n\s*(\w+)", r"\1-\2", text)


def _fix_breaks(text: str, token_set: set[str]) -> str:
    text = _fix_hyphens(text)

    def merge(match: re.Match) -> str:
        merged = match.group(1) + match.group(2)
        if re.sub(r"[^\w-]", "", merged).lower() in token_set:
            return merged
        return match.group(0)

    return re.sub(r"(\w+)\s*\n\s*(\w+)", merge, text)

def _compare(ours_text: str, source_text: str) -> tuple[str, list[dict]]:
    ours_body = split_heading(ours_text)[1]
    source_fixed = _fix_hyphens(source_text)
    ours_prelim_tokens = _normalize(_fix_hyphens(ours_body)).split()
    source_prelim_tokens = _normalize(source_fixed).split()
    token_set = {re.sub(r"[^\w-]", "", token).lower() for token in (ours_prelim_tokens + source_prelim_tokens)}

    ours_fixed = _fix_breaks(ours_body, token_set)
    source_fixed = _fix_breaks(source_fixed, token_set)

    ours_norm = _normalize(ours_fixed)
    source_norm = _normalize(source_fixed)
    ours_tokens = ours_norm.split()
    source_tokens = source_norm.split()

    if ours_norm == source_norm:
        return "identico", []
    if ours_tokens == source_tokens:
        return "differenze di soli spazi", []

    differences: list[dict] = []
    matcher = difflib.SequenceMatcher(a=ours_tokens, b=source_tokens)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        left = ours_tokens[i1:i2]
        right = source_tokens[j1:j2]
        count = max(len(left), len(right))
        for offset in range(count):
            differences.append(
                {
                    "position": i1 + offset + 1,
                    "ours": left[offset] if offset < len(left) else "<missing>",
                    "source": right[offset] if offset < len(right) else "<missing>",
                }
            )
    return "differenze di parole", differences


def check(root: Path) -> list[dict]:
    source = _load_source(root)
    results = []
    for record in _read_units(root):
        article = str(record.get("article", ""))
        if article not in source:
            results.append(
                {
                    "article": article,
                    "verdict": "differenze di parole",
                    "differences": [
                        {
                            "position": 0,
                            "ours": "<missing source>",
                            "source": "<missing source>",
                        }
                    ],
                }
            )
            continue
        verdict, differences = _compare(record.get("text", ""), source[article])
        results.append(
            {
                "article": article,
                "verdict": verdict,
                "differences": differences,
            }
        )
    return results


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Compare Vienna units with the ILC PDF text.")
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument("--check", action="store_true", help="exit 1 on word differences")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    results = check(root)

    counts = {"identico": 0, "differenze di soli spazi": 0, "differenze di parole": 0}
    for result in results:
        counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1
        print(f"{result['verdict']}: article {result['article']}")
        for difference in result["differences"]:
            print(
                "  pos {}: ours={!r} source={!r}".format(
                    difference["position"],
                    difference["ours"],
                    difference["source"],
                )
            )

    print(
        "units: total={}, identico={}, spazi={}, parole={}".format(
            len(results),
            counts["identico"],
            counts["differenze di soli spazi"],
            counts["differenze di parole"],
        )
    )

    if args.check and counts["differenze di parole"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
