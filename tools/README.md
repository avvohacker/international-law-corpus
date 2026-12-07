# Tools

Command-line tools for the corpus. They are plain Python 3 with the standard
library only, and none of them downloads the source PDF.

| Tool | Purpose |
| --- | --- |
| `build_site.py` | Regenerate `site/` from `corpus/manifest.json` and the JSONL units. `--check` reports drift. |
| `query.py` | Print a unit, an article paragraph (`41.2`) or a citation URL (`--cite`) from a JSONL corpus. |
| `validate.py` | Validate the JSONL against the schema and the manifest (fields, types, source, SHA-256, unit count). |
| `check_citations.py` | Check that citations in text and Markdown files resolve to real articles and paragraphs. |
| `build_crossrefs.py` | Extract internal references between articles into `corpus/crossrefs.json`; `--check` reports drift. |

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
| Article with paragraph after a period (same line) | `art. 41.2` |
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
- The checker does not identify the instrument. `Article 3(2) of the DSU` is
  read as article 3, paragraph 2 of this corpus. On documents that cite
  several treaties, most reported errors are this misattribution, not bad
  citations.
- The period form must stay on one line: `art. 41.2`. A number that starts the
  next line (`article 31.` followed by `77.`) is a footnote or paragraph
  number, not a paragraph of the article.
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

### Measured on real documents (2026-12-07)

Three public documents were checked against the corpus: the WTO report on
US - Gasoline (WT/DS2/9), the UK Supreme Court judgment in Fimbank v KCH
Shipping ([2024] UKSC 38) and the UK Supreme Court judgment in Spain v
Infrastructure Services ([2026] UKSC 9). The PDFs, the extracted texts, the
source URLs and both SHA-256 digests are in `tests/fixtures/sources.json`.
The text was extracted with pypdf 7.3.0, page by page; the `.txt` files are
committed so the run does not need a PDF library. `tests/fixtures/diagnosis.md`
explains every error line by line.

| Document | References | `ok` | `article missing` | `paragraph missing` | Exit |
| --- | ---: | ---: | ---: | ---: | ---: |
| WTO, US - Gasoline (WT/DS2/9) | 46 | 41 | 0 | 5 | 1 |
| UKSC, Fimbank v KCH Shipping ([2024] UKSC 38) | 3 | 2 | 0 | 1 | 1 |
| UKSC, Spain v Infrastructure Services ([2026] UKSC 9) | 136 | 82 | 1 | 53 | 1 |
| **Total** | **185** | **125** | **1** | **59** | |

The first run, before the period-form fix, found 6 and 54 paragraph missing in
the WTO and Spain documents. The two extra rows were footnote numbers read as
paragraphs. The remaining errors are not defects in the documents or in the
corpus: they are citations to other instruments (the DSU, the TBT Agreement,
the ICSID Convention, the Energy Charter Treaty, the TFEU, the Vienna
Convention on Diplomatic Relations 1961 and the Hague Rules) that the checker
reads as citations to this corpus. The `ok` column is contaminated in the same
way, so the table measures the checker, not the documents.

## build_crossrefs.py

The treaty cites itself constantly: article 41 refers to article 62, article 53
to article 64. This tool records those internal references, with the sentence
that contains each one, so a brief can check where an article is cited.

### Usage

```
python3 tools/build_crossrefs.py                # write corpus/crossrefs.json
python3 tools/build_crossrefs.py --check        # fail if the committed file is stale
python3 tools/build_crossrefs.py --corpus PATH --output PATH
```

The site page `site/crossrefs.html` is generated from this JSON by
`tools/build_site.py`; after regenerating the JSON, rebuild the site.

### Recognised forms

| Form | Example |
| --- | --- |
| Single article | `article 62` |
| Range | `articles 19 to 23` |
| List | `articles 51, 52 and 53` |
| Article with paragraph | `article 7, paragraph 2` |
| Paragraph before article | `paragraph 3 of article 65` |
| Continuation | `article 53 or 64` |

Rules that keep the reading literal:

- A range or a list is expanded to one record per article, all with the same
  citation and sentence.
- A paragraph is attached only when the citation names a single article. After a
  list or a range, a following `, paragraph 2` is read as the citing article's
  own paragraph (article 69: "articles 49, 50, 51 or 52, paragraph 2 does not
  apply"), so it is not attached to each target.
- References qualified as `of the Charter` are references to the Charter of the
  United Nations, not to this Convention, and are not recorded.
- The article heading ("Article 41.") is the unit naming itself, not a
  cross-reference; it is skipped.
- Sub-paragraph letters are not recorded: `article 77, paragraph (e)` is a
  reference to article 77 without a paragraph.

### Output

```json
{
  "instrument": "vienna-1969",
  "source": "vienna-1969/units.jsonl",
  "source_sha256": "…",
  "counts": {"references": 60, "articles_with_references": 22, "invalid": 0},
  "articles": {
    "41": [{"to": "62", "paragraph": 2, "text": "article 62, paragraph 2", "sentence": "…"}]
  },
  "invalid": []
}
```

`articles` is keyed by the citing unit and holds its references in reading
order. `to` is the cited article, `paragraph` is null when the text does not
declare one, `text` is the citation as printed, and `sentence` is the sentence
that contains it (normalised to single spaces).

### Errors and exit status

A cited article that is not in the corpus is an error: it means the reading is
wrong or the text is damaged. The tool prints it, records it under `invalid`
(and keeps it out of `articles`), and exits non-zero even though it writes the
file. With `--check` it exits 1 when the committed JSON differs from a fresh
extraction, so the CI keeps the file honest. Exit status: 0 success, 1 invalid
target or stale file, 2 usage or file error.
