# Citation check on three public documents

Measured on 2026-12-07 with the shared reader in `tools/citations.py`, used by
both `check_citations.py` and `build_crossrefs.py`, against
`vienna-1969/units.jsonl` (87 units: articles 1 to 85, the preamble and the
annex). The three documents, their source URLs and both SHA-256 digests (PDF
and extracted text) are in `sources.json` in this directory.

The text was extracted with pypdf 7.3.0, page by page, joining pages with a
newline. The extracted `.txt` files are committed, so the measurement can be
repeated without a PDF library. The corpus was not modified.

Run:

```sh
python3 tools/check_citations.py tests/fixtures/wto-us-gasoline-1996.txt
python3 tools/check_citations.py tests/fixtures/uksc-fimbank-2024.txt
python3 tools/check_citations.py tests/fixtures/uksc-spain-2026.txt
```

## Measurement

| Document | References | `ok` | `article missing` | `paragraph missing` | Excluded as heading | Defect warnings | Exit |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| WTO, US - Gasoline (WT/DS2/9) | 47 | 42 | 0 | 5 | 1 | 8 | 1 |
| UKSC, Fimbank v KCH Shipping ([2024] UKSC 38) | 3 | 2 | 0 | 1 | 0 | 1 | 1 |
| UKSC, Spain v Infrastructure Services ([2026] UKSC 9) | 181 | 127 | 1 | 53 | 3 | 98 | 1 |
| **Total** | **231** | **171** | **1** | **59** | **4** | **107** | |

## Known text defects encountered

The warning is separate from the citation state. It says that the article or
paragraph the checker resolved has a registered defect in
`corpus/text-defects.json`; it does not change `ok`, `article missing` or
`paragraph missing`, and it does not change the exit status unless
`--strict-defects` is passed.

| Document | Warnings | `certain` | `inferred` | Passages |
| --- | ---: | ---: | ---: | --- |
| WTO | 8 | 3 | 5 | Article 7 (line 1060), article 12 (lines 1019, 2345, 2347, 2350), article 31 (lines 2608, 2616, 2653) |
| Fimbank | 1 | 1 | 0 | Article 31(1) at line 368 |
| Spain | 98 | 18 | 82 | Article 7 (4), article 31 (15), article 41 (3), article 54 (76) |
| **Total** | **107** | **22** | **87** | |

Two Spanish warnings on article 41(2) carry both a `certain` heading defect and
an `inferred` paragraph-reference defect, so the `certain` and `inferred`
counts overlap by two.

The article-level groups are:

- **Article 7**: `(6)` for `(b)` in paragraph 2; all four Spanish warnings are
  article-only (`lines 567, 614 and 1526`; line 1526 has two references).
- **Article 12**: `(o)` for `(b)` in paragraph 2; four WTO references.
- **Article 31**: trailing comma in the article heading; three WTO references,
  one Fimbank reference and fifteen Spanish references.
- **Article 41**: `Article 4L` in the heading (certain) and `paragraph l(a)` in
  paragraph 2 (inferred); three Spanish references at lines 433, 434 and 1309,
  the last two citing paragraph 2.
- **Article 54**: `(6)` for `(b)` in the article's single text block; 76 Spanish
  references. Forty-six are already `paragraph missing` because the ICSID
  Convention's article 54(1) is not a numbered Vienna paragraph; the warning is
  still attached to the parsed article 54 passage.

Most Spanish warnings are not Vienna Convention citations: the checker does
not identify the instrument, so the ICSID `article 54` citations, the ECT and
other treaty references are parsed against the Vienna corpus. The warning
inherits that limitation; it reports the passage the checker resolved, not a
claim that the document meant the Vienna Convention. This is the same
recogniser limitation recorded in the earlier tables and is not a corpus
defect.

The previous measurement, with the two separate readers, was 185 references,
125 `ok`, 1 article missing and 59 paragraph missing. The shared reader adds 46
citations the old checker never saw: plural `articles` lists and ranges
(`articles 53 to 55`, `articles 31 and 32`, `articles 50 to 52`), a paragraph
per list item (`Articles 2.1 and 2.2`, `articles 54(3) and 55`) and line-split
article tokens. Four headings move to the separate excluded list. The error
count is unchanged at 60 (1 article missing + 59 paragraph missing).

`corpus/crossrefs.json` is unchanged: 60 references across 22 articles, 0
invalid.

Every error was read in its context. The tables below give one row per
reference. Three causes are kept apart:

- **document**: the document cites the Convention wrongly (wrong article or
  wrong paragraph).
- **recogniser**: the document is right and the checker reads the citation
  wrongly.
- **corpus**: the article text or its paragraph structure is damaged.

## WTO, US - Gasoline (WT/DS2/9)

| Line | Printed | State | Provision the document means | Cause |
| ---: | --- | --- | --- | --- |
| 504 | `Article 3(2)` | paragraph missing | DSU art. 3(2) | recogniser: other instrument |
| 1100 | `Article 15.2` | paragraph missing | DSU art. 15(2) | recogniser: other instrument |
| 2322 | `Article 2.5` | paragraph missing | TBT Agreement art. 2(5) | recogniser: other instrument |
| 2505 | `Article 15.2` | paragraph missing | DSU art. 15(2) | recogniser: other instrument |
| 2606 | `Article 3.2` | paragraph missing | DSU art. 3(2) | recogniser: other instrument |

The four DSU rows are correct citations to Article 3(2) and Article 15(2) of
the Dispute Settlement Understanding; the TBT row is a correct citation to
Article 2.5 of the Agreement on Technical Barriers to Trade. The checker does
not identify the instrument, so it reads each bare article number as a Vienna
Convention article. VCLT articles 3 and 15 are single blocks, so a paragraph is
reported missing; VCLT article 2 has two paragraphs, so 2(5) is out of range.
The documents are right; the checker is wrong.

`ARTICLE 31` at line 495 is the heading of the Vienna Convention text quoted by
the report. It is listed as excluded, not as a citation.

## UKSC, Fimbank v KCH Shipping ([2024] UKSC 38)

| Line | Printed | State | Provision the document means | Cause |
| ---: | --- | --- | --- | --- |
| 738 | `article 3(4)` | paragraph missing | Hague Rules, article 3(4) as quoted from the 1923 travaux | recogniser: other instrument |

The judgment is about the Hague-Visby Rules. The quoted *travaux
préparatoires* say "this international convention", meaning the bills of
lading convention, not the Vienna Convention; the article 3(4) in the quotation
is the draft numbering used at the 1923 conference. VCLT article 3 is a single
block, so the checker reports article 3(4) missing. The document is right.

## UKSC, Spain v Infrastructure Services ([2026] UKSC 9)

| Line | Printed | State | Provision the document means | Cause |
| ---: | --- | --- | --- | --- |
| 99 | `article 344` | article missing | TFEU art. 344 | recogniser: other instrument |
| 105 | `article 10(1)` | paragraph missing | ECT art. 10(1) | recogniser: other instrument |
| 107 | `article 49(2)` | paragraph missing | ICSID Convention art. 49(2) | recogniser: other instrument |
| 130 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 151 | `article 10(2)` | paragraph missing | ECT art. 10(2) | recogniser: other instrument |
| 192 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 209 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 215 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 238 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 241 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 255 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 426 | `Article 27(1)` | paragraph missing | ICSID Convention art. 27(1) | recogniser: other instrument |
| 459 | `Article 53 (1)` | paragraph missing | ICSID Convention art. 53(1) | recogniser: other instrument |
| 518 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 645 | `article 32(2)` | paragraph missing | Vienna Convention on Diplomatic Relations 1961 art. 32(2) | recogniser: other instrument |
| 1116 | `Article 53(1)` | paragraph missing | ICSID Convention art. 53(1) | recogniser: other instrument |
| 1128 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1134 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1142 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1145 | `article 54(2)` | paragraph missing | ICSID Convention art. 54(2) | recogniser: other instrument |
| 1157 | `article 54(3)` | paragraph missing | ICSID Convention art. 54(3) | recogniser: other instrument |
| 1176 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1177 | `articles 54(3) and 55` | paragraph missing | ICSID Convention art. 54(3) | recogniser: other instrument |
| 1188 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1195 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1197 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1220 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1233 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1245 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1247 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1248 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1265 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1297 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1310 | `article 54(3)` | paragraph missing | ICSID Convention art. 54(3) | recogniser: other instrument |
| 1515 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1528 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1533 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1535 | `Article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1553 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1652 | `Article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1683 | `Article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1700 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1774 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1776 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1782 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1783 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1788 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1792 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1799 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1826 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1851 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1854 | `Article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1857 | `Article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1865 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |

The 54 rows are all citations to other instruments:

- 50 are the ICSID Convention: articles 27(1), 49(2), 53(1), 54(1), 54(2) and
  54(3).
- 2 are the Energy Charter Treaty: articles 10(1) and 10(2).
- 1 is the Treaty on the Functioning of the European Union: article 344.
- 1 is the Vienna Convention on Diplomatic Relations 1961: article 32(2).

The ICSID article 54(1) rows are the bulk of the table because the judgment is
about recognition and enforcement of ICSID awards: the provision is cited
dozens of times, always correctly. The checker reads every bare article number
as a Vienna Convention citation. VCLT articles 54, 53, 32, 27 and 10 are single
blocks, so the cited paragraphs are reported missing; article 344 is outside
the corpus range 1..85, so it is reported as an article missing. None of these
is a document error and none is corpus damage.

The three headings `Article 54`, `Article 55` and `Article 32` are now in the
excluded list. They were previously counted as `ok` citations to articles that
happen to exist in the corpus.

## Causes, counted

| Cause | Rows |
| --- | ---: |
| document | 0 |
| recogniser: other instrument | 60 |
| recogniser: footnote number | 0 |
| corpus | 0 |
| **Total** | **60** |

The `corpus` row counts citation-resolution damage only. Registered text-layer
defects are reported as warnings and are not among the 60 error rows.

The two footnote rows of the previous run (WTO `Art. 31.` followed by `26`, and
Spain `article 31.` followed by `77.`) are now read as article 31 and are `ok`;
they are no longer errors. The period form stays on one line.

## Article and paragraph structure

The corpus was checked for the articles involved: 2, 3, 10, 15, 27, 31, 32,
49, 53, 54 and 55. Their structure matches the Convention: article 31 has four
numbered paragraphs, article 2 has two, and the others are single blocks, some
with lettered subparagraphs. Article 344 is not a Vienna Convention article at
all. No article or paragraph boundary is missing in these passages.

The text itself is not clean: article 31 is one of the articles with a registered
heading defect, and articles 7, 12, 41 and 54 also carry registered defects.
Those text defects are recorded in `corpus/text-defects.json` and listed in the
section above; they do not change the article or paragraph structure counted
here.

## `ok` is not a clean count

The `ok` column is also contaminated, because the checker cannot tell which
instrument a bare article number belongs to:

- WTO: `Article 16` is Article 16 of the DSU; `Article 2.1`, `Article 2.2`,
  `Article 12` and `Article 14.1` are TBT Agreement provisions; `Articles 2.1
  and 2.2` is the new list form.
- Spain: `article 26` is the ECT, `Article 55` and `article 41(2)` are the
  ICSID Convention, `article 7(1)` is the UN Convention on Jurisdictional
  Immunities of States. The ranges `articles 50 to 52` and `articles 53 to 55`
  are ICSID and are `ok` only because the Vienna Convention has those article
  numbers. The genuine VCLT rows are `article 17(1)`, `Article 31`, `Article 32`
  and `articles 31 and 32`.
- Fimbank: `article 31.1` and `article 32` are genuine VCLT citations.

On these documents the tool therefore cannot count Vienna Convention citations
until it knows which instrument each citation belongs to. That is a design
decision, not a parser bug: a bare `Article 3(2)` may be the DSU or the Vienna
Convention, and only the surrounding text says which.
