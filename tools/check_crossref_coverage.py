#!/usr/bin/env python3
"""Find article mentions in the corpus that are not covered by crossrefs.

The corpus already has an explicit cross-reference list for every instrument
(corpus/crossrefs.json and corpus/crossrefs-state-responsibility-2001.json).
This tool reads the 146 unit texts, extracts every mention of another article,
and reports the mentions that have no entry in that list.

A mention is one of:

- "article N", "articles N, M and K", "articles N to M";
- "the preceding article" or "the following article" (singular).

A mention is internal, and therefore checked, only when it refers to an article
of the same instrument. The following are extracted but excluded from the check:

- self-references, where the only article named is the article that contains
  the mention (including the heading "Article N.");
- references to an article of another document, such as "article 103 of the
  Charter of the United Nations";
- generic plural references, such as "the preceding articles", which do not
  name one article.

Usage: python tools/check_crossref_coverage.py [--check] [repo_root]

With --check the command exits 1 on ``missing`` mentions.
"""

import argparse
import json
import re
import sys
from pathlib import Path

INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")
LIMITS = {"vienna-1969": 85, "state-responsibility-2001": 59}

EXPLICIT_RE = re.compile(
    r"\barticles?\s+(\d+(?:(?:\s*(?:,|and|or|to|-|–)\s*\d+)*)"
    r")(?![A-Za-z])",
    re.IGNORECASE,
)
PRECEDING_RE = re.compile(r"\bthe\s+(preceding|following)\s+article\b(?!\s*s)", re.IGNORECASE)
GENERIC_PLURAL_RE = re.compile(r"\bthe\s+(preceding|following)\s+articles\b", re.IGNORECASE)
EXTERNAL_RE = re.compile(
    r"\s+of\s+the\s+(?:Final Act|Charter of the United Nations|Charter|"
    r"Statute|Rules of Procedure|Covenant|Protocol|Annex)\b",
    re.IGNORECASE,
)


def _default_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _expand_numbers(text: str) -> list[str]:
    targets: list[str] = []
    for part in re.split(r"\s*(?:,|and|or)\s*", text, flags=re.IGNORECASE):
        part = part.strip()
        if not part:
            continue
        match = re.search(r"(\d+)\s*(?:to|-|–)\s*(\d+)", part)
        if match and ("to" in part.lower() or "-" in part or "–" in part):
            left, right = int(match.group(1)), int(match.group(2))
            if right >= left:
                targets.extend(str(number) for number in range(left, right + 1))
            else:
                targets.extend((match.group(1), match.group(2)))
        else:
            number = re.search(r"\d+", part)
            if number:
                targets.append(number.group(0))
    return targets


def check(root: Path):
    results = []
    excluded = {"self": 0, "external": 0, "generic": 0}
    for instrument in INSTRUMENTS:
        units_path = root / instrument / "units.jsonl"
        crossref_file = (
            root / "corpus" / "crossrefs.json"
            if instrument == "vienna-1969"
            else root / "corpus" / "crossrefs-state-responsibility-2001.json"
        )
        if not units_path.is_file() or not crossref_file.is_file():
            continue
        crossrefs = json.loads(crossref_file.read_text(encoding="utf-8"))
        cross = {
            str(article): {str(reference["to"]) for reference in references}
            for article, references in crossrefs.get("articles", {}).items()
        }
        limit = LIMITS[instrument]

        for line in units_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            unit = json.loads(line)
            source_article = str(unit.get("article", ""))
            text = unit.get("text", "")

            # Explicit "article N" mentions.
            for match in EXPLICIT_RE.finditer(text):
                phrase = match.group(0)
                after = text[match.end() : match.end() + 40]
                targets = _expand_numbers(match.group(1))
                targets = [target for target in targets if target != source_article]
                if not targets:
                    excluded["self"] += 1
                    continue
                if EXTERNAL_RE.match(after):
                    excluded["external"] += 1
                    continue
                # keep only targets that are real articles of this instrument
                targets = [target for target in targets if target.isdigit() and 1 <= int(target) <= limit]
                if not targets:
                    excluded["self"] += 1
                    continue
                covered = set(targets).issubset(cross.get(source_article, set()))
                snippet = " ".join(text[max(0, match.start() - 40) : match.end() + 40].split())
                results.append(
                    {
                        "instrument": instrument,
                        "from": source_article,
                        "to": targets,
                        "phrase": phrase,
                        "snippet": snippet,
                        "verdict": "covered" if covered else "missing",
                    }
                )

            # Singular "the preceding/following article".
            for match in PRECEDING_RE.finditer(text):
                direction = match.group(1).lower()
                if not source_article.isdigit():
                    continue
                number = int(source_article)
                if direction == "preceding":
                    target = number - 1
                else:
                    target = number + 1
                if not (1 <= target <= limit):
                    continue
                target_text = str(target)
                if target_text == source_article:
                    excluded["self"] += 1
                    continue
                covered = target_text in cross.get(source_article, set())
                snippet = " ".join(text[max(0, match.start() - 40) : match.end() + 40].split())
                results.append(
                    {
                        "instrument": instrument,
                        "from": source_article,
                        "to": [target_text],
                        "phrase": match.group(0),
                        "snippet": snippet,
                        "verdict": "covered" if covered else "missing",
                    }
                )

            # Count generic plural references as excluded.
            excluded["generic"] += len(GENERIC_PLURAL_RE.findall(text))

    return results, excluded


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        description="Find article mentions in the corpus that are not covered by crossrefs."
    )
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 on missing mentions",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else _default_root()
    results, excluded = check(root)

    covered = sum(1 for result in results if result["verdict"] == "covered")
    missing = [result for result in results if result["verdict"] == "missing"]

    for result in missing:
        print(
            f"missing: {result['instrument']} article {result['from']} -> "
            f"{', '.join(result['to'])}: {result['phrase']!r}"
        )
        print(f"  {result['snippet']}")

    print(
        "mentions: "
        f"extracted={len(results)}, covered={covered}, missing={len(missing)}, "
        f"excluded={sum(excluded.values())} "
        f"(self={excluded['self']}, external={excluded['external']}, "
        f"generic={excluded['generic']})"
    )

    if args.check and missing:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
