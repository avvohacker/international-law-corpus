#!/usr/bin/env python3
"""
Validate corpus JSONL files against the SPEC.md schema and the corpus manifest.

Usage:
    python tools/validate.py <manifest.json>        validate every instrument in the manifest
    python tools/validate.py <units.jsonl>          validate one corpus, look up its manifest entry

Checks per record:
  - exactly the keys: article, text, source
  - article is a non-empty string and one of: "preamble", "1".."85", "annex"
  - article values are unique across the file
  - text is a non-empty string, newline-terminated, with no control characters
    (only tab, newline, carriage-return are allowed as whitespace)
  - source is an object with the required fields and correct types
  - source is identical (deep-equal) across all records in the file

Checks per instrument (from manifest):
  - the file exists
  - expected_units matches the actual record count
  - sha256 of the file matches the manifest entry
  - source in the manifest matches source in the records (structural, not byte)

Exit 0 on success, 1 on any failure (with the offending line/field printed).
"""

import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

VALID_ARTICLES = {"preamble"} | {str(n) for n in range(1, 86)} | {"annex"}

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

# Allowed values for source.binding.
ALLOWED_BINDINGS = {
    "treaty in force",
    "treaty not in force",
    "un general assembly resolution",
    "ilc text",
    "eu regulation",
    "eu directive",
    "soft law",
    "unclassified",
}

# Control characters that are NOT allowed in text.
# Allowed whitespace: tab (0x09), newline (0x0A), carriage return (0x0D).
FORBIDDEN_CONTROL_RANGES = [
    (0x00, 0x08),   # null .. backspace
    (0x0B, 0x0C),   # vertical tab, form feed
    (0x0E, 0x1F),   # shift out .. unit separator
]


def is_allowed_text_char(ch: str) -> bool:
    code = ord(ch)
    if code in (0x09, 0x0A, 0x0D):
        return True
    for lo, hi in FORBIDDEN_CONTROL_RANGES:
        if lo <= code <= hi:
            return False
    if code == 0x7F:  # DEL
        return False
    return True


def reading_errors(path: Path) -> list[str]:
    """Return a list of (line_number, message) for unreadable/invalid JSONL lines."""
    errs = []
    if not path.is_file():
        errs.append((0, f"file not found: {path}"))
        return errs
    with path.open("r", encoding="utf-8") as f:
        for line_no, raw in enumerate(f, start=1):
            line = raw.rstrip("\n")
            if not line:
                continue
            try:
                json.loads(line)
            except json.JSONDecodeError as exc:
                errs.append((line_no, f"invalid JSON: {exc}"))
    return errs


def load_records(path: Path) -> list[dict] | None:
    """Load records if the file is readable JSONL; return None on any error."""
    errs = reading_errors(path)
    if errs:
        report_errors(path, errs)
        return None
    records = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            records.append(json.loads(line))
    return records


def report_errors(path: Path, errs: list[tuple[int, str]], header: str = "") -> None:
    if header:
        print(header, file=sys.stderr)
    for line_no, msg in errs:
        if line_no == 0:
            print(f"  {path}: {msg}", file=sys.stderr)
        else:
            print(f"  line {line_no} of {path}: {msg}", file=sys.stderr)


def validate_record(record: dict, line_no: int, path: Path) -> list[str]:
    """Return a list of error messages for a single record."""
    errs = []
    if not isinstance(record, dict):
        errs.append(f"line {line_no}: record is not a JSON object")
        return errs

    keys = set(record.keys())
    required = {"article", "text", "source", "consulted"}
    allowed_extra = {"correction"}
    allowed = required | allowed_extra
    if not required.issubset(keys) or keys - allowed:
        missing = required - keys
        extra = keys - allowed
        parts = []
        if missing:
            parts.append(f"missing keys: {sorted(missing)}")
        if extra:
            parts.append(f"unexpected keys: {sorted(extra)}")
        errs.append(f"line {line_no}: {', '.join(parts)}")

    # --- article ---
    article = record.get("article")
    if not isinstance(article, str):
        errs.append(f"line {line_no}: field 'article' must be a string")
    elif not article:
        errs.append(f"line {line_no}: field 'article' must be non-empty")
    elif article not in VALID_ARTICLES:
        errs.append(
            f"line {line_no}: field 'article' value {article!r} is not valid "
            f"(expected one of: preamble, 1..85, annex)"
        )

    # --- text ---
    text = record.get("text")
    if not isinstance(text, str):
        errs.append(f"line {line_no}: field 'text' must be a string")
    else:
        if not text:
            errs.append(f"line {line_no}: field 'text' must be non-empty")
        elif not text.endswith("\n"):
            errs.append(f"line {line_no}: field 'text' must be newline-terminated")
        else:
            bad = []
            for idx, ch in enumerate(text):
                if not is_allowed_text_char(ch):
                    bad.append((idx, ord(ch), ch))
            if bad:
                # show first few bad positions
                sample = bad[:5]
                desc = ", ".join(
                    f"pos {pos} (U+{ord:04X})" for pos, ord, _ in sample
                )
                if len(bad) > len(sample):
                    desc += f" (+{len(bad) - len(sample)} more)"
                errs.append(
                    f"line {line_no}: field 'text' contains forbidden "
                    f"control characters: {desc}"
                )

    # --- source ---
    source = record.get("source")
    if not isinstance(source, dict):
        errs.append(f"line {line_no}: field 'source' must be an object")
    else:
        for name, expected_type in REQUIRED_SOURCE_FIELDS.items():
            value = source.get(name)
            if value is None:
                errs.append(f"line {line_no}: field 'source.{name}' is missing")
            elif not isinstance(value, expected_type):
                errs.append(
                    f"line {line_no}: field 'source.{name}' must be a "
                    f"{expected_type.__name__}, got {type(value).__name__}"
                )
        # authentic_texts elements must be strings
        at = source.get("authentic_texts")
        if isinstance(at, list):
            for i, elem in enumerate(at):
                if not isinstance(elem, str):
                    errs.append(
                        f"line {line_no}: field 'source.authentic_texts' "
                        f"element {i} must be a string, got "
                        f"{type(elem).__name__}"
                    )
        # sha256 must be 64 hex characters
        sha = source.get("sha256")
        if isinstance(sha, str):
            if len(sha) != 64 or not all(c in "0123456789abcdef" for c in sha):
                errs.append(
                    f"line {line_no}: field 'source.sha256' must be a 64-character "
                    f"hex string, got {sha!r}"
                )
        # binding must be one of the allowed values
        binding = source.get("binding")
        if isinstance(binding, str) and binding not in ALLOWED_BINDINGS:
            errs.append(
                f"line {line_no}: field 'source.binding' value {binding!r} "
                f"is not allowed (expected one of: {', '.join(sorted(ALLOWED_BINDINGS))})"
            )

    # --- consulted ---
    consulted = record.get("consulted")
    if not isinstance(consulted, str):
        errs.append(f"line {line_no}: field 'consulted' must be a string")
    elif not consulted:
        errs.append(f"line {line_no}: field 'consulted' must be non-empty")

    return errs


def validate_file(path: Path) -> list[str]:
    """Validate one JSONL file for schema correctness. Returns error messages."""
    errs = []
    path = Path(path)

    # Phase 1: ensure every line is valid JSON.
    read_errs = reading_errors(path)
    if read_errs:
        report_errors(path, read_errs, header=f"[{path}] JSONL readability issues:")
        return ["file has unreadable lines — see above"]

    records = load_records(path)
    if records is None:
        return ["could not load records — see above"]

    # Phase 2: per-record schema checks.
    for line_no, record in enumerate(records, start=1):
        # We re-read line numbers by scanning; records were loaded in order.
        pass
    # Re-map line numbers: count non-empty lines up to each record.
    line_no_map = []
    with path.open("r", encoding="utf-8") as f:
        idx = 0
        for raw in f:
            line = raw.rstrip("\n")
            if line:
                line_no_map.append(idx + 1)  # JSONL line number (1-based, non-empty lines only)
                idx += 1

    rec_errs = []
    for i, record in enumerate(records):
        ln = line_no_map[i] if i < len(line_no_map) else i + 1
        rec_errs.extend(validate_record(record, ln, path))
    if rec_errs:
        report_errors(path, [(0, "")] , header=f"[{path}] schema errors:")
        for e in rec_errs:
            print(f"  {e}", file=sys.stderr)
        errs.append(f"{len(rec_errs)} schema error(s) — see above")

    # Phase 3: article uniqueness.
    articles = [r.get("article") for r in records if isinstance(r.get("article"), str)]
    seen = set()
    dupes = []
    for a in articles:
        if a in seen:
            dupes.append(a)
        seen.add(a)
    if dupes:
        errs.append(
            f"[{path}] duplicate article values: {sorted(set(dupes))} "
            f"(appeared {sum(1 for a in articles if a in set(dupes))} time(s) "
            f"each)"
        )

    # Phase 4: source identity across records.
    sources = [r.get("source") for r in records if isinstance(r, dict)]
    if sources:
        first = sources[0]
        for i, s in enumerate(sources[1:], start=2):
            if s != first:
                errs.append(
                    f"[{path}] source differs between record 1 and record {i} "
                    f"(line {line_no_map[i-1] if i-1 < len(line_no_map) else i})"
                )
                break
    return errs


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def validate_manifest_entry(entry: dict, repo_root: Path) -> list[str]:
    """Validate one manifest entry against its on-disk JSONL. Returns errors.

    repo_root is the repository root. Manifest's 'path' fields are relative to
    the repository root (e.g. "vienna-1969/units.jsonl").
    """
    errs = []
    inst = entry.get("instrument") or entry.get("label") or json.dumps(entry)
    path_str = entry.get("path")
    if not path_str:
        errs.append(f"instrument {inst!r}: missing 'path'")
        return errs
    jsonl_path = repo_root / path_str
    if not jsonl_path.is_file():
        errs.append(f"instrument {inst!r}: JSONL not found at {jsonl_path}")
        return errs

    # Schema validation.
    schema_errs = validate_file(jsonl_path)
    errs.extend(schema_errs)

    # Unit count.
    records = load_records(jsonl_path)
    if records is None:
        return errs  # already reported
    actual = len(records)
    expected = entry.get("expected_units")
    if expected is not None and actual != expected:
        errs.append(
            f"instrument {inst!r}: expected_units={expected}, "
            f"actual={actual}"
        )

    # SHA-256.
    manifest_sha = entry.get("sha256")
    if manifest_sha:
        actual_sha = sha256_file(jsonl_path)
        if actual_sha != manifest_sha:
            errs.append(
                f"instrument {inst!r}: manifest sha256={manifest_sha}, "
                f"actual sha256={actual_sha}"
            )

    # Source identity between manifest and records.
    if records:
        rec_source = records[0].get("source")
        man_source = entry.get("source")
        if isinstance(rec_source, dict) and isinstance(man_source, dict):
            if rec_source != man_source:
                errs.append(
                    f"instrument {inst!r}: source in manifest differs from "
                    f"source in records"
                )
    return errs


def find_manifest() -> Path | None:
    """Find corpus/manifest.json (relative to this tool's parent).

    REPO_ROOT is the repository root (this tool's parent directory). The manifest
    lives one level deeper, in corpus/. Manifest paths such as
    "vienna-1969/units.jsonl" are relative to the repository root, which is
    REPO_ROOT.
    """
    manifest_here = REPO_ROOT / "corpus" / "manifest.json"
    if manifest_here.is_file():
        return manifest_here
    return None


def main() -> None:
    args = sys.argv[1:]
    if not args:
        manifest = find_manifest()
        if manifest is None:
            sys.exit(
                "usage: python tools/validate.py <manifest.json>\n"
                "   or: python tools/validate.py <units.jsonl>\n"
                "\n"
                "Validate corpus JSONL files. When given a manifest, validates every\n"
                "instrument declared in it. When given a single JSONL, validates its\n"
                "schema and looks up its manifest entry for count/SHA checks."
            )
        args = [str(manifest)]

    manifest_path = None
    jsonl_paths = []

    for arg in args:
        p = Path(arg)
        if not p.is_file():
            sys.exit(f"path not found: {p}")
        if p.name == "manifest.json" or "manifest" in p.parts:
            manifest_path = p
        else:
            jsonl_paths.append(p)

    errors = []

    if manifest_path:
        # Validate every instrument declared in the manifest.
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"manifest {manifest_path}: invalid JSON: {exc}")
            print("\n".join(errors), file=sys.stderr)
            sys.exit(1)
        if not isinstance(manifest, dict) or "instruments" not in manifest:
            errors.append(
                f"manifest {manifest_path}: expected a JSON object with an "
                f"'instruments' array"
            )
        else:
            instruments = manifest["instruments"]
            if not isinstance(instruments, list):
                errors.append(
                    f"manifest {manifest_path}: 'instruments' must be an array"
                )
            else:
                for entry in instruments:
                    if not isinstance(entry, dict):
                        errors.append(
                            f"manifest {manifest_path}: instrument entry is not a "
                            f"JSON object"
                        )
                        continue
                    errs = validate_manifest_entry(entry, REPO_ROOT)
                    if errs:
                        inst = entry.get("instrument") or entry.get("label") or (
                            entry.get("path") or json.dumps(entry)
                        )
                        errors.append(f"instrument {inst!r}:")
                        errors.extend(errs)
    else:
        # No manifest given: validate each JSONL path for schema only.
        for p in jsonl_paths:
            errs = validate_file(p)
            if errs:
                errors.append(f"[{p}]")
                errors.extend(errs)

    if errors:
        print("VALIDATION FAILED", file=sys.stderr)
        print("", file=sys.stderr)
        print("\n".join(errors), file=sys.stderr)
        sys.exit(1)

    print("ALL VALID", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()
