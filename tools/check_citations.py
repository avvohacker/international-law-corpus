#!/usr/bin/env python3
"""
Check citations to the Vienna Convention corpus from text and Markdown files.

Usage:
    python tools/check_citations.py [--corpus PATH] [--json] [--fix-hint] FILE...

Each file is scanned for references such as:

    Vienna 1969 art. 41(2)
    art. 41 par. 2
    art. 41.2
    art. 41                     (the article without a paragraph)
    Article 41, paragraph 2

For every reference the tool reports one of three states:

    ok                 the article exists and, when a paragraph is cited, the
                       paragraph exists; the paragraph text is shown
    article missing    the article is not in the corpus
    paragraph missing  the paragraph does not exist, or the article has no
                       numbered paragraphs at all

Exit status: 0 if every reference is ok, 1 if at least one reference is an
error, 2 for usage or file errors.

Paragraph numbers follow the article pages: paragraph n is the n-th top-level
paragraph of the article, anchored as art-<article>-para-<n>. In this corpus
the number printed in the text equals the order of appearance in every
multi-paragraph unit.
"""

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

sys.path.insert(0, str(HERE))

from build_site import PARA_MARKER_RE, split_paragraphs  # noqa: E402

DEFAULT_CORPUS = REPO_ROOT / "vienna-1969" / "units.jsonl"

STATE_OK = "ok"
STATE_ARTICLE_MISSING = "article missing"
STATE_PARAGRAPH_MISSING = "paragraph missing"

NUMBER = r"\d{1,3}"
ARTICLE_WORD = r"art(?:icle)?\.?"

# Recognised citation forms. The instrument prefix is optional, so both
# "Vienna 1969 art. 41(2)" and "art. 41(2)" match. The paragraph may be given
# in parentheses, after a period on the same line, or with
# "par."/"para."/"paragraph". The period form stays on one line: a number
# that starts the next line is a footnote or paragraph number, not a
# paragraph of the article.
CITATION_RE = re.compile(
    rf"(?P<prefix>\bvienna(?:\s+convention)?\s+1969\s*,?\s*)?"
    rf"\b{ARTICLE_WORD}\s*(?P<article>{NUMBER})"
    rf"(?:\s*(?:"
    rf"\(\s*(?P<paren>{NUMBER})\s*\)"
    rf"|\.[ \t]*(?P<dot>{NUMBER})(?![\d])"
    rf"|(?:,\s*)?par(?:a(?:graph)?)?\.?\s*(?P<word>{NUMBER})(?![\d])"
    rf"))?",
    re.IGNORECASE,
)

EXCERPT_LENGTH = 160


def load_corpus(path: Path) -> dict[str, str]:
    """Return {article: text} for a units.jsonl file."""
    if not path.is_file():
        print(f"corpus not found: {path}", file=sys.stderr)
        sys.exit(2)
    corpus: dict[str, str] = {}
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                print(
                    f"invalid JSON on line {line_no} of {path}: {exc}",
                    file=sys.stderr,
                )
                sys.exit(2)
            article = record.get("article", "")
            if article:
                corpus[article] = record.get("text", "")
    return corpus


def article_span(corpus: dict[str, str]) -> str:
    numbers = sorted(int(a) for a in corpus if a.isdigit())
    if not numbers:
        return "no numbered articles (only preamble and annex)"
    return f"articles {numbers[0]}..{numbers[-1]}, plus preamble and annex"


def has_numbered_paragraphs(text: str) -> bool:
    return any(PARA_MARKER_RE.match(line) for line in text.split("\n"))


def excerpt(text: str) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= EXCERPT_LENGTH:
        return collapsed
    return collapsed[: EXCERPT_LENGTH - 3].rstrip() + "..."


def find_references(text: str) -> list[dict]:
    """Return every recognised citation in text with its source position."""
    references = []
    for match in CITATION_RE.finditer(text):
        paragraph = match.group("paren") or match.group("dot") or match.group("word")
        start = match.start()
        line = text.count("\n", 0, start) + 1
        column = start - text.rfind("\n", 0, start)
        references.append(
            {
                "raw": match.group(0).strip(),
                "article": match.group("article"),
                "paragraph": int(paragraph) if paragraph else None,
                "line": line,
                "column": column,
            }
        )
    return references


def check_reference(
    reference: dict, corpus: dict[str, str], with_fix_hint: bool
) -> dict:
    """Classify one reference as ok, article missing or paragraph missing."""
    article = reference["article"]
    result = {
        "raw": reference["raw"],
        "article": article,
        "paragraph": reference["paragraph"],
        "line": reference["line"],
        "column": reference["column"],
        "state": STATE_OK,
        "anchor": None,
        "excerpt": "",
        "message": "",
        "fix_hint": None,
    }

    if article not in corpus:
        result["state"] = STATE_ARTICLE_MISSING
        result["message"] = (
            f"article {article} is not in the corpus ({article_span(corpus)})"
        )
        return result

    text = corpus[article]
    paragraphs = split_paragraphs(text)
    count = len(paragraphs)
    numbered = has_numbered_paragraphs(text)
    paragraph = reference["paragraph"]

    if paragraph is None:
        result["excerpt"] = excerpt(paragraphs[0])
        if numbered:
            result["message"] = f"article {article} exists ({count} paragraphs)"
        else:
            result["message"] = (
                f"article {article} exists (one block, no numbered paragraphs)"
            )
        return result

    if not numbered:
        result["state"] = STATE_PARAGRAPH_MISSING
        result["message"] = (
            f"article {article} has no numbered paragraphs: the whole article "
            f"is one block (anchor art-{article}-para-1)"
        )
        if with_fix_hint:
            result["fix_hint"] = (
                f"cite art. {article} without a paragraph; its text is at "
                f"anchor art-{article}-para-1"
            )
        return result

    if not 1 <= paragraph <= count:
        result["state"] = STATE_PARAGRAPH_MISSING
        result["message"] = (
            f"article {article} has {count} paragraphs (1..{count}); "
            f"paragraph {paragraph} does not exist"
        )
        if with_fix_hint:
            result["fix_hint"] = (
                f"cite a paragraph in 1..{count} (for example "
                f"art. {article}({count})) or the article without a "
                f"paragraph: art. {article}"
            )
        return result

    result["anchor"] = f"art-{article}-para-{paragraph}"
    result["excerpt"] = excerpt(paragraphs[paragraph - 1])
    result["message"] = (
        f"article {article}, paragraph {paragraph} of {count} "
        f"(anchor art-{article}-para-{paragraph})"
    )
    return result


def display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def build_payload(
    files: list[Path], corpus_path: Path, corpus: dict[str, str], with_fix_hint: bool
) -> dict:
    references = []
    unreadable = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            unreadable.append((path, exc))
            continue
        for reference in find_references(text):
            result = check_reference(reference, corpus, with_fix_hint)
            result["file"] = display_path(path)
            references.append(result)

    if unreadable:
        for path, exc in unreadable:
            print(f"cannot read {path}: {exc}", file=sys.stderr)
        sys.exit(2)

    ok = sum(1 for r in references if r["state"] == STATE_OK)
    article_missing = sum(
        1 for r in references if r["state"] == STATE_ARTICLE_MISSING
    )
    paragraph_missing = sum(
        1 for r in references if r["state"] == STATE_PARAGRAPH_MISSING
    )
    summary = {
        "files": len(files),
        "references": len(references),
        "ok": ok,
        "article_missing": article_missing,
        "paragraph_missing": paragraph_missing,
        "errors": len(references) - ok,
    }
    return {
        "corpus": display_path(corpus_path),
        "files": [display_path(p) for p in files],
        "references": references,
        "summary": summary,
    }


def print_human(payload: dict, with_fix_hint: bool) -> None:
    for reference in payload["references"]:
        location = (
            f"{reference['file']}:{reference['line']}:{reference['column']}"
        )
        line = (
            f"{location}  {reference['state']:<17}  {reference['raw']}  "
            f"{reference['message']}"
        )
        if reference["excerpt"]:
            line += f": {reference['excerpt']}"
        print(line)
        if with_fix_hint and reference["fix_hint"]:
            print(f"    fix hint: {reference['fix_hint']}")
    summary = payload["summary"]
    print()
    print(
        f"{summary['files']} file(s), {summary['references']} reference(s): "
        f"{summary['ok']} ok, {summary['article_missing']} article missing, "
        f"{summary['paragraph_missing']} paragraph missing"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Check citations to the Vienna Convention corpus in text and "
            "Markdown files."
        ),
        epilog=(
            "Exit status: 0 every reference is ok, 1 at least one error, "
            "2 usage or file error."
        ),
    )
    parser.add_argument("files", nargs="+", metavar="FILE", help="text or Markdown file to scan")
    parser.add_argument(
        "--corpus",
        default=str(DEFAULT_CORPUS),
        metavar="PATH",
        help=f"units.jsonl to check against (default: {display_path(DEFAULT_CORPUS)})",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="print the result as JSON for other tools",
    )
    parser.add_argument(
        "--fix-hint",
        action="store_true",
        help="suggest the correct form when the paragraph does not exist",
    )
    args = parser.parse_args(argv)

    corpus_path = Path(args.corpus)
    files = [Path(f) for f in args.files]
    corpus = load_corpus(corpus_path)
    payload = build_payload(files, corpus_path, corpus, args.fix_hint)

    if args.as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print_human(payload, args.fix_hint)

    return 1 if payload["summary"]["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
