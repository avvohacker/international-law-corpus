# Untracked witness comparison tools

`tools/check_two_witnesses.py` and `tools/check_witnesses.py` are
untracked files (not in git). They attempt to compare the corpus units
against the two witness PDFs (vienna-1969-ukts.pdf for the vienna
units, resolution-56-83.pdf for the state-responsibility-2001
units), with a small allowlist of known differences.

- `tools/check_two_witnesses.py` allows three known differences
  (vienna articles 13, 19, 67) and fails on any other difference.
  It does not work: its article segmentation misses most witness
  article boundaries, so it reports many "article N not found in
  witness" and about 41 unknown differences.
- `tools/check_witnesses.py` does not parse: it has a syntax error
  (broken string literal in the `re.sub` for the article heading).

The tracked replacement is `tools/two_witnesses.py` (comparison
logic) plus `tools/check_two_witness_declared.py` (declared list and
baseline check). It is already run in CI (step "check two-witness
declared list"). It compares the same 146 units (87 vienna + 59
state-responsibility) and accepts only vienna article 8 as a known
difference (authorized/authorised). Result: 1969 total=87
identica=51 nota=1; 2001 total=59 identica=59 nota=0.

Decision: leave both untracked files where they are. Do not add
them to the suite.
