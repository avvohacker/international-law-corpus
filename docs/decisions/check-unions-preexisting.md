# Pre-existing substantive units with the hyphen unions applied

`tools/check_units.py` applies the unions declared in
`data/hyphen_unions.json` to the token stream extracted from the source
PDF, before comparing it with each unit text. With that union applied,
the check reports exactly four units as substantive. These four are
pre-existing: they are not caused by the hyphen unions or by any
repair.

- vienna-1969 article 5 (page 4)
- vienna-1969 article 13 (page 5)
- state-responsibility-2001 article 1 (page 2)
- state-responsibility-2001 article 21 (page 6)

The verdicts are "substantive: the unit text is not a subsequence of
the PDF text".

## Witness comparison of the four pre-existing units

Second witness: vienna-1969-ukts.pdf for the vienna units,
resolution-56-83.pdf for the state-responsibility-2001 units.

- vienna-1969 article 5: the unit prints "PART II." and "SECTION 1.";
  the primary PDF prints "PART ii." and "SECTION i."; the witness prints
  "PART II." and "Section 1 .".
- vienna-1969 article 13: the unit prints lowercase "the" and "it" after
  the (a)/(b) markers and "should" in the last clause; the primary
  prints "The"/"It" and "shall"; the witness prints lowercase "the"/"it"
  and "should".
- state-responsibility-2001 article 1: the unit prints "Article 1"; the
  primary prints "Article l"; the witness prints "Article 1".
- state-responsibility-2001 article 21: the unit prints "self-defence"
  united; the primary splits it as "self-" / "defence"; the witness
  prints "self-defence" united.

Decision: in all four cases the unit text is the correct one and the
primary PDF is the one that deviates. No unit is corrected; the
divergence is declared here and the row stays red.
