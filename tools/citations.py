#!/usr/bin/env python3
"""Read references to the Vienna Convention 1969 from a text.

This module is the single reader used by ``check_citations.py`` and
``build_crossrefs.py``. ``find_references(text)`` returns one record per target
article with:

    form          "article", "range", "list", "paragraph-before" or "heading"
    article       the target article as printed (a string)
    paragraph     the paragraph number, or None
    subparagraph  the sub-paragraph letter, or None
    range         {"first": n, "last": n} when the citation is a range
    text          the citation as printed
    sentence      the sentence of the source that contains it
    line, column  the position of the citation in the source
    heading       True for a line that is only an article heading

Recognised forms:

    article 62
    articles 19 to 23                  (range, one record per article)
    articles 51, 52 and 53             (list, one record per article)
    article 53 or 64                   (list)
    article 7, paragraph 2
    article 7, paragraphs 2 and 3
    paragraph 3 of article 44
    paragraphs 2 or 3 of article 65
    art. 41(2), art. 41.2, art. 41 par. 2
    Vienna 1969 art. 41(2)
    article 41(2)(b)                   (sub-paragraph letter)
    article 77, paragraph (e)          (letter without a paragraph number)
    articles 31(1) and 32(2)           (a paragraph per item)

A line that contains only an article heading ("Article 2", "ARTICLE 31",
"Article 41.") is returned with form "heading" and heading True. A footnote or
paragraph number that starts the next line is not a paragraph of the article:
the period form stays on one line.
"""

import re

NUMBER = r"\d{1,3}"
# "art.", "art", "article", "articles", and the line-break splits of the
# source extraction ("ar ticles", "arti cles").
ARTICLE_TOKEN = r"ar\s*t(?:i\s*cles?)?\.?"

# Only a capitalised heading counts: a lower-case "article 31." alone is a
# citation, not an article heading.
HEADING_RE = re.compile(
    rf"^[ \t]*(?:(?:Vienna|VIENNA)(?:\s+(?:Convention|CONVENTION))?\s+1969\s*,?\s*)?"
    rf"(?:Article|ARTICLE)[ \t]+(?P<article>{NUMBER}[A-Za-z]?)[ \t]*[.,]?[ \t]*$",
    re.MULTILINE,
)
START_RE = re.compile(
    rf"(?P<prefix>\bvienna(?:\s+convention)?\s+1969\s*,?\s*)?"
    rf"(?P<token>\b{ARTICLE_TOKEN})\s*",
    re.IGNORECASE,
)
NUM_RE = re.compile(NUMBER)
PAREN_NUM_RE = re.compile(rf"\(\s*({NUMBER})\s*\)")
DOT_NUM_RE = re.compile(rf"\.[ \t]*({NUMBER})(?![\d])")
SUB_RE = re.compile(r"\(\s*([A-Za-z])\s*\)")
BEFORE_RE = re.compile(
    rf"paragraphs?\s+(?P<paras>{NUMBER}(?:\s*(?:,|and|or)\s*{NUMBER})*)\s+of\s*$",
    re.IGNORECASE,
)
AFTER_RE = re.compile(
    rf"\s*,?\s*(?:par(?:a(?:graph)?)?s?)\.?\s+"
    rf"(?P<body>{NUMBER}(?:\s*(?:,|and|or)\s*{NUMBER})*|\(\s*[A-Za-z]\s*\))",
    re.IGNORECASE,
)
RANGE_RE = re.compile(r"(?:to|through)\b", re.IGNORECASE)
SEPARATOR_RE = re.compile(r"(?:,|\band\b|\bor\b)", re.IGNORECASE)
# A search box may receive a bare article form such as "41", "41(2)",
# "41.2", "41/2" or "41 § 2". The shared reader only recognises forms with
# an article token, so this query-only pattern fills that gap for the search
# index. It does not change the citation scanner used on documents.
BARE_QUERY_RE = re.compile(
    r"^\s*(?P<article>\d{1,3})"
    r"(?:\s*(?:"
    r"\(\s*(?P<paren>\d{1,3})\s*\)"
    r"|[./]\s*(?P<dot>\d{1,3})"
    r"|§\s*(?P<section>\d{1,3})"
    r"))?\s*$"
)
CHARTER_RE = re.compile(r"^\s+of\s+(?:the\s+)?Charter\b", re.IGNORECASE)


def _skip_space(text: str, position: int) -> int:
    while position < len(text) and text[position].isspace():
        position += 1
    return position


def _number(text: str, position: int) -> tuple[int, int] | None:
    match = NUM_RE.match(text, position)
    if not match:
        return None
    return int(match.group(0)), match.end()


def _item(text: str, position: int) -> dict | None:
    """Read one article number with its own paragraph and sub-paragraph."""
    number = _number(text, position)
    if number is None:
        return None
    article, position = number
    paragraph = None
    subparagraph = None

    match = PAREN_NUM_RE.match(text, _skip_space(text, position))
    if match:
        paragraph = int(match.group(1))
        position = match.end()
    else:
        match = DOT_NUM_RE.match(text, position)
        if match:
            paragraph = int(match.group(1))
            position = match.end()

    match = SUB_RE.match(text, position)
    if match:
        subparagraph = match.group(1)
        position = match.end()

    return {
        "article": article,
        "paragraph": paragraph,
        "subparagraph": subparagraph,
        "end": position,
    }


def _expand_range(first: int, last: int) -> list[int]:
    low, high = sorted((first, last))
    return list(range(low, high + 1))


def _abbreviation(text: str, dot: int) -> bool:
    """True when the period at dot closes a known abbreviation."""
    word = re.search(r"([A-Za-z]+)$", text[max(0, dot - 6):dot])
    return bool(word and word.group(1).lower() in {"art", "arts", "par", "para", "p", "pp"})


def _sentence(text: str, start: int) -> str:
    """Return the sentence of text that contains the character position."""
    left = 0
    for boundary in re.finditer(r"[.!?]\s", text[:start]):
        if not _abbreviation(text, boundary.start()):
            left = boundary.end()
    right = len(text)
    for boundary in re.finditer(r"[.!?](?:\s|$)", text[start:]):
        if not _abbreviation(text, start + boundary.start()):
            right = start + boundary.end()
            break
    return " ".join(text[left:right].split())


def _position(text: str, start: int) -> tuple[int, int]:
    line = text.count("\n", 0, start) + 1
    column = start - text.rfind("\n", 0, start)
    return line, column


def _heading_record(match: re.Match, text: str) -> dict:
    line, column = _position(text, match.start())
    printed = " ".join(match.group(0).split())
    return {
        "form": "heading",
        "article": match.group("article"),
        "paragraph": None,
        "subparagraph": None,
        "range": None,
        "text": printed,
        "sentence": printed,
        "line": line,
        "column": column,
        "heading": True,
        "_start": match.start(),
        "_end": match.end(),
    }


def _parse_citation(text: str, start: int, position: int) -> list[dict]:
    """Read the citation that starts at start and whose token ends at position."""
    first = _item(text, position)
    if first is None:
        return []

    items = [first]
    range_info = None
    end = first["end"]

    after_range = _skip_space(text, end)
    range_match = RANGE_RE.match(text, after_range)
    if range_match:
        second_start = _skip_space(text, range_match.end())
        second = _item(text, second_start)
        if second is not None:
            range_info = (first["article"], second["article"])
            end = second["end"]

    while True:
        separator_start = _skip_space(text, end)
        separator = SEPARATOR_RE.match(text, separator_start)
        if not separator:
            break
        item_start = _skip_space(text, separator.end())
        item = _item(text, item_start)
        if item is None:
            break
        items.append(item)
        end = item["end"]

    before_start = max(0, start - 80)
    before = text[before_start:start]
    before_match = BEFORE_RE.search(before)
    paragraphs_before: list[int] = []
    citation_start = start
    if before_match:
        paragraphs_before = [
            int(number) for number in NUM_RE.findall(before_match.group("paras"))
        ]
        citation_start = before_start + before_match.start()

    after_paragraphs: list[int] = []
    after_subparagraph = None
    if range_info is None and len(items) == 1:
        after_start = _skip_space(text, end)
        after_match = AFTER_RE.match(text, after_start)
        if after_match:
            body = after_match.group("body")
            if body.lstrip().startswith("("):
                letter = re.search(r"[A-Za-z]", body)
                after_subparagraph = letter.group(0) if letter else None
            else:
                after_paragraphs = [
                    int(number) for number in NUM_RE.findall(body)
                ]
            end = after_match.end()

    targets: list[tuple[int, int | None, str | None]] = []
    if range_info is not None:
        targets.extend(
            (article, None, None)
            for article in _expand_range(*range_info)
        )
        targets.extend(
            (item["article"], item["paragraph"], item["subparagraph"])
            for item in items[1:]
        )
    else:
        targets = [
            (item["article"], item["paragraph"], item["subparagraph"])
            for item in items
        ]

    if paragraphs_before:
        expanded = [
            (article, paragraph, None)
            for paragraph in paragraphs_before
            for article, _, _ in targets
        ]
        form = "paragraph-before"
    elif after_paragraphs:
        expanded = [
            (targets[0][0], paragraph, after_subparagraph)
            for paragraph in after_paragraphs
        ]
        form = "article"
    elif after_subparagraph is not None and len(targets) == 1:
        expanded = [
            (targets[0][0], targets[0][1], after_subparagraph)
        ]
        form = "article"
    else:
        expanded = targets
        if range_info is not None:
            form = "range"
        elif len(targets) > 1:
            form = "list"
        else:
            form = "article"

    # "Article 103 of the Charter" is the Charter of the United Nations, not
    # this Convention. The old cross-reference reader skipped it; the shared
    # reader skips it for both tools.
    if CHARTER_RE.match(text[end:]):
        return []

    printed = " ".join(text[citation_start:end].split())
    sentence = _sentence(text, citation_start)
    line, column = _position(text, citation_start)
    range_value = (
        {"first": range_info[0], "last": range_info[1]}
        if range_info is not None
        else None
    )

    records = []
    for article, paragraph, subparagraph in expanded:
        records.append(
            {
                "form": form,
                "article": str(article),
                "paragraph": paragraph,
                "subparagraph": subparagraph,
                "range": range_value,
                "text": printed,
                "sentence": sentence,
                "line": line,
                "column": column,
                "heading": False,
                "_start": citation_start,
                "_end": end,
            }
        )
    return records


def find_search_references(text: str) -> list[dict]:
    """Read a search query, including the bare form "41(2)" or "41".

    Standard citation forms are delegated to ``find_references``. A whole
    query that is just an article number, optionally followed by a paragraph
    in parentheses, is returned as one article record. This is for the site
    search index; it does not change the citation scanner used on documents.
    """
    records = find_references(text)
    if records:
        return records
    match = BARE_QUERY_RE.fullmatch(text)
    if not match:
        return []
    article = match.group("article")
    paragraph_text = next(
        (
            value
            for value in (
                match.group("paren"),
                match.group("dot"),
                match.group("section"),
            )
            if value is not None
        ),
        None,
    )
    paragraph = int(paragraph_text) if paragraph_text is not None else None
    printed = " ".join(text.split())
    return [
        {
            "form": "article",
            "article": article,
            "paragraph": paragraph,
            "subparagraph": None,
            "range": None,
            "text": printed,
            "sentence": printed,
            "line": 1,
            "column": 1,
            "heading": False,
        }
    ]


def search_aliases(article: str, paragraph: int | None = None) -> list[str]:
    """Return validated query forms for one article or paragraph.

    Every generated form is parsed by ``find_search_references`` and is kept
    only when it resolves to the requested article and paragraph. The site
    search embeds these forms as a lookup table; the browser does not parse
    citations itself.
    """
    if not article.isdigit():
        if paragraph is not None:
            return []
        if article == "preamble":
            return ["preamble", "the preamble"]
        if article == "annex":
            return ["annex", "the annex"]
        return [article.lower()]

    if paragraph is None:
        forms = [
            article,
            f"art. {article}",
            f"article {article}",
        ]
    else:
        forms = [
            f"{article}({paragraph})",
            f"{article} ({paragraph})",
            f"art. {article}({paragraph})",
            f"article {article}({paragraph})",
            f"art. {article} par. {paragraph}",
            f"article {article}, paragraph {paragraph}",
            f"paragraph {paragraph} of article {article}",
            f"art. {article}.{paragraph}",
            f"{article}.{paragraph}",
            f"{article}/{paragraph}",
            f"{article} § {paragraph}",
        ]

    aliases: list[str] = []
    for form in forms:
        records = find_search_references(form)
        if (
            len(records) == 1
            and records[0]["article"] == article
            and records[0]["paragraph"] == paragraph
        ):
            normalized = " ".join(form.split()).lower()
            if normalized not in aliases:
                aliases.append(normalized)
    return aliases


def find_references(text: str) -> list[dict]:
    """Return every heading and citation in text, in reading order."""
    headings = list(HEADING_RE.finditer(text))
    heading_spans = [(match.start(), match.end()) for match in headings]
    records = [_heading_record(match, text) for match in headings]

    position = 0
    while True:
        match = START_RE.search(text, position)
        if not match:
            break
        if any(start <= match.start() < end for start, end in heading_spans):
            position = match.end()
            continue
        parsed = _parse_citation(text, match.start(), match.end())
        if parsed:
            records.extend(parsed)
            position = max(parsed[-1]["_end"], match.end())
        else:
            position = match.end()

    records.sort(key=lambda record: (record["_start"], record["_end"]))
    for record in records:
        del record["_start"]
        del record["_end"]
    return records
