#!/usr/bin/env python3
"""Check that every corpus unit records when its source page was consulted.

Usage: python tools/check_consulted.py [--check] [repo_root]
"""
import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")

# Publication dates taken from the manifest (concluded/adopted).
PUBLICATION_DATES = {
    "vienna-1969": date(1969, 5, 23),
    "state-responsibility-2001": date(2001, 1, 1),
}


def _load_units(root: Path, instrument: str) -> list[dict]:
    path = root / instrument / "units.jsonl"
    if not path.is_file():
        return []
    units = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            units.append(json.loads(line))
    return units


def check(root: Path) -> list[dict]:
    results = []
    for instrument in INSTRUMENTS:
        units = _load_units(root, instrument)
        publication = PUBLICATION_DATES[instrument]
        today = date.today()
        # Group consulted dates by article to spot unexplained differences.
        by_article: dict[str, set[str]] = {}
        for index, unit in enumerate(units, 1):
            article = str(unit.get("article", ""))
            consulted = unit.get("consulted")
            by_article.setdefault(article, set())
            if isinstance(consulted, str):
                by_article[article].add(consulted)

            if not isinstance(consulted, str) or not consulted:
                results.append(
                    {
                        "instrument": instrument,
                        "article": article,
                        "unit": index,
                        "verdict": "missing-consulted",
                        "date": consulted,
                    }
                )
                continue
            if consulted == "sconosciuta":
                results.append(
                    {
                        "instrument": instrument,
                        "article": article,
                        "unit": index,
                        "verdict": "sconosciuta",
                        "date": consulted,
                    }
                )
                continue
            try:
                parsed = datetime.strptime(consulted, "%Y-%m-%d").date()
            except ValueError:
                results.append(
                    {
                        "instrument": instrument,
                        "article": article,
                        "unit": index,
                        "verdict": "invalid-date",
                        "date": consulted,
                    }
                )
                continue
            if parsed > today:
                results.append(
                    {
                        "instrument": instrument,
                        "article": article,
                        "unit": index,
                        "verdict": "future-date",
                        "date": consulted,
                    }
                )
            elif parsed < publication:
                results.append(
                    {
                        "instrument": instrument,
                        "article": article,
                        "unit": index,
                        "verdict": "too-early",
                        "date": consulted,
                    }
                )

        for article, dates in by_article.items():
            real_dates = {d for d in dates if d != "sconosciuta"}
            if len(real_dates) > 1:
                results.append(
                    {
                        "instrument": instrument,
                        "article": article,
                        "unit": 0,
                        "verdict": "inconsistent-date",
                        "date": ", ".join(sorted(real_dates)),
                    }
                )
    return results


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Check consulted dates on corpus units.")
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument("--check", action="store_true", help="exit 1 on problems")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    results = check(root)

    counts = {
        "with-date": 0,
        "sconosciuta": 0,
        "missing-consulted": 0,
        "future-date": 0,
        "too-early": 0,
        "invalid-date": 0,
        "inconsistent-date": 0,
    }
    for result in results:
        verdict = result["verdict"]
        if verdict == "sconosciuta":
            counts["sconosciuta"] += 1
        elif verdict in counts:
            counts[verdict] += 1
        else:
            counts[verdict] = counts.get(verdict, 0) + 1

    total_units = 0
    for instrument in INSTRUMENTS:
        units = _load_units(root, instrument)
        total_units += len(units)
    counts["with-date"] = total_units - counts["sconosciuta"] - counts["missing-consulted"]

    for result in results:
        if result["verdict"] not in ("sconosciuta",):
            print(
                f"{result['verdict']}: {result['instrument']} article {result['article']} "
                f"({result.get('date')})"
            )

    print(
        f"consulted: with-date={counts['with-date']}, "
        f"sconosciuta={counts['sconosciuta']}, "
        f"missing={counts['missing-consulted']}, "
        f"future={counts['future-date']}, "
        f"too-early={counts['too-early']}, "
        f"invalid={counts['invalid-date']}, "
        f"inconsistent={counts['inconsistent-date']}"
    )

    if args.check and (
        counts["missing-consulted"]
        or counts["future-date"]
        or counts["too-early"]
        or counts["invalid-date"]
        or counts["inconsistent-date"]
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
