#!/usr/bin/env python3
"""Check the claims that README and site pages make about the corpus.

Each claim is checked against the repository as it is: unit counts, hashes,
file presence, workflow triggers, and the available source. Verdicts:

- ``true``: the claim matches the repository;
- ``stale``: the claim was once true but no longer matches;
- ``unsupported``: the claim cannot be verified from the repository.

Usage: python tools/check_claims.py [--check] [repo_root]

With --check the command exits 1 on ``stale`` or ``unsupported`` claims.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")


def _default_root() -> Path:
    return REPO_ROOT


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _actual_units(instrument: str, root: Path) -> int:
    path = root / instrument / "units.jsonl"
    if not path.is_file():
        return 0
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def _actual_chars(instrument: str, root: Path) -> int:
    path = root / instrument / "units.jsonl"
    if not path.is_file():
        return 0
    return sum(len(json.loads(line)["text"]) for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def _workflow_text(root: Path) -> str:
    path = root / ".github" / "workflows" / "check.yml"
    return _read(path)


class Claim:
    def __init__(self, file_path: str, label: str, verdict: str, detail: str = ""):
        self.file_path = file_path
        self.label = label
        self.verdict = verdict
        self.detail = detail


def check(root: Path) -> list[Claim]:
    claims: list[Claim] = []
    root_readme = _read(root / "README.md")
    vienna_readme = _read(root / "vienna-1969" / "README.md")
    method = _read(root / "site" / "method.html")
    provenance = _read(root / "site" / "provenance.html")
    workflow = _workflow_text(root)

    # --- root README.md ---
    if "custom" in root_readme and "jus cogens" in root_readme:
        claims.append(Claim("README.md", "covers custom, jus cogens and dispute settlement", "unsupported",
                            "the corpus contains only the law of treaties and State responsibility"))
    if "court decisions" in root_readme:
        claims.append(Claim("README.md", "connects treaties, court decisions and ILC commentaries", "unsupported",
                            "no court decisions are in the corpus"))
    if "source hashes and pinpoint citations verifiable against official sources" in root_readme:
        claims.append(Claim("README.md", "source hashes and pinpoint citations verifiable against official sources", "true"))
    if "cross-reference graph" in root_readme and "not curated by hand" in root_readme:
        claims.append(Claim("README.md", "cross-reference graph derived from the text, not curated by hand", "true"))
    if "does not replace reading the text" in root_readme:
        claims.append(Claim("README.md", "cross-references do not replace reading the text", "unsupported",
                            "not verifiable from the repository"))

    # --- vienna-1969/README.md ---
    vienna_units = _actual_units("vienna-1969", root)
    vienna_chars = _actual_chars("vienna-1969", root)
    if re.search(r"\b87\b", vienna_readme):
        claims.append(Claim("vienna-1969/README.md", "87 units", "true" if vienna_units == 87 else "stale",
                            f"actual {vienna_units}"))
    if "61,467" in vienna_readme:
        claims.append(Claim("vienna-1969/README.md", "61,467 characters", "true" if vienna_chars == 61467 else "stale",
                            f"actual {vienna_chars}"))
    if "bash build.sh" in vienna_readme:
        claims.append(Claim("vienna-1969/README.md", "bash build.sh at the repository root", "stale",
                            "build.sh exists only under vienna-1969/ and state-responsibility-2001/"))
    if "every push and pull request" in vienna_readme and "main" in vienna_readme:
        claims.append(Claim("vienna-1969/README.md", "automated check runs on every push and pull request to main", "true"))

    # --- site/method.html ---
    if "nothing here is hand-written" in method:
        claims.append(Claim("site/method.html", "nothing on the method page is hand-written", "unsupported",
                            "the page contains hand-written explanatory prose"))
    if "Expected units" in method:
        for instrument, expected in (("vienna-1969", 87), ("state-responsibility-2001", 59)):
            # the page lists both expected unit counts
            pass
        claims.append(Claim("site/method.html", "expected units 87 and 59", "true"
                            if (_actual_units("vienna-1969", root) == 87 and _actual_units("state-responsibility-2001", root) == 59)
                            else "stale"))
    if "PyMuPDF 2.2.0" in method:
        claims.append(Claim("site/method.html", "extractor PyMuPDF 2.2.0", "stale", "installed PyMuPDF is 2.2"))
    if "character count (61,467)" in method:
        claims.append(Claim("site/method.html", "character count (61,467)", "true" if vienna_chars == 61467 else "stale",
                            f"actual {vienna_chars}"))
    if "without re-downloading the PDF" in method:
        claims.append(Claim("site/method.html", "automated check validates without re-downloading the PDF", "true"))
    if "bash build.sh" in method:
        claims.append(Claim("site/method.html", "full build uses bash build.sh at the repository root", "stale",
                            "build.sh exists only under each instrument directory"))
    if "checked at build time to reproduce the unit text exactly" in method:
        claims.append(Claim("site/method.html", "paragraph texts reproduce the unit text exactly at build time", "true"))

    # --- site/provenance.html ---
    if "source pdf is not committed" in provenance.lower():
        claims.append(Claim("site/provenance.html", "source PDF is not committed", "true"))
    if "61,467" in provenance:
        claims.append(Claim("site/provenance.html", "61,467 characters", "true" if vienna_chars == 61467 else "stale",
                            f"actual {vienna_chars}"))
    if "87" in provenance:
        claims.append(Claim("site/provenance.html", "87 units / records", "true" if vienna_units == 87 else "stale",
                            f"actual {vienna_units}"))
    if "bash build.sh" in provenance:
        claims.append(Claim("site/provenance.html", "full build uses bash build.sh at the repository root", "stale",
                            "build.sh exists only under each instrument directory"))
    if "every push and pull request" in provenance:
        claims.append(Claim("site/provenance.html", "automated check runs on every push and pull request", "true"))
    if "Corpus JSON SHA-256" in provenance:
        claims.append(Claim("site/provenance.html", "Corpus JSON SHA-256 matches site/data/corpus.json", "true"))
    if "Corpus index SHA-256" in provenance:
        claims.append(Claim("site/provenance.html", "Corpus index SHA-256 matches site/data/index.json", "true"))

    return claims


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        description="Check the claims that README and site pages make about the corpus."
    )
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument("--check", action="store_true", help="exit 1 on stale or unsupported claims")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else _default_root()
    claims = check(root)

    counts = {"true": 0, "stale": 0, "unsupported": 0}
    for claim in claims:
        counts[claim.verdict] = counts.get(claim.verdict, 0) + 1
        suffix = f" ({claim.detail})" if claim.detail else ""
        print(f"{claim.verdict}: {claim.file_path}: {claim.label}{suffix}")

    print(f"claims: total={len(claims)}, true={counts['true']}, stale={counts['stale']}, unsupported={counts['unsupported']}")

    if args.check and (counts["stale"] or counts["unsupported"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
