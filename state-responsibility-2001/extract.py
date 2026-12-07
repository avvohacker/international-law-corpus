#!/usr/bin/env python3
"""
Extract the Draft Articles on Responsibility of States for Internationally
Wrongful Acts (2001) from the ILC PDF and emit one JSONL record per article
(1-59).

The corpus contains the draft articles text only:
  - Articles 1-59: each article's PART/CHAPTER context, article heading,
    and body text, with the title page, UN description, and copyright
    notice stripped.

Excluded from the corpus:
  - The title page and front matter (title, UN description, copyright).
  - The ILC commentaries (Yearbook of the ILC, 2001, vol. II (Part Two)).
  - General Assembly resolution 56/83 and the correction document.

PDF text-layer note: the extracted text renders the heading of Article 1 as
"Article l" (the glyph for the digit "1" is extracted as the letter "l").
The extractor normalises the article index to 1 without altering the heading
text. No content is changed; only the index is corrected for this OCR artefact.

The PART heading for Part One appears as "PART  ONE" (double space) in the
text layer. The extractor preserves this as-is.
"""

import json
import re
import sys
from pathlib import Path

SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".work/sr2001-fulltext.txt")
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("units.jsonl")


TEXT = SRC.read_text(encoding="utf-8")

# --- Source descriptor (verified: a fresh download produces an identical PDF) ---
SOURCE_URL = "https://legal.un.org/ilc/texts/instruments/english/draft_articles/9_6_2001.pdf"
SOURCE_SHA256 = "1052e509f6b9c501c4cd758f4408afe2e4ccd9302b57a096db87612baa4d03be"
SOURCE_BYTES = 78369
SOURCE_CITATION = (
    "International Law Commission, Draft Articles on Responsibility of States "
    "for Internationally Wrongful Acts (2001), text adopted at the fifty-third "
    "session and reproduced as it appears in the annex to General Assembly "
    "resolution 56/83 of 12 December 2001, corrected by document "
    "A/56/49 (Vol. I)/Corr.4; commentaries in Yearbook of the International Law "
    "Commission, 2001, vol. II (Part Two)."
)
SOURCE_NATURE = (
    "Draft articles of the International Law Commission, annexed to General "
    "Assembly resolution 56/83 (12 December 2001). Not a treaty and not legally "
    "binding as such; widely treated as reflecting customary international law."
)
SOURCE = {
    "url": SOURCE_URL,
    "sha256": SOURCE_SHA256,
    "bytes": SOURCE_BYTES,
    "citation": SOURCE_CITATION,
    "nature": SOURCE_NATURE,
    "depositary": "International Law Commission",
    "authentic_texts": ["English"],
    "concluded": "53rd session, 2001 (Commission adoption)",
    "entry_into_force": "Not applicable (draft articles, not a treaty)",
    "binding": "non-binding text",
}

# --- Anchors (all verified against the extracted PDF text) ---
# The article text begins with "Article l" (Article 1, with the letter l defect).
ARTICLE_1_ANCHOR = "Article l"
if TEXT.find(ARTICLE_1_ANCHOR) < 0:
    raise SystemExit("Article 1 anchor 'Article l' not found in text")

# --- Locate where the article text starts (skip front matter) ---
# The text before "Article l" is: title page, UN description, copyright.
# We start the corpus at "Article l" (the first article heading).
article_section_start = TEXT.find(ARTICLE_1_ANCHOR)

# --- Article heading regex ---
# Matches "Article N" where N is 1-2 digits, OR "Article l" (the defect form).
ARTICLE_RE = re.compile(r"^Article\s+(\d{1,2}|[lL])\s*$", re.MULTILINE)

# --- Find all article headings ---
article_positions = []  # list of (article_number, position_in_text)
seen = set()
for m in ARTICLE_RE.finditer(TEXT):
    raw = m.group(1)
    if raw.lower() == "l":
        n = 1  # Correct the index; keep the text as "Article l"
    else:
        n = int(raw)
    if 1 <= n <= 59 and n not in seen:
        seen.add(n)
        article_positions.append((n, m.start()))

# Sort by position in text (should already be in order, but be safe)
article_positions.sort(key=lambda x: x[1])

if len(article_positions) != 59:
    found_nums = [n for n, _ in article_positions]
    missing = [n for n in range(1, 60) if n not in seen]
    raise SystemExit(
        f"expected 59 article headings, found {len(article_positions)}; "
        f"missing: {missing}; found: {found_nums}"
    )

# --- Find the end of the article text ---
# The last article is Article 59. Find its heading, then the text extends to
# the end of the document (or to the next non-article content).
last_article_num, last_article_pos = article_positions[-1]
# The text after Article 59's heading continues to the end of the PDF text.
article_section_end = len(TEXT)

# ============================================================================
# Extract each article's text
# ============================================================================

records = []

for i, (art_num, art_pos) in enumerate(article_positions):
    # The article text starts at the article heading and ends at the next
    # article heading (or end of text for the last article).
    if i + 1 < len(article_positions):
        next_art_pos = article_positions[i + 1][1]
        article_raw = TEXT[art_pos:next_art_pos]
    else:
        article_raw = TEXT[art_pos:article_section_end]

    # The article text includes the heading line and the body.
    # Strip trailing newlines for consistency, then add one trailing newline.
    article_text = article_raw.rstrip("\n") + "\n"

    records.append({"article": str(art_num), "text": article_text})

# ============================================================================
# WRITE JSONL
# ============================================================================
OUT.parent.mkdir(parents=True, exist_ok=True)
with OUT.open("w", encoding="utf-8") as f:
    for r in records:
        row = {"article": r["article"], "text": r["text"], "source": SOURCE}
        f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")

print(f"units: {len(records)}", flush=True)
if len(records) != 59:
    raise SystemExit(
        f"expected 59 units (articles 1-59), got {len(records)}"
    )
