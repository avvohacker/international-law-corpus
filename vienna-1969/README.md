# vienna-1969 — Vienna Convention on the Law of Treaties (1969)

One corpus unit: the authentic English text of the Vienna Convention on the Law of
Treaties (1969), done at Vienna on 23 May 1969, entered into force 27 January 1980
(UNTS No. 18232, vol. 1155, p. 331), split into 87 JSONL units — preamble, Articles 1–85,
and the Annex — each with full text and a source descriptor (URL + SHA-256).

**What is there:** `units.jsonl` (87 units, 61,467 characters of treaty text) and
`SPEC.md` (schema, citation convention, exclusions, extraction notes).
**What is missing:** reservations and declarations (UNTS vol. 1155, pp. 496, 501),
the 1986 State–international-organization Convention, and the other authentic-language
texts (French, Chinese, Russian, Spanish) — each is a separate instrument or text.
**How to reconstruct:** `bash vienna-1969/build.sh` downloads the declared source PDF
(https://treaties.un.org/doc/Publication/UNTS/Volume%201155/volume-1155-i-18232-english.pdf,
SHA-256 `7d5b98cc735797f6af66f53ba71894fc9b4f59931d3ba00e4229141fc5d0b14c`), verifies
the hash, extracts the text with PyMuPDF, regenerates `units.jsonl`, and fails if the
result differs byte-for-byte from the committed file. The build downloads the PDF and
is intentionally manual: a slow network must not block commits.

**Automated check:** `.github/workflows/check.yml` runs on every push and pull request
to `main` on a clean runner. It runs `python tools/validate.py corpus/manifest.json`,
which validates every `units.jsonl` against the SPEC.md schema and the manifest — required
fields and types, unique non-empty article, identical source across all rows, no control
characters in text, expected unit count, and JSONL SHA-256 — without re-downloading the
PDF. The full build (with PDF download) is the manual `bash build.sh`.

**Query:** `python tools/query.py vienna-1969/units.jsonl 41` searches by article id
(here article 41); `python tools/query.py vienna-1969/units.jsonl "pacta sunt"` searches
by words (all must match) and prints every matching unit with its source descriptor. The
first argument is always the path to the JSONL corpus; the rest is one article id or one or
more search words. `python tools/query.py vienna-1969/units.jsonl` with no arguments prints
usage.

**Validate:** `python tools/validate.py corpus/manifest.json` validates every instrument in
the manifest; `python tools/validate.py vienna-1969/units.jsonl` validates one corpus.
Both live in `tools/`, read-only over the JSONL.
