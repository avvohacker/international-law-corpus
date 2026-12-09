# Text defects

Differences between the Vienna Convention units and the ILC PDF text, classified
as extraction defects or substantial differences. Typographic differences are
not listed here. Each entry records the article, our text, the ILC text, the
position in our unit text, and the family.

```json
[]
```

## Reviewed and removed (11 inferred defects)

The 11 inferred defects formerly recorded in `corpus/text-defects.json` (pruned by
commit b160957) were reviewed against the UNTC certified PDF
(`.tmp-source-pdfs/vienna-1969.pdf`, UNTS vol. 1155, p. 331). All 11 are
extraction errors in the PDF text layer, not text defects: the PDF itself prints
the garbled label, and the intended reading is the letter label.

| # | Article | As printed | Intended | Reason |
|---|---|---|---|---|
| 1 | 7(2) | `(6)` | `(b)` | PDF text layer prints a digit; sequence requires (b). |
| 2 | 12(2) | `(o)` | `(b)` | PDF text layer prints (o); sequence requires (b). |
| 3 | 30(4) | `(o)` | `(b)` | PDF text layer prints (o); sequence requires (b). |
| 4 | 40(2) | `d cision as 10 ... iaken ... regara ... suen` | `decision as to ... taken ... regard ... such` | PDF text layer is garbled; intended wording matches ILC text. |
| 5 | 40(4) | `paragraph 4(6)` | `paragraph 4(b)` | Same b/6 substitution as above. |
| 6 | 41(2) | `paragraph l(a)` | `paragraph 1(a)` | PDF text layer prints l for digit 1. |
| 7 | 54 | `(6)` | `(b)` | PDF text layer prints a digit; sequence requires (b). |
| 8 | 56(1) | `(à)` | `(a)` | PDF text layer prints an accented glyph. |
| 9 | 56(1) | `(6)` | `(b)` | PDF text layer prints a digit. |
| 10 | 79(1) | `(à)` | `(a)` | PDF text layer prints an accented glyph. |
| 11 | 79(2) | `(6)` | `(b)` | PDF text layer prints a digit. |

None of these are text defects; none are added to this file's defect list. The
JSON defect list stays empty.

