# Citation check on three public documents

Measured on 2026-12-07 with `tools/check_citations.py` against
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

## First run, before the parser fix

| Document | References | `ok` | `article missing` | `paragraph missing` | Exit |
| --- | ---: | ---: | ---: | ---: | ---: |
| WTO, US - Gasoline (WT/DS2/9) | 46 | 40 | 0 | 6 | 1 |
| UKSC, Fimbank v KCH Shipping ([2024] UKSC 38) | 3 | 2 | 0 | 1 | 1 |
| UKSC, Spain v Infrastructure Services ([2026] UKSC 9) | 136 | 81 | 1 | 54 | 1 |
| **Total** | **185** | **123** | **1** | **61** | |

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
| 2653 | `Art. 31. 26` | paragraph missing | VCLT art. 31; 26 is the next footnote number | recogniser: footnote number |

The four DSU rows are correct citations to Article 3(2) and Article 15(2) of
the Dispute Settlement Understanding; the TBT row is a correct citation to
Article 2.5 of the Agreement on Technical Barriers to Trade. The checker does
not identify the instrument, so it reads each bare article number as a Vienna
Convention article. VCLT articles 3 and 15 are single blocks, so a paragraph is
reported missing; VCLT article 2 has two paragraphs, so 2(5) is out of range.
The documents are right; the checker is wrong.

The last row is a different recogniser defect. The report prints
`25Vienna Convention on the Law of Treaties, Art. 31.` at the end of footnote
25, and the next line starts with `26L/3464...`, footnote 26. The dot form
crossed the line break and read paragraph 26. The citation to article 31 is
correct, and so is the footnote numbering.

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
| 469 | `Article 54 (1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 518 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 645 | `article 32(2)` | paragraph missing | Vienna Convention on Diplomatic Relations 1961 art. 32(2) | recogniser: other instrument |
| 1085 | `article 31. 77` | paragraph missing | VCLT art. 31; 77 is the next paragraph number | recogniser: footnote number |
| 1116 | `Article 53(1)` | paragraph missing | ICSID Convention art. 53(1) | recogniser: other instrument |
| 1128 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1134 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1142 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
| 1145 | `article 54(2)` | paragraph missing | ICSID Convention art. 54(2) | recogniser: other instrument |
| 1157 | `article 54(3)` | paragraph missing | ICSID Convention art. 54(3) | recogniser: other instrument |
| 1176 | `article 54(1)` | paragraph missing | ICSID Convention art. 54(1) | recogniser: other instrument |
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

The 55 rows are all citations to other instruments:

- 50 are the ICSID Convention: articles 27(1), 49(2), 53(1), 54(1), 54(2) and
  54(3).
- 2 are the Energy Charter Treaty: articles 10(1) and 10(2).
- 1 is the Treaty on the Functioning of the European Union: article 344.
- 1 is the Vienna Convention on Diplomatic Relations 1961: article 32(2).
- 1 is the footnote number after a reference to VCLT article 31: the judgment
  ends a sentence with `article 31.` and the next paragraph starts with `77.`.

The ICSID article 54(1) rows are the bulk of the table because the judgment is
about recognition and enforcement of ICSID awards: the provision is cited
dozens of times, always correctly. The checker reads every bare article number
as a Vienna Convention citation. VCLT articles 54, 53, 32, 27 and 10 are single
blocks, so the cited paragraphs are reported missing; article 344 is outside
the corpus range 1..85, so it is reported as an article missing. None of these
is a document error and none is corpus damage.

The judgment also cites VCLT articles 31, 32 and 17(1) correctly; those rows
are `ok`.

## Causes, counted

| Cause | Rows |
| --- | ---: |
| document | 0 |
| recogniser: other instrument | 60 |
| recogniser: footnote number | 2 |
| corpus | 0 |
| **Total** | **62** |

The two footnote rows are the same parser defect: the period form
`article N. M` allowed a newline between the period and the number. A separate
commit keeps that form on one line, so a footnote or paragraph number on the
next line is no longer read as a paragraph. After that change the two rows are
`ok`; the remaining 60 rows are still other-instrument citations, because
instrument attribution is a different problem.

## The corpus is intact

The corpus was checked for the articles involved: 2, 3, 10, 15, 27, 31, 32,
49, 53, 54 and 55. Their structure matches the Convention: article 31 has four
numbered paragraphs, article 2 has two, and the others are single blocks, some
with lettered subparagraphs. Article 344 is not a Vienna Convention article at
all. No corpus defect was found.

## `ok` is not a clean count

The `ok` column is also contaminated, because the checker cannot tell which
instrument a bare article number belongs to:

- WTO: `Article 16` is Article 16 of the DSU; `Article 2.1`, `Article 2.2`,
  `Article 12` and `Article 14.1` are TBT Agreement provisions; `ARTICLE 31` is
  the heading of the Vienna Convention text quoted by the report, not a fresh
  citation.
- Spain: `article 26` is the ECT, `Article 55` and `article 41(2)` are the
  ICSID Convention, `article 7(1)` is the UN Convention on Jurisdictional
  Immunities of States. The genuine VCLT rows are `article 17(1)`, `Article 31`
  and `Article 32`.
- Fimbank: `article 31.1` and `article 32` are genuine VCLT citations.

On these documents the tool therefore cannot count Vienna Convention citations
until it knows which instrument each citation belongs to. That is a design
decision, not a parser bug: a bare `Article 3(2)` may be the DSU or the Vienna
Convention, and only the surrounding text says which.
