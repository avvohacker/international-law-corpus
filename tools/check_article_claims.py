#!/usr/bin/env python3
"""List the claims that site pages make about the content of an article.

Each entry is a phrase taken from a site page, the article it talks about, and a
verdict reached by comparing the phrase with the article text:

- ``supported``: the article says that;
- ``unsupported``: the article says the opposite or nothing of the kind;
- ``uncertain``: the phrase is too generic to decide from the article text alone.

The checker only verifies that every listed phrase is still present in its page.
It does not re-judge the verdicts. With --check it exits 1 on ``unsupported``
claims or on a phrase that has disappeared.

Usage: python tools/check_article_claims.py [--check] [repo_root]
"""

import argparse
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent


def _load_open(root: Path) -> list[dict]:
    path = root / "docs" / "open-claims.md"
    text = _read(path)
    match = re.search(r"```json\s*(.*?)```", text, re.S)
    if not match:
        return []
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return []


def _read(path: Path) -> str:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    text = re.sub(r"<script.*?</script>", " ", text, flags=re.S)
    text = re.sub(r"<style.*?</style>", " ", text, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text)


CLAIMS = [
    {
        "file": "site/citing.html",
        "article": "44",
        "phrase": "Article 44 has 5 numbered paragraphs.",
        "verdict": "supported",
        "reason": "Article 44 has paragraphs 1 to 5.",
    },
    {
        "file": "site/citing.html",
        "article": "26",
        "phrase": "Article 26 has no numbered paragraphs, so the reference stops at the article; do not invent a paragraph number.",
        "verdict": "supported",
        "reason": "Article 26 is a single unnumbered paragraph.",
    },
    {
        "file": "site/citing.html",
        "article": "31",
        "phrase": "Paragraph 3 of article 31 contains lettered subparagraphs.",
        "verdict": "supported",
        "reason": "Article 31(3) has subparagraphs (a), (b) and (c).",
    },
    {
        "file": "site/method.html",
        "article": "84",
        "phrase": "Entry into force 27 January 1980 (article 84(1))",
        "verdict": "unsupported",
        "reason": "Article 84(1) sets the rule (thirty days after the thirty-fifth ratification or accession); it does not state the date 27 January 1980.",
    },
    {
        "file": "site/provenance.html",
        "article": "41",
        "phrase": "The known Article 4L heading is documented; the extractor corrects only the article index, not the heading text.",
        "verdict": "supported",
        "reason": "The PDF text layer renders the heading as Article 4L and the corpus keeps it.",
    },
    {
        "file": "site/text-defects.html",
        "article": "7",
        "phrase": "Article 7(2) runs (a), (6), (c).",
        "verdict": "supported",
        "reason": "The stored text of article 7(2) has labels (a), (6) and (c).",
    },
    {
        "file": "site/text-defects.html",
        "article": "12",
        "phrase": "Article 12(2) has only two subparagraphs, (a) and (o); the sequence requires (b).",
        "verdict": "supported",
        "reason": "The stored text of article 12(2) has labels (a) and (o).",
    },
    {
        "file": "site/text-defects.html",
        "article": "30",
        "phrase": "Article 30(4) has only two subparagraphs, (a) and (o); the second label is (b).",
        "verdict": "supported",
        "reason": "The stored text of article 30(4) has labels (a) and (o).",
    },
    {
        "file": "site/text-defects.html",
        "article": "31",
        "phrase": "The heading is Article 31, and the comma is not part of the title.",
        "verdict": "supported",
        "reason": "The stored heading is Article 31, with a trailing comma in the text layer.",
    },
    {
        "file": "site/text-defects.html",
        "article": "40",
        "phrase": "The text layer has broken words and digits: d cision, 10, iaken, regara and suen.",
        "verdict": "supported",
        "reason": "The stored text of article 40(2)(a) reads 'The d cision as 10 the action to be iaken in regara to suen proposal;'.",
    },
    {
        "file": "site/text-defects.html",
        "article": "40",
        "phrase": "The cross-reference is to article 30(4)(b).",
        "verdict": "unsupported",
        "reason": "The stored text of article 40(4) reads 'article 30, paragraph 4(6)', not 4(b).",
    },
    {
        "file": "site/text-defects.html",
        "article": "41",
        "phrase": "vienna-1969/SPEC.md documents that the PDF text layer renders the heading of Article 41 as Article 4L (the final 1 is extracted as L) and that the extractor corrects only the article index.",
        "verdict": "supported",
        "reason": "The corpus heading is Article 41 while the PDF text layer reads Article 4L.",
    },
    {
        "file": "site/text-defects.html",
        "article": "41",
        "phrase": "Article 41(2) refers back to paragraph 1(a).",
        "verdict": "uncertain",
        "reason": "The stored text reads 'paragraph l(a)'; whether l is the digit 1 is an inference from the sequence.",
    },
    {
        "file": "site/text-defects.html",
        "article": "54",
        "phrase": "The article has subparagraphs (a) and (6); the second must be (b), because no (c) follows.",
        "verdict": "uncertain",
        "reason": "The stored text has (a) and (6); the reading (b) is an inference from the sequence.",
    },
    {
        "file": "site/text-defects.html",
        "article": "54",
        "phrase": "Article 54 has no numbered paragraphs, so the link points to the article's single block.",
        "verdict": "supported",
        "reason": "Article 54 has no top-level paragraph marker.",
    },
    {
        "file": "site/text-defects.html",
        "article": "56",
        "phrase": "Article 56(1) runs (à), (6); the first label must be (a), and the accented glyph is a text-layer misread.",
        "verdict": "uncertain",
        "reason": "The stored text has (à) and (6); the reading (a) is an inference from the sequence.",
    },
    {
        "file": "site/text-defects.html",
        "article": "56",
        "phrase": "The same list runs (à), (6); after (a), the second label must be (b), and the glyph 6 cannot be a letter label.",
        "verdict": "uncertain",
        "reason": "The stored text has (à) and (6); the reading (b) is an inference from the sequence.",
    },
    {
        "file": "site/text-defects.html",
        "article": "66",
        "phrase": "The heading is Article 66, and the comma is not part of the title.",
        "verdict": "supported",
        "reason": "The stored heading is Article 66, with a trailing comma in the text layer.",
    },
    {
        "file": "site/text-defects.html",
        "article": "79",
        "phrase": "Article 79(1) runs (à), (b), (c); the first label must be (a), and the accented glyph is a text-layer misread.",
        "verdict": "uncertain",
        "reason": "The stored text has (à), (b) and (c); the reading (a) is an inference from the sequence.",
    },
    {
        "file": "site/text-defects.html",
        "article": "79",
        "phrase": "Article 79(2) runs (a), (6); the second label must be (b), and the same b/6 substitution appears in article 40 and elsewhere.",
        "verdict": "uncertain",
        "reason": "The stored text has (a) and (6); the reading (b) is an inference from the sequence.",
    },
]


def check(root: Path) -> list[dict]:
    open_entries = _load_open(root)
    open_keys = {(e.get("file"), e.get("phrase")) for e in open_entries}
    contents = {}
    results = []
    for claim in CLAIMS:
        path = root / claim["file"]
        if claim["file"] not in contents:
            contents[claim["file"]] = _read(path)
        text = contents[claim["file"]]
        present = claim["phrase"] in text
        verdict = claim["verdict"]
        if not present:
            verdict = "missing"
        elif verdict == "unsupported" and (claim["file"], claim["phrase"]) in open_keys:
            verdict = "open"
        results.append(
            {
                "file": claim["file"],
                "article": claim["article"],
                "phrase": claim["phrase"],
                "verdict": verdict,
                "reason": claim["reason"],
                "present": present,
            }
        )
    # Every open entry must still be present; otherwise it has disappeared or changed.
    for entry in open_entries:
        file_path = entry.get("file", "")
        phrase = entry.get("phrase", "")
        if file_path not in contents:
            contents[file_path] = _read(root / file_path)
        if phrase and phrase not in contents.get(file_path, ""):
            results.append(
                {
                    "file": file_path,
                    "article": entry.get("article", ""),
                    "phrase": phrase,
                    "verdict": "missing",
                    "reason": "open claim no longer present",
                    "present": False,
                }
            )
    return results


def main(argv: list) -> int:
    parser = argparse.ArgumentParser(
        description="List the claims that site pages make about article content."
    )
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument("--check", action="store_true", help="exit 1 on unsupported or missing claims")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    results = check(root)

    counts = {"supported": 0, "unsupported": 0, "uncertain": 0, "missing": 0, "open": 0}
    for result in results:
        counts[result["verdict"]] = counts.get(result["verdict"], 0) + 1
        print(f"{result['verdict']}: {result['file']}: {result['phrase']}")

    print(
        "claims: total={}, supported={}, unsupported={}, uncertain={}, open={}, missing={}".format(
            len(results),
            counts["supported"],
            counts["unsupported"],
            counts["uncertain"],
            counts["open"],
            counts["missing"],
        )
    )

    if args.check and (counts["unsupported"] or counts["missing"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
