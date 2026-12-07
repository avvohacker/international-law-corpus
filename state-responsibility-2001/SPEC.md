# Draft Articles on Responsibility of States for Internationally Wrongful Acts (2001) — Corpus Unit Specification

## What this is

A citable, LLM-ready corpus unit for the *Draft Articles on Responsibility of States for Internationally Wrongful Acts (2001)*, adopted by the International Law Commission at its fifty-third session and reproduced as it appears in the annex to General Assembly resolution 56/83 of 12 December 2001, corrected by document A/56/49 (Vol. I)/Corr.4. One JSONL file, one record per corpus unit: each Article 1–59. Each record carries the article number, the full faithful text, and a source descriptor with the official URL and SHA-256 of the PDF from which the text was extracted.

## Source (declared and verified)

- **URL:** `https://legal.un.org/ilc/texts/instruments/english/draft_articles/9_6_2001.pdf`
- **SHA-256:** `1052e509f6b9c501c4cd758f4408afe2e4ccd9302b57a096db87612baa4d03be`
- **Bytes:** 78,369
- **Citation:** International Law Commission, Draft Articles on Responsibility of States for Internationally Wrongful Acts (2001), text adopted at the fifty-third session and reproduced as it appears in the annex to General Assembly resolution 56/83 of 12 December 2001, corrected by document A/56/49 (Vol. I)/Corr.4; commentaries in Yearbook of the International Law Commission, 2001, vol. II (Part Two).
- **Nature:** Draft articles of the International Law Commission. Not a treaty and not legally binding as such. The draft articles are annexed to General Assembly resolution 56/83 (12 December 2001) and reflect the Commission's work; they are widely treated as reflecting customary international law, but the corpus records the text as adopted by the Commission, without asserting its legal status.
- **Verification:** A fresh download of the URL above produces a byte-identical PDF (same SHA-256, same byte count). The PDF is the Commission's published English text as corrected by A/56/49 (Vol. I)/Corr.4.

## Corpus units (59)

| Unit | Article field | Content |
|------|--------------|---------|
| 1–59 | `"1"` … `"59"` | Each article: the PART heading context (e.g. "PART ONE. THE INTERNATIONALLY WRONGFUL ACT OF A STATE"), the CHAPTER heading context (e.g. "CHAPTER I. GENERAL PRINCIPLES"), the article heading (e.g. "Article 1"), and the full body text. |

Articles are emitted in order: 1, 2, …, 59. There is no preamble, no annex, and no separate front matter in the corpus.

## JSONL schema (per row)

```json
{"article": "<string>", "text": "<string>", "source": {"url": "…", "sha256": "…",
  "citation": "…", "bytes": …, "nature": "…"}}
```

- `article`: `"1"` … `"59"` (as decimal strings).
- `text`: full faithful text of the unit, newline-terminated. Preserved exactly as extracted from the PDF text layer, including the text-layer defects described below. No paraphrase, no summarisation, no reflow, no correction.
- `source`: identical descriptor object in every row (same URL, SHA-256, bytes, citation, nature).

## Citation convention (pinpoint)

Within the corpus, cite by article number — e.g. *Draft Articles on Responsibility of States for Internationally Wrongful Acts (2001), art. 4*; *art. 12*; *art. 42*. The authoritative reference is: International Law Commission, Draft Articles on Responsibility of States for Internationally Wrongful Acts (2001), annexed to General Assembly resolution 56/83 of 12 December 2001.

## Exclusions (what is not in the corpus)

- The title page, the UN document description, and the copyright notice on the first two pages of the PDF (publication apparatus, not draft article text).
- The ILC commentaries (published in Yearbook of the ILC, 2001, vol. II (Part Two)) — not part of the draft articles text.
- General Assembly resolution 56/83 itself (the resolution adopting the draft articles) — a separate document.
- Document A/56/49 (Vol. I)/Corr.4 (the correction) — the correction is incorporated in the PDF text already.

## Extraction notes (faithfulness)

- The PDF text layer renders the heading of Article 1 as `Article l` (the glyph for the digit `1` is extracted as the letter `l`). The extractor corrects the **article index** to `1` without altering the heading text or any body text. No content is changed; only the index is corrected for this OCR artefact.
- The PART headings in the text layer show `PART  ONE`, `PART TWO`, `PART THREE`, `PART FOUR` (with an extra space in `PART  ONE` but the word `PART` is intact). The extractor preserves these as-is.
- Text is extracted with PyMuPDF (`fitz`) from the PDF and segmented by article anchors verified against the extracted text. The segmentation is deterministic.

## Text-layer defects documented in this source

The PDF text layer has known rendering defects. They are preserved as-is in the corpus; they are documented here for transparency. No correction is applied.

1. **Article 1 heading: `Article l` (letter l for digit 1).**
   The heading of Article 1 appears as `Article l` in the extracted text. The digit `1` is rendered as the letter `l`. The article body is otherwise intact.
   Exact text as stored: `Article l\nResponsibility of a State for its internationally wrongful acts\n\nEvery internationally wrongful act of a State entails the international responsibility of that State.`
   Probably should say: `Article 1` (heading), with the body unchanged.

2. **PART heading spacing: `PART  ONE` (double space).**
   The heading for Part One appears as `PART  ONE` with two spaces between `PART` and `ONE`. The word `PART` itself is intact (not `ART` as might appear in a more degraded extraction). The extractor preserves this spacing as-is.
   Exact text as stored: `PART  ONE\nTHE INTERNATIONALLY WRONGFUL ACT OF A STATE`

3. **No backslash-in-parentheses defects found.**
   The user's preliminary check suggested parentheses might appear with a backslash (e.g. `\(a\)` instead of `(a)`). On extraction with PyMuPDF 2.2.0, no such pattern appears in the text layer. The subparagraph labels appear as `(a)`, `(b)`, etc. without backslash artefacts. If a different extraction method or PDF reader produces backslash-in-parentheses, that is a text-layer artefact of that reader, not of this corpus.

## Reproducibility

`build.sh` regenerates `units.jsonl` from the source PDF and fails (non-zero exit) if the regenerated file differs byte-for-byte from the committed `units.jsonl`. See README.
