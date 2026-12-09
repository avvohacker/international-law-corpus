#!/usr/bin/env python3
"""Check the source provenance of every unit in the corpus.

For each unit in vienna-1969/units.jsonl and state-responsibility-2001/units.jsonl
this tool checks:

- the ``source`` block exists and contains the required fields;
- its ``sha256`` matches the source PDF actually present in the repository, when
  that PDF is available;
- any page number it declares exists in that PDF;
- its ``citation`` matches the formal citation declared in corpus/manifest.json.

Verdicts:

- ``complete``: all checks pass;
- ``missing-field``: a required field is absent or has the wrong type;
- ``hash-mismatch``: the declared SHA-256 does not match the local PDF;
- ``page-out-of-range``: a declared page number is outside the PDF;
- ``citation-mismatch``: the declared citation does not match the manifest.

Usage: python tools/check_unit_provenance.py [--check] [repo_root]

With --check the command exits 1 on ``missing-field`` or ``hash-mismatch``.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

try:
    import pymupdf
except ImportError:  # pragma: no cover
    try:
        import fitz as pymupdf
    except ImportError:
        pymupdf = None

INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")

REQUIRED_SOURCE_FIELDS = {
    "url": str,
    "sha256": str,
    "citation": str,
    "depositary": str,
    "authentic_texts": list,
    "concluded": str,
    "entry_into_force": str,
    "binding": str,
}

PAGE_FIELDS = ("page", "pages", "page_start")


def _default_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _manifest_citation(root: Path, instrument: str) -> str | None:
    manifest_path = root / "corpus" / "manifest.json"
    if not manifest_path.is_file():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    for entry in manifest.get("instruments", []):
        if entry.get("instrument") == instrument:
            source = entry.get("source", {})
            if isinstance(source, dict):
                citation = source.get("citation")
                if isinstance(citation, str):
                    return citation
    return None


def check(root: Path):
    results = []
    for instrument in INSTRUMENTS:
        units_path = root / instrument / "units.jsonl"
        pdf_path = root / ".tmp-source-pdfs" / f"{instrument}.pdf"
        pdf_available = pymupdf is not None and pdf_path.is_file()
        pdf_pages = None
        pdf_hash = None
        if pdf_available:
            try:
                document = pymupdf.open(pdf_path)
                pdf_pages = document.page_count
                pdf_hash = _sha256_file(pdf_path)
            except Exception:  # pragma: no cover - defensive
                pdf_available = False
        manifest_citation = _manifest_citation(root, instrument)

        if not units_path.is_file():
            continue

        for line_number, line in enumerate(
            units_path.read_text(encoding="utf-8").splitlines(), start=1
        ):
            if not line.strip():
                continue
            unit = json.loads(line)
            article = str(unit.get("article", ""))
            source = unit.get("source")

            verdict = "complete"
            detail = ""

            if not isinstance(source, dict):
                verdict = "missing-field"
                detail = "source"
            else:
                missing = []
                for name, expected_type in REQUIRED_SOURCE_FIELDS.items():
                    value = source.get(name)
                    if value is None:
                        missing.append(name)
                    elif not isinstance(value, expected_type):
                        missing.append(name)
                if missing:
                    verdict = "missing-field"
                    detail = ", ".join(missing)

                if verdict == "complete" and pdf_available and pdf_hash is not None:
                    declared_hash = source.get("sha256")
                    if isinstance(declared_hash, str) and declared_hash != pdf_hash:
                        verdict = "hash-mismatch"
                        detail = declared_hash

                if verdict == "complete" and pdf_available and pdf_pages is not None:
                    for field in PAGE_FIELDS:
                        value = source.get(field)
                        if value is None:
                            continue
                        numbers = []
                        if isinstance(value, int):
                            numbers = [value]
                        elif isinstance(value, list):
                            numbers = [item for item in value if isinstance(item, int)]
                        elif isinstance(value, str):
                            numbers = [int(item) for item in re.findall(r"\d+", value)]
                        for number in numbers:
                            if number < 1 or number > pdf_pages:
                                verdict = "page-out-of-range"
                                detail = f"{field}={number}"
                                break
                        if verdict != "complete":
                            break

                if verdict == "complete" and manifest_citation is not None:
                    if source.get("citation") != manifest_citation:
                        verdict = "citation-mismatch"
                        detail = str(source.get("citation"))

            results.append(
                {
                    "instrument": instrument,
                    "article": article,
                    "line": line_number,
                    "verdict": verdict,
                    "detail": detail,
                }
            )

    return results


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        description="Check the source provenance of every unit in the corpus."
    )
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 on missing fields or hash mismatches",
    )
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else _default_root()
    results = check(root)

    counts = {
        "complete": 0,
        "missing-field": 0,
        "hash-mismatch": 0,
        "page-out-of-range": 0,
        "citation-mismatch": 0,
    }
    for result in results:
        counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1

    for result in results:
        if result["verdict"] != "complete":
            suffix = f" ({result['detail']})" if result["detail"] else ""
            print(
                f"{result['verdict']}: {result['instrument']} article "
                f"{result['article']}{suffix}"
            )

    print(
        "units: "
        f"complete={counts['complete']}, missing-field={counts['missing-field']}, "
        f"hash-mismatch={counts['hash-mismatch']}, "
        f"page-out-of-range={counts['page-out-of-range']}, "
        f"citation-mismatch={counts['citation-mismatch']}"
    )

    if args.check and (counts["missing-field"] or counts["hash-mismatch"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
