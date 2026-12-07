# Tools

Command-line tools for the corpus. They are plain Python 3 with the standard
library only, and none of them downloads the source PDF.

| Tool | Purpose |
| --- | --- |
| `build_site.py` | Regenerate `site/` from `corpus/manifest.json` and the JSONL units, including the search page, text-defect register, changelog, data files and provenance hashes. `--check` reports drift and runs the site integrity check. |
| `check_site.py` | Check every generated page: internal links, fragments, orphan pages, sitemap and `llms.txt` coverage, the corpus JSON counts, the embedded search index, and the text-defect anchors and articles. |
| `snapshot.py` | Write, check or diff `corpus/snapshot.json`: a SHA-256 per unit and per paragraph, with the text needed for line-level diffs. |
| `provenance.py` | Verify the declared source and JSONL SHA-256 values. `--check` fails on a mismatch and reports an absent source PDF without failing. |
| `query.py` | Print a unit, an article paragraph (`41.2`) or a citation URL (`--cite`) from a JSONL corpus. |
| `validate.py` | Validate the JSONL against the schema and the manifest (fields, types, source, SHA-256, unit count). |
| `check_citations.py` | Check that citations in text and Markdown files resolve to real articles and paragraphs. |
| `citations.py` | Shared citation reader: form, article, paragraph, sub-paragraph, range and citing sentence. Used by `check_citations.py` and `build_crossrefs.py`. |
| `build_crossrefs.py` | Extract internal references between articles into `corpus/crossrefs.json`; `--check` reports drift. |

## snapshot.py

`corpus/snapshot.json` is the fixed reference for detecting changes to the
JSONL. For each unit it stores the SHA-256 of the full text, the SHA-256 of
each top-level paragraph, and the text itself so that `diff` can print changed
lines without needing an old copy of the JSONL.

```
python3 tools/snapshot.py write
python3 tools/snapshot.py --check
python3 tools/snapshot.py diff --old OLD.json --new NEW.json
```

`write` regenerates the reference after an intentional corpus change; `--check`
fails when it does not match the current JSONL. `diff` lists added, removed and
modified articles, and for a modified article prints a unified diff with zero
context lines. The tool uses only the Python standard library.

## check_citations.py

A brief can say "art. 41(2)" without anyone checking it. This tool reads the
files you pass, finds every citation, and reports whether the article and the
paragraph exist in the corpus and what the paragraph contains. The forms are
read by `tools/citations.py`, the same module used by `build_crossrefs.py`, so
the two tools cannot recognise different citations.

### Usage

```
python3 tools/check_citations.py [--corpus PATH] [--defects PATH]
                                 [--json] [--fix-hint] [--strict-defects] FILE...
```

`--corpus` defaults to `vienna-1969/units.jsonl` and only needs to be set when
checking another registered instrument. `--defects` defaults to
`corpus/text-defects.json`.

### Recognised syntax

An optional instrument prefix, an article number, and an optional paragraph.
Ranges and lists are expanded to one record per article:

| Form | Example |
| --- | --- |
| Single article | `art. 41`, `article 62` |
| Range | `articles 19 to 23`, `articles 19 through 23` |
| List | `articles 51, 52 and 53`, `article 53 or 64` |
| Paragraph in parentheses | `Vienna 1969 art. 41(2)` |
| Paragraph after a period (same line) | `art. 41.2` |
| Paragraph with `par.` / `para.` / `paragraph` | `art. 41 par. 2`, `Article 41, paragraph 2` |
| Paragraphs before the article | `paragraph 3 of article 44`, `paragraphs 2 or 3 of article 65` |
| A paragraph per list item | `articles 31(1) and 32(2)` |
| Sub-paragraph letter | `article 41(2)(b)`, `article 77, paragraph (e)` |

Matching is case-insensitive, the prefix may be omitted, and `art.` and
`article` are both accepted (`Vienna Convention 1969` is accepted as a prefix
too).

Paragraph `n` is the n-th top-level paragraph of the article, the same
paragraph the article page anchors as `art-<article>-para-<n>`. In every
multi-paragraph unit of this corpus the number printed in the text equals the
order of appearance, so `art. 41(2)` is both the printed paragraph and the
second anchor.

Limits worth knowing:

- Sub-paragraph letters are recorded but not validated: `art. 41(2)(b)` checks
  paragraph 2 and leaves `(b)` in the JSON `subparagraph` field.
- The checker does not identify the instrument. `Article 3(2) of the DSU` is
  read as article 3, paragraph 2 of this corpus. On documents that cite
  several treaties, most reported errors are this misattribution, not bad
  citations.
- The period form must stay on one line: `art. 41.2`. A number that starts the
  next line (`article 31.` followed by `77.`) is a footnote or paragraph
  number, not a paragraph of the article.
- The file is scanned literally, code blocks and URLs included.
- Only the forms above are recognised. `art. 41, 2` is read as the list
  "articles 41 and 2", because `art. 41, 42` is a list; write `art. 41(2)` or
  `art. 41 par. 2` for a paragraph.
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

### Text-defect warnings

The checker reads the registered scan defects from
`corpus/text-defects.json`. When a reference targets an article or paragraph
that overlaps a registered defect, it adds a warning with the exact message
`text defect at this passage` and the defect type and status (`certain` or
`inferred`).

A warning is not an error. It does not change the reference `state` or the
`summary.errors` count, and without `--strict-defects` the exit status is
unchanged. With `--strict-defects`, any warning makes the exit status `1`.

Matching is deliberately conservative:

- an article-only reference matches every defect in that article;
- a paragraph reference matches defects on that paragraph and article-level
  defects (for example a broken article heading);
- a paragraph reference does not match a defect on a different paragraph of
  the same article;
- a defect applies only to the article number it names. The checker still does
  not identify the instrument, so a bare `article 54(1)` in a document about
  another treaty can get a warning that belongs to the Vienna Convention.

The human output prints the warning under the reference. `--json` puts the
warnings in a top-level `warnings` array; each warning has the same positional
fields as a reference, plus `warning`, `defect_type`, `defect_status` and a
`defects` array with the type, status, anchor and text for every matching
defect. `summary.warnings_certain` and `summary.warnings_inferred` count
warnings containing at least one defect of that status; a warning that contains
both appears in both counts.

### Excluded as heading

A line that contains only an article heading (`Article 2`, `ARTICLE 31`,
`Article 41.`) is not a citation. It is reported in a separate `excluded` list
with its number and position, is not counted in `references`, and does not
affect the exit status. `summary.excluded_headings` gives the count, and the
human output prints an `excluded as heading:` block. The exclusion stays
visible instead of disappearing silently.

### Exit status

| Code | Meaning |
| --- | --- |
| `0` | Every reference is `ok`, and with `--strict-defects` there is no warning. |
| `1` | At least one reference is an error, or a warning was emitted with `--strict-defects`. |
| `2` | Usage error, unreadable file, unreadable corpus, or unreadable defect register. |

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
      "subparagraph": null,
      "range": null,
      "sentence": "The notice rule in art. 41(2) applies.",
      "state": "ok",
      "anchor": "art-41-para-2",
      "excerpt": "2. Unless in a case falling under paragraph l(a) ...",
      "message": "article 41, paragraph 2 of 2 (anchor art-41-para-2)",
      "fix_hint": null
    }
  ],
  "warnings": [
    {
      "file": "drafts/brief.md",
      "line": 3,
      "column": 20,
      "raw": "art. 41(2)",
      "article": "41",
      "paragraph": 2,
      "subparagraph": null,
      "range": null,
      "sentence": "The notice rule in art. 41(2) applies.",
      "state": "ok",
      "anchor": "art-41-para-2",
      "excerpt": "2. Unless in a case falling under paragraph l(a) ...",
      "message": "text defect at this passage",
      "fix_hint": null,
      "warning": "text defect at this passage",
      "defect_type": "heading substitution",
      "defect_status": "certain",
      "defects": [
        {
          "id": "art-41-heading-4l",
          "type": "heading substitution",
          "status": "certain",
          "article": "41",
          "paragraph": null,
          "anchor": "art-41-para-1",
          "exact": "Article 4L ",
          "should_say": "Article 41"
        },
        {
          "id": "art-41-para-2-reference-l",
          "type": "reference substitution",
          "status": "inferred",
          "article": "41",
          "paragraph": 2,
          "anchor": "art-41-para-2",
          "exact": "paragraph l(a)",
          "should_say": "paragraph 1(a)"
        }
      ]
    }
  ],
  "excluded": [
    {
      "file": "drafts/brief.md",
      "line": 9,
      "column": 1,
      "article": "2",
      "text": "Article 2"
    }
  ],
  "summary": {
    "files": 1,
    "references": 1,
    "ok": 1,
    "article_missing": 0,
    "paragraph_missing": 0,
    "excluded_headings": 1,
    "errors": 0,
    "warnings": 1,
    "warnings_certain": 1,
    "warnings_inferred": 0
  }
}
```

`anchor` is `null` for an article-only reference and for errors. `excerpt` is
empty for errors. `fix_hint` is present only when `--fix-hint` is passed; it is
`null` for references that are already correct. For a range, `range` is
`{"first": 19, "last": 23}` and `raw` repeats the whole citation for every
target article.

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

`tests/citations/` holds one fixture per state, a heading-and-ranges file, a
mixed file and a text-defects file with certain, inferred and clean targets.
The shared reader has its own unit tests, one case per recognised form:

```
python3 tests/citations/test_citations_module.py
python3 tests/citations/test_check_citations.py
```

Both commands run in the `corpus check` workflow.

### Measured on real documents (2026-12-07)

Three public documents were checked against the corpus: the WTO report on
US - Gasoline (WT/DS2/9), the UK Supreme Court judgment in Fimbank v KCH
Shipping ([2024] UKSC 38) and the UK Supreme Court judgment in Spain v
Infrastructure Services ([2026] UKSC 9). The PDFs, the extracted texts, the
source URLs and both SHA-256 digests are in `tests/fixtures/sources.json`.
The text was extracted with pypdf 7.3.0, page by page; the `.txt` files are
committed so the run does not need a PDF library. `tests/fixtures/diagnosis.md`
explains every error line by line.

| Document | References | `ok` | `article missing` | `paragraph missing` | Excluded as heading | Warnings (certain/inferred) | Exit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| WTO, US - Gasoline (WT/DS2/9) | 47 | 42 | 0 | 5 | 1 | 8 (3/5) | 1 |
| UKSC, Fimbank v KCH Shipping ([2024] UKSC 38) | 3 | 2 | 0 | 1 | 0 | 1 (1/0) | 1 |
| UKSC, Spain v Infrastructure Services ([2026] UKSC 9) | 181 | 127 | 1 | 53 | 3 | 98 (18/82) | 1 |
| **Total** | **231** | **171** | **1** | **59** | **4** | **107 (22/87)** | |

Two of the Spanish warnings carry both a `certain` and an `inferred` defect, so
the certain/inferred columns overlap by two. Warnings are not errors; the
table's exit column is unchanged by them. See the section on text-defect
warnings above and `tests/fixtures/diagnosis.md` for the passages.

The previous measurement with the old split readers was 185 references,
125 `ok`, 1 article missing and 59 paragraph missing. The shared reader adds 46
citations the old checker never saw: plural `articles` lists and ranges
(`articles 53 to 55`, `articles 31 and 32`), a paragraph per list item
(`Articles 2.1 and 2.2`) and line-split article tokens. Four headings move to
the separate excluded list. The error count is unchanged: the extra citations
are mostly to other instruments, so they are `ok` false positives, not new
errors.

The remaining errors are not defects in the documents or in the corpus: they
are citations to other instruments (the DSU, the TBT Agreement, the ICSID
Convention, the Energy Charter Treaty, the TFEU, the Vienna Convention on
Diplomatic Relations 1961 and the Hague Rules) that the checker reads as
citations to this corpus. The `ok` column is contaminated in the same way, so
the table measures the checker, not the documents. `build_crossrefs.py` still
finds 60 references across 22 articles with 0 invalid.

## build_crossrefs.py

The treaty cites itself constantly: article 41 refers to article 62, article 53
to article 64. This tool records those internal references, with the sentence
that contains each one, so a brief can check where an article is cited. The
citation forms are read by `tools/citations.py`, shared with
`check_citations.py`, so the two tools cannot disagree.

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
| Several paragraphs before article | `paragraphs 2 or 3 of article 65` |
| A paragraph per list item | `articles 31(1) and 32(2)` |
| Continuation | `article 53 or 64` |

Rules that keep the reading literal:

- A range or a list is expanded to one record per article, all with the same
  citation and sentence.
- A paragraph is attached only when the citation names a single article. After a
  list or a range, a following `, paragraph 2` is read as the citing article's
  own paragraph (article 69: "articles 49, 50, 51 or 52, paragraph 2 does not
  apply"), so it is not attached to each target.
- References qualified as `of the Charter` are references to the Charter of the
  United Nations, not to this Convention; the shared reader skips them.
- The article heading ("Article 41.") is the unit naming itself, not a
  cross-reference; it is skipped. References in the heading title are still
  recorded (article 67 cites article 65 in its title).
- Sub-paragraph letters are read but not written to the JSON: `article 77,
  paragraph (e)` is a reference to article 77 without a paragraph.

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
