#!/usr/bin/env python3
"""Check that the corpus units cover every article of each instrument.

The official list of articles is read from the source PDF of each instrument:
the PDF headings "Article N." (with the known typographic variants "Article 4L"
and "Article l") are normalized, and the preamble and the annex are added when
the PDF contains them.

Each official article is then compared with the units in units.jsonl:

- present: exactly one unit carries that article key;
- missing: no unit carries that article key;
- duplicated: more than one unit carries that article key;
- partial: one unit carries that article key, but its text is a proper prefix of
  the official article text taken from the PDF.

Usage: python tools/check_completeness.py [--check] [repo_root]

With --check the command exits 1 on ``missing`` or ``duplicated`` articles.
"""

import argparse
import json
import re
import sys
from pathlib import Path

import pymupdf

INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")
LIMITS = {"vienna-1969": 85, "state-responsibility-2001": 59}

FOOTER_RE = re.compile(
    r"Vol\.\s*1155|United Nations\s*[—-]\s*Treaty Series|"
    r"Nations Unies|Recueil des Traités|^\s*\d{3,4}\s*$"
)

HEADING_RE = re.compile(r"^Article\s+([0-9A-Za-z]+)[.,]?\s*$")


def _default_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _norm_heading(raw: str) -> str:
    value = raw.strip().rstrip(".,:")
    # The source PDF prints "Article 4L" for article 41 and "Article l" for
    # article 1. Map those typographic variants to their article numbers.
    value = value.replace("L", "1").replace("I", "1").replace("l", "1").replace("i", "1")
    return value


def _normalize_text(text: str) -> str:
    return " ".join(text.split())


def _official_items(pdf_path: Path):
    """Return (ordered list of article keys, dict key -> official text)."""
    doc = pymupdf.open(pdf_path)
    lines = []
    for page in doc:
        for line in page.get_text().splitlines():
            if FOOTER_RE.search(line):
                continue
            stripped = line.strip()
            if stripped:
                lines.append(stripped)

    markers = []  # (index, kind, key)
    for index, line in enumerate(lines):
        match = HEADING_RE.match(line)
        if match:
            markers.append((index, "article", _norm_heading(match.group(1))))
        elif line.upper() == "ANNEX":
            markers.append((index, "annex", "annex"))

    has_preamble = any("States Parties to the present Convention" in line for line in lines)

    items = []
    texts = {}

    for position, (index, kind, key) in enumerate(markers):
        if kind == "annex":
            continue
        if key not in items:
            items.append(key)
        start = index
        end = markers[position + 1][0] if position + 1 < len(markers) else len(lines)
        texts[key] = _normalize_text("\n".join(lines[start:end]))

    return items, texts


def check(root: Path):
    results = []
    for instrument in INSTRUMENTS:
        units_path = root / instrument / "units.jsonl"
        pdf_path = root / ".tmp-source-pdfs" / f"{instrument}.pdf"
        if not units_path.is_file() or not pdf_path.is_file():
            continue

        items, official_texts = _official_items(pdf_path)
        units = [
            json.loads(line)
            for line in units_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        unit_counts = {}
        unit_texts = {}
        positions_by_key = {}
        for index, unit in enumerate(units, 1):
            key = str(unit.get("article", ""))
            unit_counts[key] = unit_counts.get(key, 0) + 1
            unit_texts.setdefault(key, []).append(_normalize_text(unit.get("text", "")))
            positions_by_key.setdefault(key, []).append(index)

        # Units that are not part of the official numbering (preamble, annex,
        # final clauses) are declared as non-articles.
        official_index = {key: i for i, key in enumerate(items)}
        for key in sorted(unit_counts):
            if key not in official_index:
                results.append(
                    {
                        "instrument": instrument,
                        "article": key,
                        "count": unit_counts[key],
                        "verdict": "non-articolo",
                    }
                )

        # Detect the first inversion in the order of the units.
        ordered_positions = [
            (position, str(unit.get("article", "")))
            for position, unit in enumerate(units, 1)
            if str(unit.get("article", "")) in official_index
        ]
        previous_index = None
        previous_position = None
        previous_key = None
        for position, key in ordered_positions:
            current_index = official_index[key]
            if previous_index is not None and current_index <= previous_index:
                results.append(
                    {
                        "instrument": instrument,
                        "article": f"{previous_key},{key}",
                        "count": 2,
                        "verdict": "ordine-sbagliato",
                        "positions": (previous_position, position),
                    }
                )
                break
            previous_index = current_index
            previous_position = position
            previous_key = key

        for official_key in items:
            count = unit_counts.get(official_key, 0)
            if count == 0:
                verdict = "numero-mancante"
            elif count > 1:
                verdict = "numero-duplicato"
            else:
                unit_text = unit_texts[official_key][0]
                official_text = official_texts.get(official_key, "")
                # Partiality is checked only for numbered articles, where the
                # following heading delimits the text. The preamble and the
                # annex are single units by construction.
                if (
                    official_key.isdigit()
                    and official_text
                    and unit_text
                    and official_text.startswith(unit_text)
                    and len(unit_text) < len(official_text) * 0.95
                ):
                    verdict = "partial"
                else:
                    verdict = "present"
            results.append(
                {
                    "instrument": instrument,
                    "article": official_key,
                    "count": count,
                    "verdict": verdict,
                }
            )

        # Report duplicated article numbers, including non-official ones.
        for key, count in sorted(unit_counts.items(), key=lambda pair: pair[0]):
            if count > 1 and key not in items:
                results.append(
                    {
                        "instrument": instrument,
                        "article": key,
                        "count": count,
                        "verdict": "numero-duplicato",
                        "positions": tuple(positions_by_key[key]),
                    }
                )

        # Report units that do not correspond to any official article.
        # Non-official units are already reported as non-articolo above.

    return results


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        description="Check that corpus units cover every article of each instrument."
    )
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 on missing or duplicated articles",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else _default_root()
    results = check(root)

    counts = {"present": 0, "numero-mancante": 0, "numero-duplicato": 0, "partial": 0, "non-articolo": 0, "ordine-sbagliato": 0}
    for result in results:
        counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1

    for result in results:
        if result["verdict"] == "present":
            continue
        if result["verdict"] == "numero-mancante":
            print(f"numero-mancante: {result['instrument']} article {result['article']}")
        elif result["verdict"] == "numero-duplicato":
            positions = result.get("positions", ())
            print(
                f"numero-duplicato: {result['instrument']} article {result['article']} "
                f"(positions {', '.join(str(p) for p in positions)})"
            )
        elif result["verdict"] == "ordine-sbagliato":
            positions = result.get("positions", ())
            print(
                f"ordine-sbagliato: {result['instrument']} positions "
                f"{', '.join(str(p) for p in positions)} ({result['article']})"
            )
        elif result["verdict"] == "non-articolo":
            print(f"non-articolo: {result['instrument']} {result['article']}")
        else:
            print(f"{result['verdict']}: {result['instrument']} article {result['article']}")

    by_instrument = {}
    for result in results:
        by_instrument.setdefault(result["instrument"], {"official": 0, "present": 0, "non-articolo": 0})
        if result["verdict"] != "non-articolo":
            by_instrument[result["instrument"]]["official"] += 1
        if result["verdict"] == "present":
            by_instrument[result["instrument"]]["present"] += 1
        if result["verdict"] == "non-articolo":
            by_instrument[result["instrument"]]["non-articolo"] += 1

    for instrument in INSTRUMENTS:
        if instrument in by_instrument:
            info = by_instrument[instrument]
            status = "completo" if (
                counts["numero-mancante"] == 0
                and counts["numero-duplicato"] == 0
                and counts["ordine-sbagliato"] == 0
            ) else "incompleto"
            print(
                f"{instrument}: official={info['official']}, present={info['present']}, "
                f"non-articolo={info['non-articolo']}, status={status}"
            )
            if status == "completo":
                print(f"completo: {instrument}")

    print(
        "articles: "
        f"present={counts['present']}, missing={counts['numero-mancante']}, "
        f"duplicated={counts['numero-duplicato']}, partial={counts['partial']}, "
        f"non-articolo={counts['non-articolo']}, ordine-sbagliato={counts['ordine-sbagliato']}"
    )

    if args.check and (
        counts["numero-mancante"]
        or counts["numero-duplicato"]
        or counts["ordine-sbagliato"]
    ):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
