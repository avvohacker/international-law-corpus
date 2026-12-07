#!/usr/bin/env python3
"""
Build corpus/crossrefs.json: every internal reference from one article to
another in the corpus text.

Usage:
    python tools/build_crossrefs.py             write corpus/crossrefs.json
    python tools/build_crossrefs.py --check     compare the committed file with
                                                a fresh extraction
    python tools/build_crossrefs.py --corpus PATH --output PATH

Recognised forms, all as printed in the text:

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

Nothing is interpreted: the tool records the article, the paragraph when the
text declares one, the citation as printed, and the sentence that contains it.
The article heading "Article 41." is not a reference to itself and is skipped.
A target article that is not in the corpus is reported as an error: it means
the reading is wrong or the text is damaged.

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

DEFAULT_CORPUS = REPO_ROOT / "vienna-1969" / "units.jsonl"
DEFAULT_OUTPUT = REPO_ROOT / "corpus" / "crossrefs.json"

NUMBER = r"\d{1,3}"
# "article" and "articles", tolerant of the line-break splits of the source
# extraction ("ar ticles", "arti cles").
ARTICLE_TOKEN = r"ar\s*ti\s*cles?"

GROUP_RE = re.compile(
    rf"\b(?P<token>{ARTICLE_TOKEN})\s+(?P<first>{NUMBER})"
    rf"(?:\s+(?:to|through)\s+(?P<last>{NUMBER}))?"
    rf"(?P<rest>(?:\s*(?:,|and|or)\s*{NUMBER}"
    rf"(?:\s+(?:to|through)\s*{NUMBER})?)*)",
    re.IGNORECASE,
)
PARAGRAPHS_BEFORE_RE = re.compile(
    rf"\bparagraphs?\s+(?P<paragraphs>{NUMBER}"
    rf"(?:\s*(?:,|and|or)\s*{NUMBER})*)\s+of\s*$",
    re.IGNORECASE,
)
PARAGRAPHS_AFTER_RE = re.compile(
    rf"^\s*,?\s*paragraphs?\s+(?P<paragraph>{NUMBER})(?![\d])",
    re.IGNORECASE,
)
CHARTER_RE = re.compile(r"^\s+of\s+(?:the\s+)?Charter\b", re.IGNORECASE)
RANGE_RE = re.compile(
    rf"^({NUMBER})(?:\s+(?:to|through)\s+({NUMBER}))?$", re.IGNORECASE
)
REST_SEPARATOR_RE = re.compile(r"\s*(?:,|and|or)\s*", re.IGNORECASE)


def normalize(text: str) -> str:
    """Collapse the source line breaks and repeated spaces for matching."""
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
    that reads as ordinary sentence case. Preamble and annex have no heading.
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


def sentence_at(section: str, start: int) -> str:
    """Return the sentence of section that contains the character position."""
    left = 0
    for boundary in re.finditer(r"[.!?]\s", section[:start]):
        left = boundary.end()
    end_match = re.search(r"[.!?](\s|$)", section[start:])
    right = start + end_match.end() if end_match else len(section)
    return section[left:right].strip()


def expand_targets(match: re.Match) -> list[int]:
    first = int(match.group("first"))
    if match.group("last"):
        targets = list(range(first, int(match.group("last")) + 1))
    else:
        targets = [first]
    rest = (match.group("rest") or "").strip(" ,")
    if rest:
        for part in REST_SEPARATOR_RE.split(rest):
            piece = RANGE_RE.match(part)
            if not piece:
                continue
            if piece.group(2):
                targets.extend(range(int(piece.group(1)), int(piece.group(2)) + 1))
            else:
                targets.append(int(piece.group(1)))
    return targets


def references_in(section: str) -> list[dict]:
    """Return the citations in one normalized section, in reading order."""
    references = []
    for match in GROUP_RE.finditer(section):
        after = section[match.end():]
        if CHARTER_RE.match(after):
            continue

        targets = expand_targets(match)
        paragraphs: list[int] = []
        citation_start, citation_end = match.start(), match.end()

        before_start = max(0, match.start() - 40)
        before = section[before_start:match.start()]
        before_match = PARAGRAPHS_BEFORE_RE.search(before)
        if before_match:
            paragraphs = [
                int(number) for number in re.findall(NUMBER, before_match.group("paragraphs"))
            ]
            citation_start = before_start + before_match.start()
        else:
            after_match = PARAGRAPHS_AFTER_RE.match(after)
            # After a list or a range, the paragraph belongs to the citing
            # article, not to every cited article: do not attach it.
            if after_match and len(targets) == 1:
                paragraphs = [int(after_match.group("paragraph"))]
                citation_end = match.end() + after_match.end()

        citation = section[citation_start:citation_end].strip()
        sentence = sentence_at(section, match.start())
        for paragraph in paragraphs or [None]:
            for target in targets:
                references.append(
                    {
                        "to": str(target),
                        "paragraph": paragraph,
                        "text": citation,
                        "sentence": sentence,
                    }
                )
    return references


def extract(text: str, article_id: str) -> list[dict]:
    heading, body = split_heading(text)
    references = []
    if heading:
        # The heading line "Article 41." names the unit itself, not a reference.
        heading_text = re.sub(
            r"^\s*Article\s+\S+\s*[.,]?\s*", "", normalize(heading), flags=re.IGNORECASE
        )
        references.extend(
            reference
            for reference in references_in(heading_text)
            if reference["to"] != article_id
        )
    references.extend(references_in(normalize(body)))
    return references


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


def build(records: list[dict], corpus_path: Path) -> dict:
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
        "instrument": "vienna-1969",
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Extract internal article cross-references from the corpus.",
        epilog=(
            "Exit status: 0 success, 1 a missing target article or (with "
            "--check) a stale corpus/crossrefs.json, 2 usage or file error."
        ),
    )
    parser.add_argument(
        "--corpus",
        default=str(DEFAULT_CORPUS),
        metavar="PATH",
        help=f"units.jsonl to read (default: {display_path(DEFAULT_CORPUS)})",
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT),
        metavar="PATH",
        help=f"JSON file to write (default: {display_path(DEFAULT_OUTPUT)})",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="compare the committed output with a fresh extraction",
    )
    args = parser.parse_args(argv)

    corpus_path = Path(args.corpus)
    output_path = Path(args.output)
    records = load_corpus(corpus_path)
    payload = build(records, corpus_path)
    rendered = render(payload)

    for reference in payload["invalid"]:
        print(
            f"error: article {reference['from']} cites article "
            f"{reference['to']}, which is not in the corpus: "
            f"{reference['sentence']}",
            file=sys.stderr,
        )

    if args.check:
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
            print("Regenerate with: python tools/build_crossrefs.py", file=sys.stderr)
            return 1
        print(f"{display_path(output_path)} is aligned with the corpus.")
        return 1 if payload["invalid"] else 0

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(rendered, encoding="utf-8")
    counts = payload["counts"]
    print(
        f"{display_path(output_path)}: {counts['references']} references across "
        f"{counts['articles_with_references']} articles, {counts['invalid']} invalid."
    )
    return 1 if payload["invalid"] else 0


if __name__ == "__main__":
    sys.exit(main())
