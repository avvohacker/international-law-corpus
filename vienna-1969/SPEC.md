# Vienna Convention on the Law of Treaties (1969) — Corpus Unit Specification

## What this is

A citable, LLM-ready corpus unit for the *Vienna Convention on the Law of Treaties*,
done at Vienna on 23 May 1969, entered into force 27 January 1980 (UNTS No. 18232,
vol. 1155, p. 331). One JSONL file, one record per corpus unit: the preamble, each
Article 1–85, and the Annex. Each record carries the article index, the full faithful
text, and a source descriptor with the official URL and SHA-256 of the PDF from which
the text was extracted.

## Source (declared and verified)

- **URL:** `https://treaties.un.org/doc/Publication/UNTS/Volume%201155/volume-1155-i-18232-english.pdf`
- **SHA-256:** `7d5b98cc735797f6af66f53ba71894fc9b4f59931d3ba00e4229141fc5d0b14c`
- **Citation:** United Nations, Treaty Series, vol. 1155, p. 331 (No. 18232),
  registered ex officio on 27 January 1980. Authentic English text.
- **Depositary:** Secretary-General of the United Nations.
- **Authentic texts:** English, French, Chinese, Russian, Spanish.
- **Verification:** a fresh download of the URL above produces a byte-identical PDF
  (same SHA-256). The PDF is the depositary's published authentic English text as it
  appears in UNTS volume 1155.

## Source scan notes

The text layer of the declared source PDF has OCR misreads; a comparison against it
must expect these. The corpus unit texts follow the correct reading, not the PDF.

- `PART ii.` where the correct reading is `PART II.`
- `SECTION i.` where the correct reading is `SECTION 1.`
- `(à)` where the correct reading is `(a)`
- one illegible line on page 12 (the PDF prints garbled tokens, e.g. `(a) The d cision as 10 the action to be iaken in regara to suen proposal;`)

The state-responsibility-2001 source PDF also prints `Article l` where the correct
reading is `Article 1`.

## Corpus units (87)

| Unit | Article field | Content |
|------|--------------|---------|
| 1 | `"preamble"` | The preamble recitals: from "The States Parties to the present Convention," through "Have agreed as follows:". The two blocks of recitals are concatenated; the UNTS publication footnote ("1 Came into force…") and the ratification-list table that UNTS intersperses between them are **excluded** (they are publication apparatus, not Convention text). |
| 2–86 | `"1"` … `"85"` | Each article: its PART/heading context (e.g. "PART I. INTRODUCTION" preceding Article 1), the article heading, and the full body text. |
| 87 | `"annex"` | The Annex (conciliators, article 66 procedure). |

Articles are emitted in order: preamble, 1, 2, …, 85, annex.

## JSONL schema (per row)

```json
{"article": "<string>", "text": "<string>", "source": {"url": "…", "sha256": "…",
  "citation": "…", "depositary": "…", "authentic_texts": […], "concluded": "…",
  "entry_into_force": "…"}}
```

- `article`: `"preamble"`, `"1"`…`"85"` (as decimal strings), or `"annex"`.
- `text`: full faithful text of the unit, newline-terminated. Preserved exactly as
  extracted from the PDF text layer, including soft-hyphen line wraps (e.g.
  `"international rela \ntions"`). No paraphrase, no summarisation, no reflow.
- `source`: identical descriptor object in every row (same URL, SHA-256, citation).

## Citation convention (pinpoint)

Within the corpus, cite by article number and, where useful, by paragraph marker as it
appears in the text — e.g. *Vienna Convention on the Law of Treaties (1969), art. 2,
para. 1(a)*; *art. 84(1)*; *Annex, para. 3*. The authoritative reference is:
United Nations, Treaty Series, vol. 1155, p. 331 (No. 18232).

## Exclusions (what is not in the corpus)

- The UNTS ratification-list table and its footnote on UNTS p. 332 (not Convention text).
- UNTS page apparatus: page-break markers (`===== PAGE N =====`), page footers
  (`Vol. 1155,1-18232` and OCR variants), and page headers (`1980` / `United Nations — Treaty
  Series • Nations Unies — Recueil des Traités` / page number), all stripped.
- The signature, ratification, and declaration pages that follow the Annex in UNTS volume 1155.
- The 1969 Vienna Convention on the Law of Treaties between States and International
  Organizations or between International Organizations (1986) — a separate instrument.
- Reservations and declarations (published separately in UNTS vol. 1155, pp. 496, 501).

## Extraction notes (faithfulness)

- The PDF text layer renders the heading of Article 41 as `Article 4L` (the glyph for the
  final `1` is extracted as `L`). The extractor corrects the **article index** to `41`
  without altering the heading text or any body text. No content is changed.
- Some article headings carry a trailing comma in the text layer (e.g. `Article 31,`),
  reproduced as-is.
- Text is extracted with PyMuPDF (`fitz`) from the PDF and segmented by anchors verified
  against the extracted text. The segmentation is deterministic.

## Reproducibility

`build.sh` regenerates `units.jsonl` from the source PDF and fails (non-zero exit) if the
regenerated file differs byte-for-byte from the committed `units.jsonl`. See README.
