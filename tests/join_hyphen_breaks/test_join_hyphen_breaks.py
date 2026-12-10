#!/usr/bin/env python3
"""Three real cases of the hyphen-break repair:

1. one repaired (rela / tions -> relations),
2. one not repairable (or / (b)),
3. one that stays "da vedere a mano" (de / nounce -> denounce).
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import join_hyphen_breaks as j


def real_wordlists():
    units = j.load_units()
    wordlist = set()
    for u in units:
        wordlist |= j.unit_wordset(u["text"])
    pdf_words, pages = j.pdf_wordset()
    wordlist |= pdf_words
    return wordlist, pdf_words


def synthetic_units():
    return [
        {"article": "t1", "text": "A text with a break rela \ntions, here."},
        {"article": "t2", "text": "A text with a marker or \n(b) here."},
        {"article": "t3", "text": "A text with a pending break to de \nnounce, here."},
    ]


def test_repaired_case() -> None:
    wordlist, pdf_words = real_wordlists()
    units = synthetic_units()
    cases = j.find_candidates(units, wordlist)
    hits = [c for c in cases if c["a_raw"] == "rela" and c["b_raw"] == "tions,"]
    assert len(hits) == 1, hits
    assert hits[0]["cat"] in pdf_words, "rela/tions should be confirmed in the PDF"
    new_units, repairs = j.apply_repairs(units, cases, {c["cat"]: c["cat"] in pdf_words for c in cases})
    assert any(r["united"] == "relations" for r in repairs), repairs
    t1 = next(u for u in new_units if u["article"] == "t1")
    assert "relations" in t1["text"], t1["text"]
    assert "relations," not in t1["text"], t1["text"]


def test_not_repairable_case() -> None:
    wordlist, pdf_words = real_wordlists()
    units = synthetic_units()
    cases = j.find_candidates(units, wordlist)
    assert not any(c["cat"] == "orb" for c in cases), cases


def test_da_vedere_case() -> None:
    wordlist, pdf_words = real_wordlists()
    units = synthetic_units()
    cases = j.find_candidates(units, wordlist)
    pending = [c for c in cases if c["cat"] not in pdf_words]
    den = [c for c in pending if c["cat"] == "denounce"]
    assert den, pending
    new_units, repairs = j.apply_repairs(units, cases, {c["cat"]: c["cat"] in pdf_words for c in cases})
    t3 = next(u for u in new_units if u["article"] == "t3")
    assert "denounce" not in t3["text"], t3["text"]
    assert "de \nnounce," in t3["text"], t3["text"]


def main() -> int:
    tests = [test_repaired_case, test_not_repairable_case, test_da_vedere_case]
    failures = 0
    for test in tests:
        try:
            test()
        except AssertionError as exc:
            failures += 1
            print("FAIL %s: %s" % (test.__name__, exc))
        else:
            print("PASS %s" % test.__name__)
    print()
    print("%d/%d tests passed" % (len(tests) - failures, len(tests)))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
