#!/usr/bin/env python3
"""Unit tests for the shared citation reader in tools/citations.py.

Usage:
    python3 tests/citations/test_citations_module.py

Each case names a recognised form and the records the reader must return.
The records are compared as (form, article, paragraph, subparagraph, range,
heading).
"""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]

sys.path.insert(0, str(REPO_ROOT / "tools"))

from citations import (  # noqa: E402
    find_references,
    find_search_references,
    search_aliases,
)


def shape(references: list[dict]) -> list[tuple]:
    result = []
    for reference in references:
        range_value = reference["range"]
        if range_value is not None:
            range_value = (range_value["first"], range_value["last"])
        result.append(
            (
                reference["form"],
                reference["article"],
                reference["paragraph"],
                reference["subparagraph"],
                range_value,
                reference["heading"],
            )
        )
    return result


CASES: list[tuple[str, str, list[tuple]]] = [
    (
        "single article",
        "The rule in article 62 applies.",
        [("article", "62", None, None, None, False)],
    ),
    (
        "range with to",
        "articles 19 to 23",
        [("range", str(number), None, None, (19, 23), False) for number in range(19, 24)],
    ),
    (
        "range with through",
        "articles 19 through 23",
        [("range", str(number), None, None, (19, 23), False) for number in range(19, 24)],
    ),
    (
        "list with a comma and and",
        "articles 51, 52 and 53",
        [("list", "51", None, None, None, False),
         ("list", "52", None, None, None, False),
         ("list", "53", None, None, None, False)],
    ),
    (
        "list with or",
        "article 53 or 64",
        [("list", "53", None, None, None, False),
         ("list", "64", None, None, None, False)],
    ),
    (
        "paragraph in parentheses",
        "art. 41(2)",
        [("article", "41", 2, None, None, False)],
    ),
    (
        "paragraph after a period on the same line",
        "art. 41.2",
        [("article", "41", 2, None, None, False)],
    ),
    (
        "paragraph with par.",
        "art. 41 par. 2",
        [("article", "41", 2, None, None, False)],
    ),
    (
        "paragraph after a comma",
        "Article 41, paragraph 2",
        [("article", "41", 2, None, None, False)],
    ),
    (
        "two paragraphs after a comma",
        "Article 41, paragraphs 2 and 3",
        [("article", "41", 2, None, None, False),
         ("article", "41", 3, None, None, False)],
    ),
    (
        "paragraph before the article",
        "paragraph 3 of article 44",
        [("paragraph-before", "44", 3, None, None, False)],
    ),
    (
        "two paragraphs before the article",
        "paragraphs 2 or 3 of article 65",
        [("paragraph-before", "65", 2, None, None, False),
         ("paragraph-before", "65", 3, None, None, False)],
    ),
    (
        "sub-paragraph letter after a paragraph",
        "article 41(2)(b)",
        [("article", "41", 2, "b", None, False)],
    ),
    (
        "letter without a paragraph number",
        "article 77, paragraph (e)",
        [("article", "77", None, "e", None, False)],
    ),
    (
        "a paragraph per list item",
        "articles 31(1) and 32(2)",
        [("list", "31", 1, None, None, False),
         ("list", "32", 2, None, None, False)],
    ),
    (
        "optional Vienna 1969 prefix",
        "Vienna 1969 art. 41(2)",
        [("article", "41", 2, None, None, False)],
    ),
    (
        "article heading",
        "Article 2",
        [("heading", "2", None, None, None, True)],
    ),
    (
        "all-capitals heading",
        "ARTICLE 31",
        [("heading", "31", None, None, None, True)],
    ),
    (
        "heading with an OCR letter",
        "Article 4L",
        [("heading", "4L", None, None, None, True)],
    ),
    (
        "a sentence is not a heading",
        "Article 2 of the DSU applies.",
        [("article", "2", None, None, None, False)],
    ),
    (
        "lower-case standalone article is a citation",
        "article 31.",
        [("article", "31", None, None, None, False)],
    ),
    (
        "a footnote number on the next line is not a paragraph",
        "article 31.\n77. The next paragraph begins here.",
        [("article", "31", None, None, None, False)],
    ),
    (
        "line-break split in articles",
        "ar ticles 19 to 23",
        [("range", str(number), None, None, (19, 23), False) for number in range(19, 24)],
    ),
    (
        "paragraph after a list belongs to the citing article",
        "articles 49, 50, 51 or 52, paragraph 2 does not apply",
        [("list", str(number), None, None, None, False) for number in (49, 50, 51, 52)],
    ),
]


def test_cases() -> int:
    failures = 0
    for name, text, expected in CASES:
        actual = shape(find_references(text))
        if actual == expected:
            print(f"PASS {name}")
        else:
            failures += 1
            print(f"FAIL {name}")
            print(f"  text:     {text!r}")
            print(f"  expected: {expected}")
            print(f"  actual:   {actual}")
    return failures


def test_search_query_forms() -> int:
    failures = 0
    query_forms = ("41(2)", "41.2", "41/2", "41 § 2")
    parsed = {form: find_search_references(form) for form in query_forms}
    aliases = search_aliases("41", 2)
    if (
        all(
            len(records) == 1
            and records[0]["article"] == "41"
            and records[0]["paragraph"] == 2
            and records[0]["heading"] is False
            for records in parsed.values()
        )
        and all(form in aliases for form in query_forms)
        and "art. 41(2)" in aliases
    ):
        print("PASS search query forms, bare 41(2), 41.2, 41/2 and 41 § 2")
    else:
        failures += 1
        print("FAIL search query forms, bare 41(2), 41.2, 41/2 and 41 § 2")
        print(f"  parsed:  {parsed}")
        print(f"  aliases: {aliases}")
    return failures


def test_metadata() -> int:
    failures = 0
    text = "Intro line.\nThe rule is in article 62 now."
    references = find_references(text)
    expected_column = text.split("\n")[1].index("article") + 1
    if (
        len(references) == 1
        and references[0]["line"] == 2
        and references[0]["column"] == expected_column
        and references[0]["sentence"] == "The rule is in article 62 now."
        and references[0]["text"] == "article 62"
    ):
        print("PASS line, column, sentence and printed text")
    else:
        failures += 1
        print("FAIL line, column, sentence and printed text")
        print(f"  actual: {references}")
    return failures


def main() -> int:
    failures = test_cases() + test_search_query_forms() + test_metadata()
    total = len(CASES) + 2
    print()
    print(f"{total - failures}/{total} tests passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
