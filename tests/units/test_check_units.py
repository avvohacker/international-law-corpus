#!/usr/bin/env python3
"""Run check_units.py against a temporary copy of the corpus."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "check_units.py"
SOURCE_PDF = REPO_ROOT / ".tmp-source-pdfs" / "vienna-1969.pdf"


def run(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), "--check", str(root)],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def _minimal_pdf(path: Path, text: str) -> None:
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


def test_real_corpus_counts() -> None:
    result = run(REPO_ROOT)
    if not SOURCE_PDF.is_file():
        assert result.returncode == 0, result.stdout + result.stderr
        return
    assert result.returncode == 0, result.stdout + result.stderr
    combined = result.stdout + result.stderr
    assert "verbatim=121" in combined, combined
    assert "typographic=1" in combined, combined
    assert "substantive=0" in combined, combined
    assert "waived=24" in combined, combined
    assert "no-page=0" in combined, combined
    assert "no-text-layer=0" in combined, combined


def test_changed_unit_fails_and_is_named() -> None:
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        if SOURCE_PDF.is_file():
            (root / "vienna-1969").mkdir(parents=True)
            shutil.copy(
                REPO_ROOT / "vienna-1969" / "units.jsonl",
                root / "vienna-1969" / "units.jsonl",
            )
            (root / ".tmp-source-pdfs").mkdir(parents=True)
            shutil.copy(SOURCE_PDF, root / ".tmp-source-pdfs" / "vienna-1969.pdf")
            path = root / "vienna-1969" / "units.jsonl"
            text = path.read_text(encoding="utf-8")
            text = text.replace("Every internationally wrongful act", "Every internationally wrongful act")
            # change a word in the preamble unit
            text = text.replace("Considering the fundamental role", "Considering the fundamental roleX")
            path.write_text(text, encoding="utf-8")
            expected = "preamble"
        else:
            (root / "vienna-1969").mkdir(parents=True)
            (root / ".tmp-source-pdfs").mkdir(parents=True)
            _minimal_pdf(
                root / ".tmp-source-pdfs" / "vienna-1969.pdf",
                "Article 1. SCOPE OF THE PRESENT CONVENTION The present Convention applies to treaties between States.",
            )
            unit = {
                "article": "1",
                "text": "Article 1. \nSCOPE OF THE PRESENT CONVENTION \nThe present Convention applies to treaties between States.",
            }
            (root / "vienna-1969" / "units.jsonl").write_text(
                json.dumps(unit) + "\n", encoding="utf-8"
            )
            path = root / "vienna-1969" / "units.jsonl"
            text = path.read_text(encoding="utf-8")
            text = text.replace("treaties between States", "treaties between Statess")
            path.write_text(text, encoding="utf-8")
            expected = "1"
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert expected in combined, combined
        assert "substantive" in combined, combined


def test_union_does_not_mask_differences() -> None:
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        return
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "repo"
        if SOURCE_PDF.is_file():
            (root / "vienna-1969").mkdir(parents=True)
            shutil.copy(
                REPO_ROOT / "vienna-1969" / "units.jsonl",
                root / "vienna-1969" / "units.jsonl",
            )
            (root / ".tmp-source-pdfs").mkdir(parents=True)
            shutil.copy(SOURCE_PDF, root / ".tmp-source-pdfs" / "vienna-1969.pdf")
            path = root / "vienna-1969" / "units.jsonl"
            text = path.read_text(encoding="utf-8")
            text = text.replace("applies to treaties between States", "applies to treaties between Statess")
            path.write_text(text, encoding="utf-8")
            expected = "1"
        else:
            (root / "vienna-1969").mkdir(parents=True)
            (root / ".tmp-source-pdfs").mkdir(parents=True)
            _minimal_pdf(
                root / ".tmp-source-pdfs" / "vienna-1969.pdf",
                "Article 1. SCOPE OF THE PRESENT CONVENTION The present Convention applies to treaties between States.",
            )
            unit = {
                "article": "1",
                "text": "Article 1. \nSCOPE OF THE PRESENT CONVENTION \nThe present Convention applies to treaties between States.",
            }
            (root / "vienna-1969" / "units.jsonl").write_text(
                json.dumps(unit) + "\n", encoding="utf-8"
            )
            path = root / "vienna-1969" / "units.jsonl"
            text = path.read_text(encoding="utf-8")
            text = text.replace("treaties between States", "treaties between Statess")
            path.write_text(text, encoding="utf-8")
            expected = "1"
        result = run(root)
        assert result.returncode == 1, result.stdout + result.stderr
        combined = result.stdout + result.stderr
        assert expected in combined, combined
        assert "substantive" in combined, combined


def test_hyphen_line_split_union() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("cu", TOOL)
    cu = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cu)
    unions = cu.load_unions(REPO_ROOT)
    entry = None
    for u in unions:
        if u.get("article") == "21" and u.get("a") == "self-" and u.get("b") == "defence":
            entry = u
            break
    assert entry is not None, unions
    assert entry["united"] == "self-defence", entry
    tokens = ["of", "self-", "defence", "taken"]
    merged, count = cu.apply_unions(tokens, unions)
    assert "self-defence" in merged, merged
    assert count >= 1, count


def main() -> int:
    tests = [
        test_real_corpus_counts,
        test_changed_unit_fails_and_is_named,
        test_union_does_not_mask_differences,
        test_hyphen_line_split_union,
    ]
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