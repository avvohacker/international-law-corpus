#!/usr/bin/env python3
"""
Query the corpus (JSONL) from the command line.

Usage:
    python tools/query.py [--instrument NAME] <article|article.paragraph|search> [words...] [--cite]

      --instrument NAME   instrument slug: vienna-1969 (default) or
                         state-responsibility-2001; the corpus is then
                         the units.jsonl of that instrument
      article            article id: "preamble", "1".."85", "annex"
      article.paragraph  article id and paragraph number, for example "41.2":
                         the second top-level paragraph, anchor art-41-para-2
      search             one or more words; units whose text contains ALL words
                         are printed
      --cite             print only the citation URL for the selection: the
                         article page, or the paragraph anchor within it

A corpus path may also be given instead of --instrument: the first
positional argument is then a path to units.jsonl, and the instrument is
read from corpus/manifest.json.

Paragraphs are split by tools/build_site.py, so a paragraph number here is the
same paragraph the article page anchors. Anchors are numbered by order of
appearance, not by the number printed in the text.

Prints the matching unit(s) as JSON (article, text, source), one per line,
followed by a blank line. Paragraph mode prints the paragraph with its anchor.
Multiple matches (search) are printed in corpus order. Article mode also adds
the instrument, the title and the canonical URL of the article page.
"""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from build_site import CANONICAL_BASE_URL, _unit_title, split_paragraphs  # noqa: E402


def load_corpus(path: str) -> list[dict]:
    path = Path(path)
    if not path.is_file():
        sys.exit(f"corpus not found: {path}")
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.rstrip("\n")
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                sys.exit(f"invalid JSON on line {line_no} of {path}: {exc}")
    return rows


VALID_ARTICLES = {"preamble"} | {str(n) for n in range(1, 86)} | {"annex"}

PARAGRAPH_REF_RE = re.compile(r"^([0-9]+)\.([0-9]+)$")


def by_article(rows: list[dict], article: str) -> list[dict]:
    if article not in VALID_ARTICLES:
        sys.exit(
            f"unknown article: {article!r}. "
            f"Expected one of: preamble, 1..85, annex"
        )
    out = [r for r in rows if r.get("article") == article]
    if not out:
        # article valid but absent from this corpus
        return out
    return out


def by_words(rows: list[dict], words: list[str]) -> list[dict]:
    if not words:
        sys.exit("search requires at least one word")
    lower_words = [w.lower() for w in words]
    out = []
    for r in rows:
        text = r.get("text", "")
        if not text:
            continue
        low = text.lower()
        if all(w in low for w in lower_words):
            out.append(r)
    return out


def paragraph_unit(rows: list[dict], article: str, number: int) -> dict:
    """Return one paragraph of an article with its stable anchor."""
    units = by_article(rows, article)
    if not units:
        sys.exit(f"no unit for article {article!r}")
    paragraphs = split_paragraphs(units[0].get("text", ""))
    if not 1 <= number <= len(paragraphs):
        sys.exit(
            f"article {article} has {len(paragraphs)} paragraph(s); "
            f"expected 1..{len(paragraphs)}"
        )
    return {
        "article": article,
        "paragraph": number,
        "anchor": f"art-{article}-para-{number}",
        "text": paragraphs[number - 1],
    }


def instrument_for(corpus_path: Path) -> str:
    """Return the instrument slug for a corpus file.

    The manifest maps each instrument to its corpus path; when the file is not
    registered there, fall back to the name of its containing directory.
    """
    manifest_path = HERE.parent / "corpus" / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        manifest = {}
    target = corpus_path.resolve()
    for inst in manifest.get("instruments", []):
        inst_path = HERE.parent / inst.get("path", "")
        if inst_path.resolve() == target:
            return inst.get("instrument", "")
    return corpus_path.resolve().parent.name


def instrument_path(instrument: str) -> Path:
    """Return the units.jsonl path registered for an instrument slug."""
    manifest_path = HERE.parent / "corpus" / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        sys.exit(f"cannot read {manifest_path}")
    for inst in manifest.get("instruments", []):
        if inst.get("instrument") == instrument:
            return HERE.parent / inst.get("path", "")
    sys.exit(f"unknown instrument: {instrument!r}")


def citation_base_url() -> str:
    """Return the base URL of the published site.

    The address lives in tools/build_site.py (CANONICAL_BASE_URL). If that
    constant is empty, fall back to the site address declared in the manifest
    and say which one is being used.
    """
    if CANONICAL_BASE_URL.strip():
        return CANONICAL_BASE_URL
    manifest_path = HERE.parent / "corpus" / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    base = manifest.get("site_base_url", "")
    if not base:
        sys.exit(
            "CANONICAL_BASE_URL is not set in tools/build_site.py and "
            "corpus/manifest.json has no site_base_url"
        )
    print(
        "note: CANONICAL_BASE_URL is not set in tools/build_site.py; "
        "using site_base_url from corpus/manifest.json",
        file=sys.stderr,
    )
    return base if base.endswith("/") else base + "/"


def citation_url(corpus_path: Path, article: str, number: int | None) -> str:
    url = (
        citation_base_url()
        + instrument_for(corpus_path)
        + "/article-"
        + article
        + ".html"
    )
    if number is not None:
        url += f"#art-{article}-para-{number}"
    return url


def print_unit(unit: dict) -> None:
    print(json.dumps(unit, ensure_ascii=False, sort_keys=True))
    print()  # blank line between units


def usage() -> None:
    sys.exit(
        "usage: python tools/query.py [--instrument NAME] "
        "<article|article.paragraph|search> [words...] [--cite]\n"
        "\n"
        "  article mode:   python tools/query.py --instrument vienna-1969 41\n"
        "  paragraph mode: python tools/query.py --instrument vienna-1969 41.2\n"
        "  citation URL:   python tools/query.py --instrument vienna-1969 41.2 --cite\n"
        "  search mode:    python tools/query.py --instrument vienna-1969 'pacta sunt'\n"
        "\n"
        "A corpus path may also be given instead of --instrument: the first\n"
        "positional argument is then a path to units.jsonl, and the\n"
        "instrument is read from corpus/manifest.json."
    )


def main() -> None:
    argv = sys.argv[1:]
    instrument = "vienna-1969"
    args: list[str] = []
    cite = False
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--instrument":
            index += 1
            if index >= len(argv):
                usage()
            instrument = argv[index]
        elif arg == "--cite":
            cite = True
        else:
            args.append(arg)
        index += 1

    if args and Path(args[0]).is_file():
        # Legacy form: the first positional argument is a corpus path.
        corpus_path = Path(args[0])
        args = args[1:]
    else:
        corpus_path = instrument_path(instrument)
    if not args:
        usage()
    rows = load_corpus(corpus_path)

    second = args[0]

    # Paragraph mode: "41.2" is the second top-level paragraph of article 41.
    para_match = PARAGRAPH_REF_RE.match(second)
    if para_match:
        article, number = para_match.group(1), int(para_match.group(2))
        # Resolve and validate the paragraph before printing a citation: an
        # anchor must not be printed for a paragraph that does not exist.
        paragraph = paragraph_unit(rows, article, number)
        if cite:
            print(citation_url(corpus_path, article, number))
        else:
            print_unit(paragraph)
        return

    # Article mode: second argument is a single article id.
    if second in VALID_ARTICLES:
        units = by_article(rows, second)
        if not units:
            sys.exit(f"article {second!r} not found in this corpus")
        if cite:
            print(citation_url(corpus_path, second, None))
            return
        slug = instrument_for(corpus_path)
        url = citation_url(corpus_path, second, None)
        for u in units:
            out = dict(u)
            out["instrument"] = slug
            out["title"] = _unit_title(second, u.get("text", ""))
            out["url"] = url
            print_unit(out)
        return

    # Search mode: every positional argument is a search word.
    if cite:
        sys.exit("--cite needs an article (41) or an article.paragraph (41.2), "
                 "not a search")
    units = by_words(rows, args)
    if not units:
        print("no unit contains all of: " + " ".join(args), file=sys.stderr)
        sys.exit(0)
    for u in units:
        print_unit(u)


if __name__ == "__main__":
    main()
