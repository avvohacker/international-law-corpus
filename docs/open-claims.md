# Open article claims

These phrases are not supported by the article they cite. They are recorded here
so that the article-claims checker treats them as known and open. If any of them
disappears or changes, the checker fails again. New unsupported phrases also
make it fail.

```json
[]
```


# Open label-confusion claims

These internal references are recorded as known and open. The label-confusion
checker treats them as accepted. If any of them disappears or changes, the
checker fails again. New suspicious references also make it fail.

```json
[]
```


# Open substantive text differences (ILC vs UNTS)

These three differences between the ILC text and the UNTC certified text change
the wording of the provision. They are recorded here, not resolved: the decision
on which text is authoritative is left to the reader. Each row gives both texts
side by side, the source of each, and what would be needed to decide.

| Article | ILC text (reproduced) | UNTC text (certified) | Source (ILC) | Source (UNTC) | What would be needed to decide |
|---|---|---|---|---|---|
| 13 | "It is otherwise established that those States were agreed that the exchange of instruments **should** have that effect." | "It is otherwise established that those States were agreed that the exchange of instruments **shall** have that effect." | ILC PDF, `https://legal.un.org/ilc/texts/instruments/english/conventions/1_1_1969.pdf` (consulted 9 December 2026) | UNTC certified text, UNTS vol. 1155, p. 331 (No. 18232), PDF `.tmp-source-pdfs/vienna-1969.pdf` (SHA-256 `7d5b98cc735797f6af66f53ba71894fc9b4f59931d3ba00e4229141fc5d0b14c`) | The original adopted text and the ILC commentary; the other authentic-language versions (French, Chinese, Russian, Spanish) of the Convention. |
| 19 | "In cases not **failing** under sub-paragraphs (a) and (b), the reservation is incompatible with the object and purpose of the treaty." | "In cases not **falling** under sub-paragraphs (a) and (b), the reservation is incompatible with the object and purpose of the treaty." | ILC PDF, `https://legal.un.org/ilc/texts/instruments/english/conventions/1_1_1969.pdf` (consulted 9 December 2026) | UNTC certified text, UNTS vol. 1155, p. 331 (No. 18232), PDF `.tmp-source-pdfs/vienna-1969.pdf` (SHA-256 `7d5b98cc735797f6af66f53ba71894fc9b4f59931d3ba00e4229141fc5d0b14c`) | The original adopted text and the travaux préparatoires of the 1968-1969 Vienna Conference; the ILC Yearbook. |
| 67 | "Any act **of declaring** invalid, terminating, withdrawing from or suspending the operation of a treaty..." | "Any act **declaring** invalid, terminating, withdrawing from or suspending the operation of a treaty..." | ILC PDF, `https://legal.un.org/ilc/texts/instruments/english/conventions/1_1_1969.pdf` (consulted 9 December 2026) | UNTC certified text, UNTS vol. 1155, p. 331 (No. 18232), PDF `.tmp-source-pdfs/vienna-1969.pdf` (SHA-256 `7d5b98cc735797f6af66f53ba71894fc9b4f59931d3ba00e4229141fc5d0b14c`) | The original adopted text; the other authentic-language versions of the Convention. |


# False differences (removed from the count of 24)

Two of the 24 article-level differences are not real differences between the two
texts:

- **Article 1**: the two texts are identical once headings and page apparatus are
  stripped (the "PART I. INTRODUCTION" heading is page apparatus, not treaty text).
- **Article 40**: the UNTC PDF text layer is garbled ("d cision as 10 the action
  to be iaken in regara to suen proposal"), but the intended wording is the same
  as the ILC text ("the decision as to the action to be taken in regard to such
  proposal"). This is a text-layer defect, not a content difference.

These two are removed from the count: 24 - 2 = 22 real differences (19
typographic + 3 substantive).


# Resolved open claims

Two previously open points were closed after checking the sources named by each
point. The three substantive text differences (articles 13, 19, 67) remain open
and are unchanged.

## Entry into force 27 January 1980 (article 84(1)) — resolved, supported

The method page attributes the date 27 January 1980 to article 84(1). The
registered UNTC text states the date and cites that article:

- UNTC certified text, `.tmp-source-pdfs/vienna-1969.pdf` (UNTS vol. 1155,
  p. 331, No. 18232), page 2, footnote 1: "Came into force on 27 January 1980,
  i.e., on the thirtieth day following the date of deposit of the thirty-fifth
  instrument of ratification or accession with the Secretary-General of the United
  Nations, in accordance with article 84 (1):". Page 1 of the same document
  reads "Registered ex officio on 27 January 1980."
- ILC PDF, `https://legal.un.org/ilc/texts/instruments/english/conventions/1_1_1969.pdf`,
  page 1: "Entered into force on 27 January 1980." Article 84 in both texts states
  only the rule (thirty days after the thirty-fifth instrument); the date is
  given by the registration apparatus, which cites article 84(1).

Conclusion: the phrase "Entry into force 27 January 1980 (article 84(1))" is
supported by the registered text, which gives the date and attributes it to
article 84(1).

## article 30, paragraph 4(6) — resolved, defect cleared

The suspicious reference in `vienna-1969/units.jsonl` (article 40) read
"article 30, paragraph 4(6)" (digit 6). The certified UNTC text now reads
"article 30, paragraph 4 (b)" after the typographic repair. The ILC PDF confirms
the label is a letter, not a digit:

- ILC PDF, `https://legal.un.org/ilc/texts/instruments/english/conventions/1_1_1969.pdf`,
  page 10 (article 30, paragraph 4): "(a) As between States parties to both
  treaties the same rule applies as in paragraph 3; (o) As between a State party
  to both treaties and a State party to only one of the treaties..." — the printed
  label is (b), rendered as "(o)" by the text layer. No "(6)" appears.
- ILC PDF, page 15 (article 40, paragraph 4): "article 30, paragraph 4(6),"
  appears in the text layer, i.e. the digit 6 is an extraction artefact of the
  same kind; the printed label is (b).

Conclusion: the digit 6 was a misread of the letter b. The reference is
"article 30, paragraph 4 (b)", and the corpus now reads that. The point is
closed.
