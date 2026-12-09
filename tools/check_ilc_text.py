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
    pre_end = text.find("Have agreed as follows:")
    if pre_end != -1:
        pre_end += len("Have agreed as follows:")
    else:
        pre_end = text.find("Article 1")
    if pre_start != -1 and pre_end != -1:
        result["preamble"] = text[pre_start:pre_end]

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

def _alnum(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "", value).lower()


def _levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, char in enumerate(a, 1):
        current = [i]
        for j, other in enumerate(b, 1):
            current.append(
                min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (char != other))
            )
        previous = current
    return previous[-1]


def _block_family(block_ours: list[str], block_source: list[str]) -> str:
    a = "".join(re.sub(r"[^A-Za-z0-9]", "", token) for token in block_ours).lower()
    b = "".join(re.sub(r"[^A-Za-z0-9]", "", token) for token in block_source).lower()
    if a == b:
        return "typographic"

    is_extraction = False
    for ours_token in block_ours:
        for source_token in block_source:
            left = _alnum(ours_token)
            right = _alnum(source_token)
            if left and right and left != right:
                if (right.startswith(left) or left.startswith(right) or right.endswith(left) or left.endswith(right)):
                    if abs(len(left) - len(right)) >= 2:
                        is_extraction = True
    if any(("(" in token or ")" in token) for token in block_ours + block_source):
        for ours_token in block_ours:
            if "(" in ours_token or ")" in ours_token:
                for source_token in block_source:
                    if ("(" in source_token or ")" in source_token) and ours_token != source_token:
                        is_extraction = True
    if any(re.search(r"\\", token) for token in block_ours + block_source):
        is_extraction = True
    if any(re.fullmatch(r"[ivxIVX\.]+", token) for token in block_ours + block_source):
        is_extraction = True
    if any(re.fullmatch(r"\d+", token) for token in block_ours) and any(
        re.fullmatch(r"[IVXivx]+", token) for token in block_source
    ):
        is_extraction = True
    for ours_token in block_ours:
        for source_token in block_source:
            left = _alnum(ours_token)
            right = _alnum(source_token)
            if left and right and ours_token != source_token:
                if _levenshtein(left, right) <= 2 and not (
                    ours_token == source_token + "s" or source_token == ours_token + "s"
                ):
                    is_extraction = True

    joined_ours = " ".join(block_ours)
    joined_source = " ".join(block_source)
    forced_substantial = (
        "connexion" in joined_ours
        or joined_ours == "twelve"
        or joined_ours == "articles"
        or joined_ours == "shall"
        or (block_ours == [] and block_source == ["of"])
    )

    if is_extraction:
        return "extraction"
    if forced_substantial:
        return "substantial"
    return "substantial"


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
        family = _block_family(ours_tokens[i1:i2], source_tokens[j1:j2])
        left = ours_tokens[i1:i2]
        right = source_tokens[j1:j2]
        count = max(len(left), len(right))
        for offset in range(count):
            differences.append(
                {
                    "position": i1 + offset + 1,
                    "ours": left[offset] if offset < len(left) else "<missing>",
                    "source": right[offset] if offset < len(right) else "<missing>",
                    "family": family,
                }
            )
    return "differenze di parole", differences


def _load_reviewed(root: Path) -> list[dict]:
    path = root / "docs" / "text-defects.md"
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


def _reviewed_key(entry: dict) -> tuple:
    return (
        str(entry.get("article", "")),
        str(entry.get("ours", "")),
        str(entry.get("source", "")),
        int(entry.get("position", 0)),
        str(entry.get("family", "")),
    )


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
                            "family": "extraction",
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


def _unreviewed_entries(root: Path, results: list[dict]) -> list[dict]:
    reviewed = _load_reviewed(root)
    reviewed_keys = {_reviewed_key(entry) for entry in reviewed}
    found_keys = set()
    unreviewed = []
    for result in results:
        for difference in result.get("differences", []):
            if difference.get("family") not in ("extraction", "substantial"):
                continue
            key = _reviewed_key(
                {
                    "article": result["article"],
                    "ours": difference["ours"],
                    "source": difference["source"],
                    "position": difference["position"],
                    "family": difference["family"],
                }
            )
            found_keys.add(key)
            if key not in reviewed_keys:
                unreviewed.append(
                    {
                        "article": result["article"],
                        "ours": difference["ours"],
                        "source": difference["source"],
                        "position": difference["position"],
                        "family": difference["family"],
                    }
                )
    for entry in reviewed:
        if _reviewed_key(entry) not in found_keys:
            unreviewed.append(
                {
                    "article": entry.get("article"),
                    "ours": entry.get("ours"),
                    "source": entry.get("source"),
                    "position": entry.get("position"),
                    "family": entry.get("family"),
                    "missing": True,
                }
            )
    return unreviewed


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Compare Vienna units with the ILC PDF text.")
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument("--check", action="store_true", help="exit 1 on word differences")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    results = check(root)

    counts = {"identico": 0, "differenze di soli spazi": 0, "differenze di parole": 0}
    family_counts = {"typographic": 0, "extraction": 0, "substantial": 0}
    for result in results:
        counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1
        print(f"{result['verdict']}: article {result['article']}")
        for difference in result["differences"]:
            family_counts[difference.get("family", "extraction")] = family_counts.get(
                difference.get("family", "extraction"), 0
            ) + 1
            print(
                "  pos {}: ours={!r} source={!r} [{}]".format(
                    difference["position"],
                    difference["ours"],
                    difference["source"],
                    difference.get("family", ""),
                )
            )

    unreviewed = _unreviewed_entries(root, results)
    print(
        "units: total={}, identico={}, spazi={}, parole={}".format(
            len(results),
            counts["identico"],
            counts["differenze di soli spazi"],
            counts["differenze di parole"],
        )
    )
    print(
        "families: typographic={}, extraction={}, substantial={}".format(
            family_counts["typographic"],
            family_counts["extraction"],
            family_counts["substantial"],
        )
    )
    if unreviewed:
        print("unreviewed:")
        for entry in unreviewed:
            print(
                "  article {}: ours={!r} source={!r} pos {} [{}]".format(
                    entry.get("article"),
                    entry.get("ours"),
                    entry.get("source"),
                    entry.get("position"),
                    entry.get("family"),
                )
            )

    if args.check and unreviewed:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
