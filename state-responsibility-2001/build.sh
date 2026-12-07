#!/usr/bin/env bash
# ------------------------------------------------------------------
# Reproducible build for the Draft Articles on Responsibility of States
# for Internationally Wrongful Acts (2001) corpus unit
# (state-responsibility-2001/units.jsonl).
#
# What it does, in order:
#   1. Downloads the declared source PDF from the ILC website.
#   2. Computes its SHA-256 and verifies it matches the declared hash.
#      If the hash differs, the script aborts: the source is not the
#      declared one, so no corpus file is produced.
#   3. Extracts the PDF text layer with PyMuPDF into a working text file.
#   4. Runs the Python extractor to produce units.jsonl from that text.
#   5. Compares the regenerated units.jsonl byte-for-byte with the
#      committed units.jsonl. If they differ, the script aborts: the
#      committed corpus is stale relative to the source, or the build is
#      not deterministic.
#
# Exit 0  -> regenerated units.jsonl is byte-identical to the committed one.
# Exit 1  -> source hash mismatch, extraction failure, or byte mismatch.
# ------------------------------------------------------------------
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="${SCRIPT_DIR}/.work"
SRC_PDF="${WORK}/sr2001.pdf"
SRC_TEXT="${WORK}/sr2001-fulltext.txt"
OUT="${SCRIPT_DIR}/units.jsonl"
EXTRACTOR="${SCRIPT_DIR}/extract.py"

# Declared source (verified: a fresh download produces an identical PDF).
SOURCE_URL='https://legal.un.org/ilc/texts/instruments/english/draft_articles/9_6_2001.pdf'
SOURCE_SHA256='1052e509f6b9c501c4cd758f4408afe2e4ccd9302b57a096db87612baa4d03be'
SOURCE_BYTES=78369

# ------------------------------------------------------------------
echo "=== Downloading source PDF ==="
mkdir -p "$WORK"
curl -fsSL --location --output "$SRC_PDF" "$SOURCE_URL"

echo "=== Verifying source SHA-256 ==="
ACTUAL_SHA=$(sha256sum "$SRC_PDF" | awk '{print $1}')
ACTUAL_BYTES=$(stat -c%s "$SRC_PDF" 2>/dev/null || stat -f%z "$SRC_PDF")
if [ "$ACTUAL_SHA" != "$SOURCE_SHA256" ]; then
  echo "FAIL: source SHA-256 mismatch"
  echo "  expected: $SOURCE_SHA256"
  echo "  actual:   $ACTUAL_SHA"
  exit 1
fi
if [ "$ACTUAL_BYTES" != "$SOURCE_BYTES" ]; then
  echo "FAIL: source byte count mismatch"
  echo "  expected: $SOURCE_BYTES"
  echo "  actual:   $ACTUAL_BYTES"
  exit 1
fi
echo "  SHA-256 OK: $SOURCE_SHA256"
echo "  bytes OK: $ACTUAL_BYTES"

# ------------------------------------------------------------------
echo "=== Extracting PDF text layer (PyMuPDF) ==="
if [ ! -f "$EXTRACTOR" ]; then
  echo "FAIL: extractor not found: $EXTRACTOR"
  exit 1
fi

# ------------------------------------------------------------------
# Set up the build environment (Python venv + pinned PyMuPDF) if missing.
# Pinning pymupdf==2.2.0 keeps the text extraction deterministic, matching
# the Vienna 1969 corpus build.
VENV_DIR="${WORK}/.venv"
VENV_PY="${VENV_DIR}/bin/python"
if [ ! -x "$VENV_PY" ]; then
  echo "=== Setting up build environment (venv + pymupdf==2.2.0) ==="
  python3 -m venv "$VENV_DIR" || { echo "FAIL: could not create venv"; exit 1; }
  "${VENV_DIR}/bin/pip" install --quiet --upgrade pip >/dev/null 2>&1 || true
  "${VENV_DIR}/bin/pip" install --quiet "pymupdf==2.2.0" || { echo "FAIL: could not install pymupdf"; exit 1; }
fi
if ! "$VENV_PY" -c "import fitz" >/dev/null 2>&1; then
  echo "FAIL: pymupdf (fitz) not importable at $VENV_PY"
  exit 1
fi

"$VENV_PY" - <<PY || { echo "FAIL: PDF text extraction failed"; exit 1; }
import fitz
from pathlib import Path
doc = fitz.open(Path("$SRC_PDF"))
parts = []
for page in doc:
    parts.append(page.get_text("text"))
Path("$SRC_TEXT").write_text("".join(parts), encoding="utf-8")
print(f"text extracted: {len(''.join(parts))} chars, {doc.page_count} pages")
PY

# ------------------------------------------------------------------
echo "=== Running extractor ==="
"$VENV_PY" "$EXTRACTOR" "$SRC_TEXT" "${OUT}.new" || {
  echo "FAIL: extractor failed"
  exit 1
}

# ------------------------------------------------------------------
echo "=== Comparing regenerated units.jsonl (byte-for-byte) ==="
if ! cmp -s "${OUT}.new" "$OUT"; then
  echo "FAIL: regenerated units.jsonl differs byte-for-byte from committed"
  echo "  committed: $(sha256sum "$OUT" | awk '{print $1}')"
  echo "  regenerated: $(sha256sum "${OUT}.new" | awk '{print $1}')"
  echo "  committed lines: $(wc -l < "$OUT")"
  echo "  regenerated lines: $(wc -l < "${OUT}.new")"
  rm -f "${OUT}.new"
  exit 1
fi

mv "${OUT}.new" "$OUT"
rm -f "$SRC_PDF" "$SRC_TEXT"
echo "OK: units.jsonl regenerated and byte-identical to committed ($OUT)"
echo "  SHA-256: $(sha256sum "$OUT" | awk '{print $1}')"
echo "  units: $(wc -l < "$OUT")"
exit 0
