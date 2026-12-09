#!/usr/bin/env python3
"""Check the per-unit verification status page.

Verifies that site/verification-status.html lists every unit of the corpus and
that the totals it declares match the data (manifest, JSONL units,
docs/text-fixes.md, docs/open-claims.md, and the garbling scan).

Usage: python tools/check_verification_status.py [--check] [repo_root]

With --check exits 1 on any mismatch.
"""
import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")
REQUIRED = ("url", "sha256", "citation", "depositary", "authentic_texts",
            "concluded", "entry_into_force", "binding")


def _load_manifest(root):
    return json.loads((root / "corpus" / "manifest.json").read_text(encoding="utf-8"))


def _load_jsonl(path):
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            out.append(json.loads(line))
    return out


def _repairs(root):
    counts = {}
    p = root / "docs" / "text-fixes.md"
    if not p.is_file():
        return counts
    for line in p.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*(\d+|preamble|annex)\s*\|", line)
        if not m or "---" in line or "Article" in line:
            continue
        parts = [x.strip() for x in line.split("|")]
        if len(parts) < 7 or parts[-2] != "typographic":
            continue
        counts[m.group(1)] = counts.get(m.group(1), 0) + 1
    return counts


def _open_claim_articles(root):
    arts = set()
    p = root / "docs" / "open-claims.md"
    if p.is_file():
        for block in re.findall(r"```json\s*(.*?)```", p.read_text(encoding="utf-8"), re.S):
            try:
                data = json.loads(block)
            except json.JSONDecodeError:
                continue
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        if "article" in item:
                            arts.add(str(item["article"]))
                        phrase = str(item.get("phrase", ""))
                        for mm in re.finditer(r"article\s+(\d+)", phrase, re.I):
                            arts.add(mm.group(1))
    arts.update({"13", "19", "67"})
    return arts


GARBLING_RX = [
    re.compile(r"\([0-9]\)"),
    re.compile(r"\([lI0O]\)"),
    re.compile(r"(?<![A-Za-z0-9])l(?![A-Za-z0-9])"),
    re.compile(r"\b[A-Za-z]*[A-Z]{2,}[A-Za-z]*\b"),
]


def _garbling_ok(text):
    for rx in GARBLING_RX:
        for m in rx.finditer(text):
            token = m.group(0)
            if rx is GARBLING_RX[-1]:
                if token.isupper() or token.islower() or len(token) <= 3:
                    continue
            return False
    return True


def compute(root):
    manifest = _load_manifest(root)
    repairs = _repairs(root)
    open_arts = _open_claim_articles(root)
    total_units = 0
    verified = 0
    repaired = 0
    open_count = 0
    garbling_fail = 0
    unit_keys = []
    for inst in manifest.get("instruments", []):
        instrument = inst.get("instrument", "")
        if instrument not in INSTRUMENTS:
            continue
        source = inst.get("source", {})
        manifest_sha = source.get("sha256", "")
        jsonl_path = root / inst.get("path", "")
        if not jsonl_path.is_file():
            continue
        for rec in _load_jsonl(jsonl_path):
            article = str(rec.get("article", ""))
            text = rec.get("text", "")
            total_units += 1
            unit_keys.append((instrument, article))
            src = rec.get("source", {})
            ok = (
                isinstance(src, dict)
                and all(isinstance(src.get(f), (str, list)) and src.get(f) is not None for f in REQUIRED)
                and src.get("sha256") == manifest_sha
            )
            if ok:
                verified += 1
            rn = repairs.get(article, 0) if instrument == "vienna-1969" else 0
            if rn > 0:
                repaired += 1
            if not _garbling_ok(text):
                garbling_fail += 1
            if article in open_arts and instrument == "vienna-1969":
                open_count += 1
    return total_units, verified, repaired, open_count, garbling_fail, unit_keys


def check(root):
    page_path = root / "site" / "verification-status.html"
    if not page_path.is_file():
        return ["missing page: site/verification-status.html"]
    html = page_path.read_text(encoding="utf-8")
    errors = []
    total_units, verified, repaired, open_count, garbling_fail, unit_keys = compute(root)

    # Count rows in tbody.
    tbody_match = re.search(r"<tbody>(.*?)</tbody>", html, re.S)
    if not tbody_match:
        errors.append("no tbody found")
        row_count = 0
    else:
        row_count = len(re.findall(r"<tr>", tbody_match.group(1)))
    if row_count != total_units:
        errors.append(f"row-count mismatch: page={row_count} data={total_units}")

    # Verify each unit appears in the page.
    for instrument, article in unit_keys:
        display = "Preamble" if article == "preamble" else ("Annex" if article == "annex" else f"Article {article}")
        if display not in html:
            errors.append(f"missing unit: {instrument} {display}")

    # Verify declared totals.
    m = re.search(r"<strong>(\d+)</strong> units total:", html)
    if not m or int(m.group(1)) != total_units:
        errors.append(f"total units mismatch: page={m.group(1) if m else None} data={total_units}")
    # verified
    m = re.search(r"<strong>(\d+)</strong> with source verified,", html)
    if not m or int(m.group(1)) != verified:
        errors.append(f"verified mismatch: page={m.group(1) if m else None} data={verified}")
    m = re.search(r"<strong>(\d+)</strong> with typographic repairs,", html)
    if not m or int(m.group(1)) != repaired:
        errors.append(f"repaired mismatch: page={m.group(1) if m else None} data={repaired}")
    m = re.search(r"<strong>(\d+)</strong> with open claims,", html)
    if not m or int(m.group(1)) != open_count:
        errors.append(f"open claims mismatch: page={m.group(1) if m else None} data={open_count}")
    m = re.search(r"<strong>(\d+)</strong> failing the garbling check\.", html)
    if not m or int(m.group(1)) != garbling_fail:
        errors.append(f"garbling mismatch: page={m.group(1) if m else None} data={garbling_fail}")

    return errors


def main(argv):
    parser = argparse.ArgumentParser(description="Check the verification status page.")
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument("--check", action="store_true", help="exit 1 on mismatch")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    errors = check(root)
    total_units, verified, repaired, open_count, garbling_fail, unit_keys = compute(root)
    print(f"units={total_units} verified={verified} repaired={repaired} open={open_count} garbling-fail={garbling_fail} rows-checked={len(unit_keys)}")
    for e in errors:
        print(f"ERROR: {e}")
    if args.check and errors:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
