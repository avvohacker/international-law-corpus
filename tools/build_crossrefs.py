#!/usr/bin/env python3
"""
Build one cross-reference graph per instrument: corpus/crossrefs.json for
vienna-1969 and corpus/crossrefs-state-responsibility-2001.json for
state-responsibility-2001.

Usage:
    python tools/build_crossrefs.py --all     write both output files
    python tools/build_crossrefs.py --all --check
                                            compare the committed files with
                                            fresh extractions
    python tools/build_crossrefs.py --instrument NAME
    python tools/build_crossrefs.py --corpus PATH --output PATH

The reading is done by ``tools/citations.py``, the same module that
``check_citations.py`` uses, so the two tools cannot recognise different
forms. The forms are listed in that module and include:

    article 62
    articles 19 to 23           (range, expanded to every article)
    articles 49 and 50
    articles 51, 52 and 53
    article 53 or 64            (bare continuation of the article reference)
    article 7, paragraph 2
    paragraph 3 of article 44
    paragraphs 2 or 3 of article 65

A paragraph is attached to a cited article only when the citation names a
single article. After a list or a range, a following ", paragraph 2" is read as
the citing article's own paragraph (for example article 69: "articles 49, 50,
51 or 52, paragraph 2 does not apply"), so it is not attached to each target.

References qualified as "of the Charter" are references to the Charter of the
United Nations, not to this Convention, and are not cross-references.

The article heading "Article 41." is not a reference to itself: the shared
reader returns it as a heading, and this tool skips headings. A target article
that is not in the corpus is reported as an error: it means the reading is
wrong or the text is damaged.

Exit status: 0 on success, 1 if any target is missing or (with --check) the
committed file differs, 2 for usage or file errors.
"""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

sys.path.insert(0, str(HERE))

from build_site import PARA_MARKER_RE  # noqa: E402
from citations import find_references  # noqa: E402

DEFAULT_OUTPUT = REPO_ROOT / "corpus" / "crossrefs.json"

INSTRUMENTS = {
    "vienna-1969": (
        REPO_ROOT / "vienna-1969" / "units.jsonl",
        REPO_ROOT / "corpus" / "crossrefs.json",
    ),
    "state-responsibility-2001": (
        REPO_ROOT / "state-responsibility-2001" / "units.jsonl",
        REPO_ROOT / "corpus" / "crossrefs-state-responsibility-2001.json",
    ),
}


def normalize(text: str) -> str:
    """Collapse line breaks and repeated spaces for the heading title."""
    return re.sub(r"\s+", " ", text).strip()


def uppercase_ratio(line: str) -> float:
    letters = [character for character in line if character.isalpha()]
    if not letters:
        return 1.0
    return sum(1 for character in letters if character.isupper()) / len(letters)


def split_heading(text: str) -> tuple[str, str]:
    """Split a unit into its article heading and the text that follows.

    The heading is the "Article N." line plus the upper-case title lines that
    follow it. The body starts at the first paragraph marker or the first line
    that reads as ordinary sentence case. This is segmentation, not citation
    parsing: the citation forms are read by tools/citations.py.
    """
    lines = text.split("\n")
    start = None
    for index, line in enumerate(lines):
        if re.match(r"^\s*Article\b", line):
            start = index
            break
    if start is None:
        return "", text
    end = start + 1
    while end < len(lines):
        stripped = lines[end].strip()
        if not stripped:
            end += 1
            continue
        if PARA_MARKER_RE.match(lines[end]):
            break
        if uppercase_ratio(stripped) < 0.6:
            break
        end += 1
    return "\n".join(lines[start:end]), "\n".join(lines[end:])


def extract(text: str, source: str) -> list[dict]:
    """Return the cross-references of one unit, in reading order."""
    heading, body = split_heading(text)
    citations = []
    if heading:
        # The heading line "Article 41." names the unit itself. The title
        # lines may still refer to other articles (article 67 cites 65).
        heading_text = re.sub(
            r"^\s*Article\s+\S+\s*[.,]?\s*", "", normalize(heading), flags=re.IGNORECASE
        )
        citations.extend(
            reference
            for reference in find_references(heading_text)
            if not reference["heading"] and reference["article"] != source
        )
    citations.extend(
        reference for reference in find_references(body) if not reference["heading"]
    )
    return [
        {
            "to": reference["article"],
            "paragraph": reference["paragraph"],
            "text": reference["text"],
            "sentence": reference["sentence"],
        }
        for reference in citations
    ]


def load_corpus(path: Path) -> list[dict]:
    if not path.is_file():
        print(f"corpus not found: {path}", file=sys.stderr)
        sys.exit(2)
    records = []
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                print(f"invalid JSON on line {line_no} of {path}: {exc}", file=sys.stderr)
                sys.exit(2)
    return records


def display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def build(records: list[dict], corpus_path: Path, instrument: str = "vienna-1969") -> dict:
    """Build cross-references for one instrument.

    Article IDs are scoped to this instrument only: a citation to "article 40"
    in state-responsibility-2001 resolves to article 40 of that corpus, not to
    article 40 of vienna-1969. This is what keeps the two graphs separate.
    """
    article_ids = {str(record.get("article", "")) for record in records}
    articles: dict[str, list[dict]] = {}
    invalid: list[dict] = []

    for record in records:
        source = str(record.get("article", ""))
        references = extract(record.get("text", ""), source)
        if not references:
            continue
        for reference in references:
            if reference["to"] not in article_ids:
                invalid.append({"from": source, **reference})
        articles[source] = [
            reference
            for reference in references
            if reference["to"] in article_ids
        ]

    digests = hashlib.sha256(corpus_path.read_bytes()).hexdigest()
    return {
        "instrument": instrument,
        "source": display_path(corpus_path),
        "source_sha256": digests,
        "counts": {
            "references": sum(len(items) for items in articles.values()),
            "articles_with_references": len(articles),
            "invalid": len(invalid),
        },
        "articles": articles,
        "invalid": invalid,
    }


def render(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def run_one(instrument: str, corpus_path: Path, output_path: Path, check: bool) -> int:
    records = load_corpus(corpus_path)
    payload = build(records, corpus_path, instrument)
    rendered = render(payload)

    for reference in payload["invalid"]:
        print(
            f"error: article {reference['from']} cites article "
            f"{reference['to']}, which is not in the corpus: "
            f"{reference['sentence']}",
            file=sys.stderr,
        )

    if check:
        if not output_path.is_file():
            print(f"missing {display_path(output_path)}; run tools/build_crossrefs.py",
                  file=sys.stderr)
            return 1
        committed = output_path.read_text(encoding="utf-8")
        if committed != rendered:
            print(
                f"{display_path(output_path)} is stale: it differs from a fresh "
                f"extraction of {display_path(corpus_path)}.",
                file=sys.stderr,
            )
            return 1
        print(f"{display_path(output_path)} is aligned with {instrument}.")
        return 1 if payload["invalid"] else 0

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")
    counts = payload["counts"]
    print(
        f"{display_path(output_path)}: {counts['references']} references across "
        f"{counts['articles_with_references']} articles, {counts['invalid']} invalid."
    )
    return 1 if payload["invalid"] else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract internal article cross-references from the corpus.",
        epilog=(
            "Exit status: 0 success, 1 a missing target article or (with "
            "--check) a stale output file, 2 usage or file error."
        ),
    )
    parser.add_argument("--instrument", default="", metavar="NAME",
                        help="instrument to read (default: vienna-1969)")
    parser.add_argument("--all", action="store_true",
                        help="process every instrument in INSTRUMENTS")
    parser.add_argument("--corpus", default="", metavar="PATH",
                        help="units.jsonl to read (overrides the per-instrument path)")
    parser.add_argument("--output", default="", metavar="PATH",
                        help="JSON file to write (overrides the per-instrument path)")
    parser.add_argument("--check", action="store_true",
                        help="compare the committed output with a fresh extraction")
    args = parser.parse_args(argv)

    if args.all:
        status = 0
        for name, (corpus_path, output_path) in INSTRUMENTS.items():
            status |= run_one(name, corpus_path, output_path, args.check)
        return status

    name = args.instrument or "vienna-1969"
    if name not in INSTRUMENTS:
        print(f"error: unknown instrument {name!r}", file=sys.stderr)
        return 2
    corpus_path, output_path = INSTRUMENTS[name]
    if args.corpus:
        corpus_path = Path(args.corpus)
    if args.output:
        output_path = Path(args.output)
    return run_one(name, corpus_path, output_path, args.check)


if __name__ == "__main__":
    sys.exit(main())
