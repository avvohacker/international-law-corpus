#!/usr/bin/env python3
"""
Extract the Vienna Convention on the Law of Treaties (1969) authentic English
text from the UNTC registered PDF (UNTS vol. 1155, No. 18232, p. 331) and
emit one JSONL record per corpus unit: preamble, each Article 1-85, and the
Annex.

The corpus contains the Convention text only:
  - preamble: the recitals (from "The States Parties..." to "Have agreed as
    follows:"), excluding the UNTS publication footnote ("1 Came into force...")
    and the ratification-list table that the UNTS volume intersperses between
    the two recital blocks;
  - Articles 1-85: each article's heading and body, with UNTS page apparatus
    (page-break markers "===== PAGE N =====", page footers "Vol. 1155,...",
    and page headers "1980 / United Nations — Treaty Series / NNN") stripped;
  - Annex: the conciliators annex, with the same apparatus stripped.

Excluded from the corpus (not Convention text):
  - the UNTS ratification-list table and its footnote on p. 332;
  - UNTS page apparatus (headers, footers, page-break markers);
  - the signature, ratification and declaration pages that follow the Annex
    in the UNTS volume.

PDF text-layer note: the extracted text renders the heading of Article 41 as
"Article 4L" (the glyph for the final "1" is extracted as "L"). The extractor
normalises the article index to 41 without altering the heading text. No
content is changed; only the index is corrected for this OCR artefact.
"""

import json
import re
import sys
from pathlib import Path

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".work/vclt-fulltext.txt")
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("units.jsonl")

TEXT = SRC.read_text(encoding="utf-8")

# --- Source descriptor (verified: a fresh download produces an identical PDF) ---
SOURCE_URL = (
    "https://treaties.un.org/doc/Publication/UNTS/Volume%201155/"
    "volume-1155-i-18232-english.pdf"
)
SOURCE_SHA256 = "7d5b98cc735797f6af66f53ba71894fc9b4f59931d3ba00e4229141fc5d0b14c"
SOURCE_CITATION = (
    "United Nations, Treaty Series, vol. 1155, p. 331 (No. 18232), "
    "registered ex officio on 27 January 1980. Authentic English text."
)
SOURCE = {
    "url": SOURCE_URL,
    "sha256": SOURCE_SHA256,
    "citation": SOURCE_CITATION,
    "depositary": "Secretary-General of the United Nations",
    "authentic_texts": ["English", "French", "Chinese", "Russian", "Spanish"],
    "concluded": "23 May 1969, Vienna",
    "entry_into_force": "27 January 1980 (article 84(1))",
    "binding": "treaty in force",
}

# --- Anchors (all verified against the extracted PDF text) ---
PREAMBLE_START = "The States Parties to the present Convention,"
B1_END = "freedoms for all,"          # end of first recital block
B2_START = "Believing that the codification"
HAVE = "Have agreed as follows:"
ANNEX_BODY = "A list of conciliators consisting of qualified jurists"
ANNEX_END = "expenses of the Commission shall be borne by the United Nations."
ARTICLE_RE = re.compile(r"^Article\s+(\d{1,2})([Ll]?)(.?)\s*$")

# --- Locate Convention text boundaries ---
i_start = TEXT.find(PREAMBLE_START)
if i_start < 0:
    raise SystemExit(f"preamble anchor missing: {PREAMBLE_START!r}")
i_b1end = TEXT.find(B1_END)
if i_b1end < 0:
    raise SystemExit("first recital-block end anchor missing")
i_b2start = TEXT.find(B2_START)
if i_b2start < 0:
    raise SystemExit("second recital-block start anchor missing")
i_have = TEXT.find(HAVE)
if i_have < 0:
    raise SystemExit("preamble close anchor missing")
i_annex_body = TEXT.find(ANNEX_BODY)
if i_annex_body < 0:
    raise SystemExit("Annex body anchor missing")
i_annex_end = TEXT.find(ANNEX_END)
if i_annex_end < 0:
    raise SystemExit("Annex end anchor missing")

# ============================================================================
# PREAMBLE — recitals only (two blocks concatenated, UNTS apparatus excluded)
# ============================================================================
# Block 1: from "The States Parties..." to end of "Having in mind..." recital.
b1 = TEXT[i_start : i_b1end + len(B1_END)]
# Block 2: from "Believing that the codification..." to just before "Have agreed
# as follows:".
b2 = TEXT[i_b2start : i_have]
# Close: "Have agreed as follows:" (the preamble ends here; the operative text
# begins with "PART I. INTRODUCTION" which belongs to Article 1).
preamble_text = b1 + "\n" + b2 + "\n" + HAVE + "\n"
# Sanity: no UNTS apparatus must have leaked into the preamble.
for forbidden in ("Argentina", "Came into force", "Vol. 1155", "PAGE 3",
                  "Nations Unies", "1980\n", "1980 "):
    if forbidden in preamble_text:
        raise SystemExit(f"preamble contains forbidden text: {forbidden!r}")

# ============================================================================
# OPERATING TEXT (articles 1-85) — from "PART I. INTRODUCTION" / Article 1 to
# the Annex heading. Strip UNTS page apparatus before splitting into articles.
# ============================================================================
# The operative text starts at the first "PART" heading that precedes Article 1.
# Locate "PART" just before Article 1.
i_article_section_start = i_have  # start searching after the preamble close
part_m = re.search(r"PART\s+[ivx]+\b", TEXT[i_have:], re.IGNORECASE)
if part_m:
    art_section_start = i_have + part_m.start()
else:
    # fallback: start at "Article 1." heading
    art_section_start = i_have

# Operative text runs from the PART heading to the Annex heading (exclusive).
# Locate the "ANNEX" heading that precedes the Annex body.
annix_search_from = i_annex_body
annix_h = TEXT.rfind("\nANNEX\n", 0, annix_search_from)
if annix_h < 0:
    annix_h = TEXT.rfind("ANNEX", 0, annix_search_from)
    if annix_h < 0:
        raise SystemExit("ANNEX heading not found")
    if annix_h > annix_search_from:
        raise SystemExit("ANNEX heading after Annex body — unexpected")
art_section_end = annix_h + 1  # exclusive end (include the newline that closes the last page number, so standalone page-number lines are matched by the line-based stripper)

operative_raw = TEXT[art_section_start:art_section_end]

# --- Strip UNTS page apparatus from the operative text ---
def strip_apparatus(s):
    # 1. Page-break markers: "===== PAGE N =====" on their own line.
    s = re.sub(r"\n===== PAGE \d+ =====\n", "\n", s)
    # 2. Page footers: lines containing the word "Vol" (always "Vol. 1155,...").
    s = re.sub(r"^.*\bVol\b.*\n", "", s, flags=re.MULTILINE)
    # 3. Page headers carrying the bilingual series name "Nations Unies".
    s = re.sub(r"^.*Nations Unies.*\n", "", s, flags=re.MULTILINE)
    # 4. Standalone publication-year lines ("1980" on its own line).
    s = re.sub(r"^1980\s*\n", "", s, flags=re.MULTILINE)
    # 5. Standalone UNTS page-number lines (3-4 digit integers on their own
    #    line). These never occur in the Convention text (article/paragraph
    #    numbers are written with a trailing dot or as "Article N.").
    s = re.sub(r"^\d{3,4}\s*\n", "", s, flags=re.MULTILINE)
    return s

operative = strip_apparatus(operative_raw)

# --- Split operative text into per-article units ---
lines = operative.split("\n")
starts = []  # (article_number, line_index)
seen = set()
for idx, ln in enumerate(lines):
    m = ARTICLE_RE.match(ln.strip())
    if not m:
        continue
    n = int(m.group(1))
    if m.group(2):           # OCR artefact "Article 4L" -> 41
        n = n * 10 + 1
    if 1 <= n <= 85 and n not in seen:
        seen.add(n)
        starts.append((n, idx))
starts.sort(key=lambda x: x[1])

if len(starts) != 85:
    missing = [n for n in range(1, 86) if n not in seen]
    raise SystemExit(f"expected 85 article headings, found {len(starts)}; "
                     f"missing: {missing}")

# Preamble unit emitted first.
records = []
if preamble_text.strip():
    records.append({"article": "preamble", "text": preamble_text})

prev_end = 0
for i, (n, li) in enumerate(starts):
    # All lines belonging to this unit: from the previous article's end
    # (prev_end) up to the next article's heading (exclusive). This includes
    # any PART/heading lead lines (e.g. "PART I. INTRODUCTION" before art. 1)
    # and any blank lines separating this article from the next.
    is_last = (i + 1 == len(starts))
    next_li = len(lines) if is_last else starts[i + 1][1]
    all_lines = lines[prev_end:next_li]
    # Faithful reconstruction: join with newlines. For every article except the
    # last, append one trailing newline (every source line is terminated by \n
    # in the file). The last article's slice already contains the operative
    # text's trailing newlines, so no extra newline is added there.
    if is_last:
        block = "\n".join(all_lines)
    else:
        block = "\n".join(all_lines) + "\n"
    records.append({"article": str(n), "text": block})
    prev_end = next_li

# ============================================================================
# ANNEX — from "ANNEX" heading to end of annex body (apparatus already stripped
# by operating-text cleaning, but the Annex is outside the operative section).
# ============================================================================
# The Annex text in the source includes the "ANNEX" heading and the apparatus
# that follows it (page header/footer for the Annex's page). Strip those.
annex_raw = TEXT[annix_h : i_annex_end + len(ANNEX_END)]
# Trim trailing newlines after the Annex end anchor.
end = i_annex_end + len(ANNEX_END)
while end < len(TEXT) and TEXT[end] == "\n":
    end += 1
annex_raw = TEXT[annix_h:end]
annex = strip_apparatus(annex_raw)
# Ensure the unit begins with the "ANNEX" heading.
annex = annex.lstrip("\n")
if not annex.startswith("ANNEX"):
    annex = "ANNEX\n" + annex
annex = annex.rstrip("\n") + "\n"

records.append({"article": "annex", "text": annex})

# ============================================================================
# WRITE JSONL
# ============================================================================
OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w", encoding="utf-8") as f:
    for r in records:
        row = {"article": r["article"], "text": r["text"], "source": SOURCE}
        f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

print(f"units: {len(records)}", flush=True)
if len(records) != 87:
    raise SystemExit(f"expected 87 units (preamble + 85 articles + annex), "
                     f"got {len(records)}")
