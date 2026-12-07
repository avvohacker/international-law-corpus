#!/usr/bin/env python3
"""
Check citations to the Vienna Convention corpus from text and Markdown files.

Usage:
    python tools/check_citations.py [--corpus PATH] [--defects PATH]
                                     [--json] [--fix-hint] [--strict-defects] FILE...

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

A line that contains only an article heading is not a citation: it is
reported separately as "excluded as heading" and does not affect the exit
status. The citation forms are read by tools/citations.py, shared with
build_crossrefs.py.

When a reference targets an article or paragraph with an entry in
corpus/text-defects.json, the result also gets a "text defect at this
passage" warning. A warning is not an error: it does not change the
reference state or the exit status. With --strict-defects, warnings are
also treated as a failure for the exit status.

Exit status: 0 if every reference is ok and, with --strict-defects, no
warning was emitted; 1 if at least one reference is an error or a warning is
strict; 2 for usage or file errors.

Paragraph numbers follow the article pages: paragraph n is the n-th top-level
paragraph of the article, anchored as art-<article>-para-<n>. In this corpus
the number printed in the text equals the order of appearance in every
multi-paragraph unit.
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

sys.path.insert(0, str(HERE))

from build_site import PARA_MARKER_RE, split_paragraphs  # noqa: E402
from citations import find_references  # noqa: E402

DEFAULT_CORPUS = REPO_ROOT / "vienna-1969" / "units.jsonl"
DEFAULT_DEFECTS = REPO_ROOT / "corpus" / "text-defects.json"

STATE_OK = "ok"
STATE_ARTICLE_MISSING = "article missing"
STATE_PARAGRAPH_MISSING = "paragraph missing"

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


def load_defects(path: Path) -> list[dict]:
    """Return the registered text defects, or exit 2 if the register is bad."""
    if not path.is_file():
        print(f"defect register not found: {path}", file=sys.stderr)
        sys.exit(2)
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"cannot read defect register {path}: {exc}", file=sys.stderr)
        sys.exit(2)
    if not isinstance(document, dict):
        print(f"defect register {path} must contain an object", file=sys.stderr)
        sys.exit(2)
    defects = document.get("defects")
    if not isinstance(defects, list):
        print(f"defect register {path} has no defects array", file=sys.stderr)
        sys.exit(2)
    for position, defect in enumerate(defects, start=1):
        if not isinstance(defect, dict):
            print(
                f"defect register {path}: defect {position} is not an object",
                file=sys.stderr,
            )
            sys.exit(2)
        if not str(defect.get("article", "")):
            print(
                f"defect register {path}: defect {position} has no article",
                file=sys.stderr,
            )
            sys.exit(2)
        if defect.get("status") not in ("certain", "inferred"):
            print(
                f"defect register {path}: defect {position} has an invalid status",
                file=sys.stderr,
            )
            sys.exit(2)
        if not str(defect.get("type", "")):
            print(
                f"defect register {path}: defect {position} has no type",
                file=sys.stderr,
            )
            sys.exit(2)
    return defects


def matching_defects(reference: dict, defects: list[dict]) -> list[dict]:
    """Return registered defects that overlap the cited passage.

    An article-only reference covers every paragraph of that article. A
    paragraph reference covers that paragraph and any article-level defect on
    the article itself. Defects on other paragraphs of the same article do not
    match a paragraph-specific reference.
    """
    article = str(reference["article"])
    paragraph = reference["paragraph"]
    matched = []
    for defect in defects:
        if str(defect.get("article", "")) != article:
            continue
        defect_paragraph = defect.get("paragraph")
        if (
            defect_paragraph is None
            or paragraph is None
            or defect_paragraph == paragraph
        ):
            matched.append(defect)
    return matched


def make_warning(reference: dict, defects: list[dict]) -> dict:
    """Build a warning with the reference schema and defect details."""
    warning = dict(reference)
    warning["warning"] = "text defect at this passage"
    warning["message"] = "text defect at this passage"
    warning["defect_type"] = defects[0]["type"]
    warning["defect_status"] = defects[0]["status"]
    warning["defects"] = [
        {
            "id": defect.get("id"),
            "type": defect.get("type"),
            "status": defect.get("status"),
            "article": defect.get("article"),
            "paragraph": defect.get("paragraph"),
            "anchor": defect.get("anchor"),
            "exact": defect.get("exact", ""),
            "should_say": defect.get("should_say", ""),
        }
        for defect in defects
    ]
    return warning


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


def check_reference(
    reference: dict, corpus: dict[str, str], with_fix_hint: bool
) -> dict:
    """Classify one reference as ok, article missing or paragraph missing."""
    article = reference["article"]
    result = {
        "raw": reference["text"],
        "article": article,
        "paragraph": reference["paragraph"],
        "subparagraph": reference["subparagraph"],
        "range": reference["range"],
        "sentence": reference["sentence"],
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
    files: list[Path],
    corpus_path: Path,
    corpus: dict[str, str],
    with_fix_hint: bool,
    defects: list[dict],
    defects_path: Path,
    strict_defects: bool,
) -> dict:
    references = []
    warnings = []
    excluded = []
    unreadable = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            unreadable.append((path, exc))
            continue
        for reference in find_references(text):
            if reference["heading"]:
                excluded.append(
                    {
                        "file": display_path(path),
                        "line": reference["line"],
                        "column": reference["column"],
                        "article": reference["article"],
                        "text": reference["text"],
                    }
                )
                continue
            result = check_reference(reference, corpus, with_fix_hint)
            result["file"] = display_path(path)
            references.append(result)
            matched = matching_defects(reference, defects)
            if matched:
                warnings.append(make_warning(result, matched))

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
    warnings_certain = sum(
        1
        for warning in warnings
        if any(defect["status"] == "certain" for defect in warning["defects"])
    )
    warnings_inferred = sum(
        1
        for warning in warnings
        if any(defect["status"] == "inferred" for defect in warning["defects"])
    )
    summary = {
        "files": len(files),
        "references": len(references),
        "ok": ok,
        "article_missing": article_missing,
        "paragraph_missing": paragraph_missing,
        "excluded_headings": len(excluded),
        "errors": len(references) - ok,
        "warnings": len(warnings),
        "warnings_certain": warnings_certain,
        "warnings_inferred": warnings_inferred,
    }
    return {
        "corpus": display_path(corpus_path),
        "defects": display_path(defects_path),
        "strict_defects": strict_defects,
        "files": [display_path(p) for p in files],
        "references": references,
        "warnings": warnings,
        "excluded": excluded,
        "summary": summary,
    }


def print_human(payload: dict, with_fix_hint: bool) -> None:
    warnings_by_location: dict[tuple, list[dict]] = {}
    for warning in payload["warnings"]:
        key = (
            warning["file"],
            warning["line"],
            warning["column"],
            warning["raw"],
            warning["article"],
            warning["paragraph"],
        )
        warnings_by_location.setdefault(key, []).append(warning)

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
        key = (
            reference["file"],
            reference["line"],
            reference["column"],
            reference["raw"],
            reference["article"],
            reference["paragraph"],
        )
        for warning in warnings_by_location.get(key, []):
            details = "; ".join(
                f"{defect['type']} ({defect['status']})"
                for defect in warning["defects"]
            )
            print(f"    text defect at this passage: {details}")
    if payload["excluded"]:
        print()
        print("excluded as heading:")
        for item in payload["excluded"]:
            print(
                f"{item['file']}:{item['line']}:{item['column']}  {item['text']}"
            )
    summary = payload["summary"]
    print()
    message = (
        f"{summary['files']} file(s), {summary['references']} reference(s): "
        f"{summary['ok']} ok, {summary['article_missing']} article missing, "
        f"{summary['paragraph_missing']} paragraph missing"
    )
    if summary["excluded_headings"]:
        message += f", {summary['excluded_headings']} excluded as heading"
    if summary["warnings"]:
        message += f", {summary['warnings']} text-defect warning(s)"
    print(message)
    if payload["strict_defects"] and summary["warnings"]:
        print("strict-defects: warning(s) treated as failure")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Check citations to the Vienna Convention corpus in text and "
            "Markdown files."
        ),
        epilog=(
            "Exit status: 0 every reference is ok, 1 at least one error or a "
            "strict text-defect warning, 2 usage or file error."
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
        "--defects",
        default=str(DEFAULT_DEFECTS),
        metavar="PATH",
        help=(
            "text-defect register to check against "
            f"(default: {display_path(DEFAULT_DEFECTS)})"
        ),
    )
    parser.add_argument(
        "--fix-hint",
        action="store_true",
        help="suggest the correct form when the paragraph does not exist",
    )
    parser.add_argument(
        "--strict-defects",
        action="store_true",
        help="make a text-defect warning fail the exit status",
    )
    args = parser.parse_args(argv)

    corpus_path = Path(args.corpus)
    defects_path = Path(args.defects)
    files = [Path(f) for f in args.files]
    corpus = load_corpus(corpus_path)
    defects = load_defects(defects_path)
    payload = build_payload(
        files,
        corpus_path,
        corpus,
        args.fix_hint,
        defects,
        defects_path,
        args.strict_defects,
    )

    if args.as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print_human(payload, args.fix_hint)

    strict_failure = args.strict_defects and payload["summary"]["warnings"]
    return 1 if payload["summary"]["errors"] or strict_failure else 0


if __name__ == "__main__":
    sys.exit(main())
