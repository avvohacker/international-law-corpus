# Second witness: United Kingdom Treaty Series No. 58 (1980)

The corpus of the Vienna Convention on the Law of Treaties (1969) rests on a
single source per article: the UNTC certified text (UNTS vol. 1155, p. 331).
To obtain an independent second witness, the official United Kingdom publication
was compared article by article with the corpus.

## Source

- Title: Vienna Convention on the Law of Treaties (with annex).
- Citation: Treaty Series No. 58 (1980), Cmnd. 7964 (presented to Parliament
  by Command of Her Majesty, July 1980), published by Her Majesty's Stationery
  Office, London.
- URL: https://treaties.fcdo.gov.uk/data/Library2/pdf/1980-TS0058.pdf
  (retrieved via the Internet Archive, 9 December 2026).
- Local copy: `.tmp-source-pdfs/vienna-1969-ukts.pdf`
- SHA-256: `0bbea98f85b374052dd3f7e71bc1a73fef4f33daf9dc9930cf9bebda89cbe4c0`
- Pages used: 7-37 (preamble, Articles 1-85, annex).
- Consultant: 9 December 2026.

The same publication is also cited for Article 19 in
`docs/article-19-third-party-sources.md`.

## Method

The PDF text layer was extracted with PyMuPDF and split into 87 units matching
the corpus: preamble, Articles 1-85, annex. Each unit was compared word by word
with the corresponding unit in `vienna-1969/units.jsonl`, after normalising
whitespace, line-break hyphenation, punctuation spacing and US/UK spelling
("authorized"/"authorised"). Differences were then classified by hand.

## Result

87 units compared.

- 19 units agree exactly after normalisation: Articles 6, 8, 11, 16, 27, 29,
  32, 34, 35, 42, 49, 50, 52, 64, 73, 74, 81, 82, 83, 84.
- 68 units show differences. Of these, 67 are typographic or extraction
  artefacts and do not change the wording of a provision:
  - line-break spacing in the UNTC text layer (for example "rela tions",
    "instru ment", "con ciliators");
  - OCR errors in the UK text layer (for example "constitutent", "tb" for
    "to", "legel" for "legal", "of" for "or" in Article 28, "proces-verbal"
    and "proses-verbal", "home" for "borne" in the annex, "view" for "views"
    in the annex);
  - footnote markers printed in the UK text ("B", "c•", "e•2", "c'2");
  - quote style (curly vs. straight) and heading format ("PART i.",
    "Article 4L", "Article 31,");
  - US/UK spelling ("authorized"/"authorised", "connection"/"connexion");
  - capitalisation of Roman numerals and run-together words ("two thirds" vs.
    "two-thirds", "Secretary-General" vs. "Secretary -General").
- One unit shows a substantive disagreement:
  - Article 19(c): the corpus (ILC text) reads "in cases not **failing**
    under sub-paragraphs (a) and (b)"; the UK Treaty Series reads "in cases
    not **falling** under sub-paragraphs (a) and (b)". This is the same
    disagreement already recorded in `docs/open-claims.md` (Article 19) and in
    `docs/article-19-third-party-sources.md`. The UK reading agrees with the
    UNTC certified text and with the OAS reproduction.

## Conclusion

On substance the two witnesses agree on 86 of the 87 units. The single
disagreement is the Article 19 "failing"/"falling" question, which is already
listed as an open substantive claim and is left undecided here. No text of the
corpus was changed by this comparison.