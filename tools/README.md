# Tools

Command-line tools for the corpus. They are plain Python 3 with the standard
library only, and none of them downloads the source PDF.

| Tool | Purpose |
| --- | --- |
| `build_site.py` | Regenerate `site/` from `corpus/manifest.json` and the JSONL units. `--check` reports drift. |
| `query.py` | Print a unit, an article paragraph (`41.2`) or a citation URL (`--cite`) from a JSONL corpus. |
| `validate.py` | Validate the JSONL against the schema and the manifest (fields, types, source, SHA-256, unit count). |
| `check_citations.py` | Check that citations in text and Markdown files resolve to real articles and paragraphs. |

## check_citations.py

A brief can say "art. 41(2)" without anyone checking it. This tool reads the
files you pass, finds every citation, and reports whether the article and the
paragraph exist in the corpus and what the paragraph contains.

### Usage

```
python3 tools/check_citations.py [--corpus PATH] [--json] [--fix-hint] FILE...
```

`--corpus` defaults to `vienna-1969/units.jsonl` and only needs to be set when
checking another registered instrument.

### Recognised syntax

An optional instrument prefix, an article number, and an optional paragraph:

| Form | Example |
| --- | --- |
| Article with paragraph in parentheses | `Vienna 1969 art. 41(2)` |
| Article with paragraph after a period | `art. 41.2` |
| Article with `par.` / `para.` / `paragraph` | `art. 41 par. 2`, `Article 41, paragraph 2` |
| Article without a paragraph | `art. 41` |

Matching is case-insensitive, the prefix may be omitted, and `art.` and
`article` are both accepted (`Vienna Convention 1969` is accepted as a prefix
too).

Paragraph `n` is the n-th top-level paragraph of the article, the same
paragraph the article page anchors as `art-<article>-para-<n>`. In every
multi-paragraph unit of this corpus the number printed in the text equals the
order of appearance, so `art. 41(2)` is both the printed paragraph and the
second anchor.

Limits worth knowing:

- Sub-paragraph letters are not validated: `art. 41(2)(b)` checks paragraph 2
  and ignores `(b)`.
- The file is scanned literally, code blocks and URLs included.
- Only the forms above are recognised. `art. 41, 2` (bare number after a comma)
  is read as an article citation, because `art. 41, 42` would otherwise look
  like a paragraph.
- Article numbers are corpus article ids, so only `1`..`85` exist here;
  `preamble` and `annex` are not numeric and are not matched.

### States

Every reference gets exactly one state:

| State | Meaning | Error |
| --- | --- | --- |
| `ok` | The article exists and, when a paragraph is cited, the paragraph exists. The paragraph text is shown. | no |
| `article missing` | The article number is not in the corpus. | yes |
| `paragraph missing` | The paragraph does not exist, **or** the article has no numbered paragraphs at all and is cited with a paragraph number. | yes |

An article without numbered paragraphs is a single block with anchor
`art-<article>-para-1`; citing it as `art. 6(1)` is an error, because the text
has no paragraph 1 to point at. Cite it as `art. 6`.

### Exit status

| Code | Meaning |
| --- | --- |
| `0` | Every reference is `ok`. |
| `1` | At least one reference is an error. |
| `2` | Usage error, unreadable file, or unreadable corpus. |

### --json

```json
{
  "corpus": "vienna-1969/units.jsonl",
  "files": ["drafts/brief.md"],
  "references": [
    {
      "file": "drafts/brief.md",
      "line": 3,
      "column": 20,
      "raw": "art. 41(2)",
      "article": "41",
      "paragraph": 2,
      "state": "ok",
      "anchor": "art-41-para-2",
      "excerpt": "2. Unless in a case falling under paragraph l(a) ...",
      "message": "article 41, paragraph 2 of 2 (anchor art-41-para-2)",
      "fix_hint": null
    }
  ],
  "summary": {
    "files": 1,
    "references": 1,
    "ok": 1,
    "article_missing": 0,
    "paragraph_missing": 0,
    "errors": 0
  }
}
```

`anchor` is `null` for an article-only reference and for errors. `excerpt` is
empty for errors. `fix_hint` is present only when `--fix-hint` is passed; it is
`null` for references that are already correct.

### --fix-hint

Adds the correct form when a paragraph does not exist:

```
drafts/brief.md:4:15  paragraph missing  art. 41 par. 9  article 41 has 2 paragraphs (1..2); paragraph 9 does not exist
    fix hint: cite a paragraph in 1..2 (for example art. 41(2)) or the article without a paragraph: art. 41
```

For an article without numbered paragraphs the hint names the whole article and
the anchor that holds its text.

### Use in a pipeline

```sh
# check one file
python3 tools/check_citations.py drafts/brief.md

# check every Markdown file changed in the working tree
git diff --name-only -- '*.md' | xargs python3 tools/check_citations.py

# JSON for another tool; the exit status still reports errors
python3 tools/check_citations.py --json drafts/*.md | python3 -m json.tool

# fail a script when any citation is broken
if ! python3 tools/check_citations.py drafts/*.md; then
  echo "fix the citations above before publishing" >&2
  exit 1
fi
```

The exit status is the contract: the human output is for reading, not parsing.

### Tests

`tests/citations/` holds one fixture per state plus a mixed file, and
`tests/citations/test_check_citations.py` runs the tool against all of them:

```
python3 tests/citations/test_check_citations.py
```

The same command runs in the `corpus check` workflow.
