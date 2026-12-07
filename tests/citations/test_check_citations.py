#!/usr/bin/env python3
"""Run check_citations.py against the fixtures in this directory.

Usage:
    python3 tests/citations/test_check_citations.py

The fixtures cover the three states the checker can report:

    good.md                       every reference is ok
    article-missing.md            the article is not in the corpus
    paragraph-missing.md          the paragraph is out of range
    single-block-paragraph.md     an article without numbered paragraphs is
                                  cited with a paragraph number
    heading-and-ranges.md         a heading is excluded and a list and a range
                                  are expanded
    mixed.md                      one valid and one invalid reference, so the
                                  whole file must fail
    text-defects.md                a certain defect, an inferred defect and two
                                  clean passages

The script exits non-zero if any assertion fails, and is run by the "corpus
check" workflow on every push and pull request to main.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
TOOL = REPO_ROOT / "tools" / "check_citations.py"


def run(*args: str | Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(TOOL), *[str(a) for a in args]],
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
    )


def payload(result: subprocess.CompletedProcess) -> dict:
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise AssertionError(
            f"invalid JSON output: {exc}\n"
            f"stdout: {result.stdout}\nstderr: {result.stderr}"
        )


def states(result: subprocess.CompletedProcess) -> list[str]:
    return [reference["state"] for reference in payload(result)["references"]]


def test_good_file_is_all_ok() -> None:
    result = run("--json", HERE / "good.md")
    assert result.returncode == 0, result.stdout + result.stderr
    summary = payload(result)["summary"]
    assert summary == {
        "files": 1,
        "references": 7,
        "ok": 7,
        "article_missing": 0,
        "paragraph_missing": 0,
        "excluded_headings": 0,
        "errors": 0,
        "warnings": 5,
        "warnings_certain": 5,
        "warnings_inferred": 5,
    }, summary
    assert set(states(result)) == {"ok"}, states(result)
    assert payload(result)["warnings"], "art. 41 references must warn"


def test_article_missing_is_an_error() -> None:
    result = run("--json", HERE / "article-missing.md")
    assert result.returncode == 1, result.stdout + result.stderr
    summary = payload(result)["summary"]
    assert summary["article_missing"] == 2, summary
    assert set(states(result)) == {"article missing"}, states(result)
    assert all(
        "not in the corpus" in reference["message"]
        for reference in payload(result)["references"]
    )


def test_paragraph_missing_is_an_error() -> None:
    result = run("--json", HERE / "paragraph-missing.md")
    assert result.returncode == 1, result.stdout + result.stderr
    summary = payload(result)["summary"]
    assert summary["paragraph_missing"] == 2, summary
    assert set(states(result)) == {"ok", "paragraph missing"}, states(result)


def test_single_block_article_with_paragraph_is_an_error() -> None:
    result = run("--json", "--fix-hint", HERE / "single-block-paragraph.md")
    assert result.returncode == 1, result.stdout + result.stderr
    broken = [
        reference
        for reference in payload(result)["references"]
        if reference["state"] == "paragraph missing"
    ]
    assert len(broken) == 2, broken
    assert all("no numbered paragraphs" in reference["message"] for reference in broken)
    assert all(
        reference["fix_hint"] and "art. 6" in reference["fix_hint"]
        for reference in broken
    ), broken


def test_mixed_file_fails_on_one_error() -> None:
    result = run("--json", HERE / "mixed.md")
    assert result.returncode == 1, result.stdout + result.stderr
    summary = payload(result)["summary"]
    assert summary["ok"] == 1 and summary["errors"] == 1, summary
    assert set(states(result)) == {"ok", "paragraph missing"}, states(result)


def test_fix_hint_for_out_of_range_paragraph() -> None:
    result = run("--json", "--fix-hint", HERE / "paragraph-missing.md")
    hints = [
        reference["fix_hint"]
        for reference in payload(result)["references"]
        if reference["state"] == "paragraph missing"
    ]
    assert hints and all(hint and "1..2" in hint for hint in hints), hints


def test_human_output_reports_location_and_summary() -> None:
    result = run(HERE / "good.md")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "tests/citations/good.md:3:20" in result.stdout, result.stdout
    assert "7 ok, 0 article missing, 0 paragraph missing" in result.stdout, result.stdout
    assert "text defect at this passage" in result.stdout, result.stdout
    assert "5 text-defect warning(s)" in result.stdout, result.stdout


def test_footnote_number_after_a_full_stop_is_not_a_paragraph() -> None:
    result = run("--json", HERE / "footnote-after-dot.md")
    assert result.returncode == 0, result.stdout + result.stderr
    references = payload(result)["references"]
    assert len(references) == 1, references
    assert references[0]["article"] == "31", references[0]
    assert references[0]["paragraph"] is None, references[0]
    assert references[0]["state"] == "ok", references[0]


def test_heading_is_excluded_and_ranges_expand() -> None:
    result = run("--json", HERE / "heading-and-ranges.md")
    assert result.returncode == 0, result.stdout + result.stderr
    payload_ = payload(result)
    assert payload_["summary"] == {
        "files": 1,
        "references": 5,
        "ok": 5,
        "article_missing": 0,
        "paragraph_missing": 0,
        "excluded_headings": 1,
        "errors": 0,
        "warnings": 3,
        "warnings_certain": 2,
        "warnings_inferred": 2,
    }, payload_["summary"]
    assert [reference["article"] for reference in payload_["references"]] == [
        "41",
        "41",
        "5",
        "6",
        "7",
    ]
    assert payload_["excluded"] == [
        {
            "file": "tests/citations/heading-and-ranges.md",
            "line": 3,
            "column": 1,
            "article": "2",
            "text": "Article 2",
        }
    ]


def test_text_defect_warning_for_certain_article() -> None:
    result = run("--json", HERE / "text-defects.md")
    assert result.returncode == 0, result.stdout + result.stderr
    payload_ = payload(result)
    warnings = payload_["warnings"]
    assert len(warnings) == 2, warnings
    by_article = {warning["article"]: warning for warning in warnings}
    certain = by_article.get("66")
    assert certain is not None, warnings
    assert certain["message"] == "text defect at this passage", certain
    assert certain["defect_type"] == "heading punctuation", certain
    assert certain["defect_status"] == "certain", certain
    assert certain["defects"][0]["status"] == "certain", certain
    inferred = by_article.get("7")
    assert inferred is not None and inferred["paragraph"] == 2, warnings
    assert inferred["defect_status"] == "inferred", inferred
    assert "6" not in by_article, warnings
    assert all(
        not (warning["article"] == "7" and warning["paragraph"] == 1)
        for warning in warnings
    ), warnings


def test_strict_defects_turns_warning_into_error() -> None:
    normal = run("--json", HERE / "text-defects.md")
    strict = run("--json", "--strict-defects", HERE / "text-defects.md")
    assert normal.returncode == 0, normal.stdout + normal.stderr
    assert strict.returncode == 1, strict.stdout + strict.stderr
    normal_summary = payload(normal)["summary"]
    strict_summary = payload(strict)["summary"]
    assert normal_summary["errors"] == 0, normal_summary
    assert strict_summary["errors"] == 0, strict_summary
    assert strict_summary["warnings"] == 2, strict_summary
    assert payload(strict)["strict_defects"] is True


def test_file_without_references_is_ok() -> None:
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as handle:
        handle.write("# No citations here\n\nNothing to check.\n")
        path = Path(handle.name)
    try:
        result = run("--json", path)
        assert result.returncode == 0, result.stdout + result.stderr
        summary = payload(result)["summary"]
        assert summary["references"] == 0 and summary["errors"] == 0, summary
    finally:
        path.unlink()


TESTS = [
    test_good_file_is_all_ok,
    test_article_missing_is_an_error,
    test_paragraph_missing_is_an_error,
    test_single_block_article_with_paragraph_is_an_error,
    test_mixed_file_fails_on_one_error,
    test_fix_hint_for_out_of_range_paragraph,
    test_footnote_number_after_a_full_stop_is_not_a_paragraph,
    test_heading_is_excluded_and_ranges_expand,
    test_human_output_reports_location_and_summary,
    test_text_defect_warning_for_certain_article,
    test_strict_defects_turns_warning_into_error,
    test_file_without_references_is_ok,
]


def main() -> int:
    failures = 0
    for test in TESTS:
        try:
            test()
        except AssertionError as exc:
            failures += 1
            print(f"FAIL {test.__name__}: {exc}")
        else:
            print(f"PASS {test.__name__}")
    print()
    print(f"{len(TESTS) - failures}/{len(TESTS)} tests passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
