# Cross-reference integrity audit

This page summarizes the check of every internal cross-reference in `corpus/crossrefs.json` and `corpus/crossrefs-state-responsibility-2001.json`, performed by `tools/check_crossref_integrity.py`.

For each reference the check verifies that:

1. the destination article exists in the corpus units of the instrument;
2. the destination article number is within the real range of the instrument (vienna-1969: 1..85, state-responsibility-2001: 1..59);
3. the cited page (the `paragraph` value, when present) is within the page count of the source PDF (vienna-1969: 69, state-responsibility-2001: 15);
4. when the reference carries a text, that text appears in the normalized text of the article that carries the reference (the citation is printed in the source article).

Whitespace and line breaks are normalized before the excerpt comparison.

## Summary

| Measure | Count |
| --- | ---: |
| Total cross-references | 75 |
| Valid cross-references | 75 |
| With a nonexistent destination | 0 |
| With a cited page out of range | 0 |
| With a text excerpt not found | 0 |

Invalid cross-references: none.

## Per instrument

| Instrument | Cross-references | Valid |
| --- | ---: | ---: |
| vienna-1969 | 60 | 60 |
| state-responsibility-2001 | 15 | 15 |
