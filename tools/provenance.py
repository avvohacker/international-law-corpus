#!/usr/bin/env python3
"""
Verify the provenance of the corpus: declared hashes and local files.

Usage:
    python tools/provenance.py --check
    python tools/provenance.py --check --pdf /path/to/vclt-untc.pdf

`--check` compares each JSONL SHA-256 with the value declared in
`corpus/manifest.json`, checks the unit count, and checks that every JSONL
record carries the same source descriptor as the manifest. If the source PDF
is present at `vienna-1969/.work/vclt-untc.pdf`, its SHA-256 is checked too.
The PDF is deliberately not committed: when it is absent the check says so and
does not fail, because a clean checkout must still verify the committed JSONL.

Exit status: 0 if every available check passes, 1 on a hash or metadata
mismatch, 2 for usage errors.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
DEFAULT_MANIFEST = REPO_ROOT / "corpus" / "manifest.json"
DEFAULT_PDF = REPO_ROOT / "vienna-1969" / ".work" / "vclt-untc.pdf"


def sha256_file(path: Path) -> str:
    """Return the SHA-256 of a file, read in one-megabyte chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def jsonl_stats(path: Path) -> tuple[int, int]:
    """Return the number of records and the total characters of their text."""
    units = 0
    characters = 0
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
            text = record.get("text")
            if not isinstance(text, str):
                raise ValueError(f"{path}:{line_number}: missing text field")
            units += 1
            characters += len(text)
    return units, characters


def jsonl_source(path: Path) -> dict:
    """Return the source descriptor of the first JSONL record."""
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            if line.strip():
                return json.loads(line).get("source", {})
    return {}


def load_manifest(path: Path = DEFAULT_MANIFEST) -> dict:
    with path.open("r", encoding="utf-8") as stream:
        return json.load(stream)


def check(
    manifest_path: Path = DEFAULT_MANIFEST, pdf_path: Path | None = None
) -> tuple[list[str], list[str]]:
    """Return (errors, notes) for the declared provenance."""
    errors: list[str] = []
    notes: list[str] = []
    try:
        manifest = load_manifest(manifest_path)
    except (OSError, ValueError) as exc:
        return [f"cannot read {manifest_path}: {exc}"], notes

    instruments = manifest.get("instruments", [])
    if not instruments:
        errors.append(f"{manifest_path} declares no instruments")

    for inst in instruments:
        instrument = inst.get("instrument", "<unnamed>")
        path = Path(inst.get("path", ""))
        if not path.is_absolute():
            path = REPO_ROOT / path
        if not path.is_file():
            errors.append(f"{instrument}: JSONL not found at {path}")
            continue

        try:
            actual = sha256_file(path)
            units, characters = jsonl_stats(path)
            record_source = jsonl_source(path)
        except (OSError, ValueError) as exc:
            errors.append(f"{instrument}: cannot read JSONL: {exc}")
            continue

        declared = inst.get("sha256", "")
        if actual != declared:
            errors.append(
                f"{instrument}: JSONL SHA-256 mismatch: "
                f"declared {declared or '<missing>'}, actual {actual}"
            )
        else:
            notes.append(f"{instrument}: JSONL SHA-256 OK: {actual}")

        expected_units = inst.get("expected_units")
        if expected_units is not None and units != expected_units:
            errors.append(
                f"{instrument}: unit count mismatch: "
                f"declared {expected_units}, actual {units}"
            )
        else:
            notes.append(f"{instrument}: {units} units, {characters} characters")

        source = inst.get("source", {})
        if record_source.get("sha256") != source.get("sha256"):
            errors.append(
                f"{instrument}: the JSONL source SHA-256 does not match the "
                f"manifest"
            )
        if record_source.get("url") != source.get("url"):
            errors.append(
                f"{instrument}: the JSONL source URL does not match the manifest"
            )

        if pdf_path is not None:
            local_pdf: Path | None = pdf_path
        elif instrument == "vienna-1969":
            local_pdf = DEFAULT_PDF
        else:
            local_pdf = None

        if local_pdf is None:
            notes.append(
                f"{instrument}: no local source PDF path is declared; "
                f"source SHA-256 not checked"
            )
        elif not local_pdf.is_file():
            if pdf_path is not None:
                errors.append(f"{instrument}: source PDF not found at {local_pdf}")
            else:
                notes.append(
                    f"{instrument}: source PDF not present at {local_pdf}; "
                    f"declared SHA-256 {source.get('sha256', '<missing>')} "
                    f"not checked"
                )
        else:
            try:
                actual_pdf = sha256_file(local_pdf)
            except OSError as exc:
                errors.append(f"{instrument}: cannot read source PDF: {exc}")
            else:
                if actual_pdf != source.get("sha256"):
                    errors.append(
                        f"{instrument}: source PDF SHA-256 mismatch: "
                        f"declared {source.get('sha256', '<missing>')}, "
                        f"actual {actual_pdf}"
                    )
                else:
                    notes.append(
                        f"{instrument}: source PDF SHA-256 OK: {actual_pdf}"
                    )

    return errors, notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify the declared provenance of the corpus."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare declared hashes with the files on disk",
    )
    parser.add_argument(
        "--pdf",
        type=Path,
        help="verify this PDF instead of vienna-1969/.work/vclt-untc.pdf",
    )
    args = parser.parse_args(argv)
    if not args.check:
        parser.print_help()
        return 2

    errors, notes = check(pdf_path=args.pdf)
    for note in notes:
        print(note)
    for error in errors:
        print(f"FAIL: {error}", file=sys.stderr)
    if errors:
        print("provenance check failed.", file=sys.stderr)
        return 1
    print("provenance check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
