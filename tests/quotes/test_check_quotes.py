#!/usr/bin/env python3
"""Run check_quotes.py against a temporary copy of the corpus.

The negative test changes one word inside a quotation and checks that the
checker exits 1 and names that quotation.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_quotes.py"

SOURCE_PDF = REPO_ROOT / ".tmp-source-pdfs" / "vienna-1969.pdf"


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), "--check", str(root)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def _minimal_pdf(path: Path, text: str) -> None:
    """Write a tiny one-page PDF containing the given text."""
    content = "BT /F1 12 Tf 72 720 Td (" + text.replace("(", "\\(").replace(")", "\\)") + ") Tj ET"
    objects = []
    objects.append("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    objects.append("2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n")
    objects.append(
        "3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        "/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
    )
    objects.append(
        "4 0 obj\n<< /Length %d >>\nstream\n%s\nendstream\nendobj\n"
        % (len(content), content)
    )
    objects.append(
        "5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n"
    )
    body = "".join(objects)
    offsets = []
    current = len("%PDF-1.4\n")
    for obj in objects:
        offsets.append(current)
        current += len(obj)
    xref_offset = current
    xref = "xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        xref += "%010d 00000 n \n" % offset
    trailer = (
        "trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref_offset)
    )
    path.write_bytes(("%PDF-1.4\n" + body + xref + trailer).encode("latin-1"))


def test_real_corpus_is_all_verbatim() -> None:
    result = run(REPO_ROOT)
    if not SOURCE_PDF.is_file():
        assert result.returncode == 0, result.stdout + result.stderr
        return
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "verbatim=15" in combined, combined
    assert "differs=0" in combined, combined
    assert "not-found=0" in combined, combined
    assert "no-source=0" in combined, combined


def test_changed_quotation_fails_and_is_named() -> None:
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        (root / "vienna-1969").mkdir(parents=True)
        text = (REPO_ROOT / "vienna-1969" / "units.jsonl").read_text(encoding="utf-8")
        text = text.replace('\\"Treaty\\"', '\\"Tretay\\"')
        (root / "vienna-1969" / "units.jsonl").write_text(text, encoding="utf-8")
        (root / ".tmp-source-pdfs").mkdir(parents=True)
        _minimal_pdf(
            root / ".tmp-source-pdfs" / "vienna-1969.pdf",
            'Article 2 USE OF TERMS "Treaty" means an international agreement',
        )
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert "'Tretay'" in combined, combined
        assert "differs" in combined, combined


def main() -> int:
    tests = [test_real_corpus_is_all_verbatim, test_changed_quotation_fails_and_is_named]
    failures = 0
    for test in tests:
        try:
            test()
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {test.__name__}: {exc}")
        else:
            print(f"PASS {test.__name__}")
    print()
    print(f"{len(tests) - failures}/{len(tests)} tests passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
PY