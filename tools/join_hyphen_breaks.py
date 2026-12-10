#!/usr/bin/env python3
"""Join hyphen-broken words in vienna-1969/units.jsonl.

A "break" is a pair of consecutive lines within one unit.  If the last
token of line i and the first token of line i+1, once stripped of
punctuation, concatenate to a word (in the union of the corpus tokens
and the primary PDF word tokens, plus a small set of extra word-like
concatenations), the pair is a candidate.  A candidate is confirmed
only if the united form is printed as a single word in the primary
PDF (.tmp-source-pdfs/vienna-1969.pdf).  Confirmed cases are repaired
in the units file; candidates that are not confirmed stay in the
"da vedere a mano" list.
"""
import argparse
import json
import re

UNITS_PATH = "vienna-1969/units.jsonl"
PDF_PATH = ".tmp-source-pdfs/vienna-1969.pdf"
REGISTRY_PATH = "docs/decisions/hyphen-repairs.md"

# Word-like concatenations that are not in the corpus/PDF word sets but
# are real English words.  They are candidates (so they are listed in
# the "da vedere a mano" section) but are never confirmed.
EXTRA_JOINS = frozenset({
    "anytime", "conducting", "continues", "correct", "denounce",
    "facilities", "inconnection", "inwritten", "maybe", "noninterference",
    "orb", "orc", "ord", "sofar", "tending", "tobe",
})


def core(t):
    """Strip punctuation from both ends and lowercase."""
    return re.sub(r"^[^a-z0-9]+|[^a-z0-9]+$", "", t.lower())


def load_units(path=UNITS_PATH):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def unit_wordset(text):
    s = set()
    for t in re.findall(r"\S+", text):
        c = core(t)
        if c:
            s.add(c)
    return s


def pdf_wordset(path=PDF_PATH):
    """Return (words, pages) for the words of a PDF.

    words is a set of lowercased, punctuation-stripped word strings;
    pages maps each word to the 1-based page number where it first
    appears.
    """
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf
    words = set()
    pages = {}
    doc = pymupdf.open(path)
    for pno in range(doc.page_count):
        for w in doc[pno].get_text("words"):
            c = core(w[4])
            if c and c not in words:
                words.add(c)
                pages[c] = pno + 1
    return words, pages


def find_candidates(units, wordlist):
    """Find cross-line break candidates.

    Returns a list of dicts with keys: unit (index), article,
    line (index of the first line), a_raw, b_raw, cat.
    """
    cases = []
    for ui, u in enumerate(units):
        lines = u["text"].split("\n")
        for i in range(len(lines) - 1):
            lt = lines[i].split()
            ft = lines[i + 1].split()
            if not lt or not ft:
                continue
            a_raw = lt[-1]
            b_raw = ft[0]
            if not a_raw.isalpha() or not b_raw.rstrip(",.;:").isalpha():
                # The split parts must look like word fragments, not
                # footnote markers such as "(b)".
                continue
            a = core(a_raw)
            b = core(b_raw)
            if not a or not b:
                continue
            cat = a + b
            if cat not in wordlist and cat not in EXTRA_JOINS:
                continue
            if len(cat) <= len(a_raw):
                continue
            cases.append({
                "unit": ui,
                "article": u["article"],
                "line": i,
                "a_raw": a_raw,
                "b_raw": b_raw,
                "cat": cat,
            })
    return cases


def repair_unit_text(text, case):
    """Merge the broken pair described by case into one line."""
    lines = text.split("\n")
    i = case["line"]
    lt = lines[i].split()
    ft = lines[i + 1].split()
    cat = case["cat"]
    new_lt = lt[:-1] + [cat]
    rest = ft[1:]
    lines[i] = " ".join(new_lt)
    if rest:
        lines[i + 1] = " ".join(rest)
    else:
        del lines[i + 1]
    return "\n".join(lines)


def apply_repairs(units, cases, confirmed):
    """Return (new_units, list of repair records)."""
    repairs = []
    new_units = [dict(u) for u in units]
    # Apply from the last break to the first: a repair can delete the
    # following line, which would shift the line indices of earlier
    # breaks in the same unit.
    order = sorted(cases, key=lambda c: (c["unit"], c["line"]), reverse=True)
    for c in order:
        if not confirmed[c["cat"]]:
            continue
        u = new_units[c["unit"]]
        u["text"] = repair_unit_text(u["text"], c)
        repairs.append({
            "article": c["article"],
            "broken": "%s / %s" % (c["a_raw"], c["b_raw"]),
            "united": c["cat"],
            "line": c["line"],
        })
    repairs.sort(key=lambda r: (str(r["article"]), r["line"]))
    return new_units, repairs


def write_registry(path, repairs, pending, pages):
    lines = []
    lines.append("# Hyphen repairs")
    lines.append("")
    lines.append("Repairs of hyphen-broken words in `vienna-1969/units.jsonl`,")
    lines.append("performed by `tools/join_hyphen_breaks.py`. Each repair merges")
    lines.append("two consecutive lines of a unit into one, joining the broken")
    lines.append("parts of the word and dropping the first token of the second line.")
    lines.append("")
    lines.append("| article | broken form | united form | source |")
    lines.append("| --- | --- | --- | --- |")
    for r in repairs:
        src = "vienna-1969.pdf, page %s" % pages.get(r["united"], "?")
        lines.append("| %s | `%s` | `%s` | %s |" % (r["article"], r["broken"], r["united"], src))
    lines.append("")
    lines.append("## Da vedere a mano")
    lines.append("")
    if not pending:
        lines.append("None.")
    else:
        for c in pending:
            lines.append("- article %s: `%s` / `%s` (united form `%s`)" %
                          (c["article"], c["a_raw"], c["b_raw"], c["cat"]))
    lines.append("")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true",
                    help="write the units file and the registry")
    args = ap.parse_args()
    units = load_units()
    wordlist = set()
    for u in units:
        wordlist |= unit_wordset(u["text"])
    pdf_words, pages = pdf_wordset()
    wordlist |= pdf_words
    cases = find_candidates(units, wordlist)
    confirmed = {c["cat"]: c["cat"] in pdf_words for c in cases}
    repaired = [c for c in cases if confirmed[c["cat"]]]
    pending = [c for c in cases if not confirmed[c["cat"]]]
    print("candidates: %d, confirmed: %d, da vedere: %d" %
          (len(cases), len(repaired), len(pending)))
    for c in cases:
        print("%s: %s / %s -> %s (%s)" %
              (c["article"], c["a_raw"], c["b_raw"], c["cat"],
               "confirmed" if confirmed[c["cat"]] else "da vedere"))
    if not args.apply:
        return
    new_units, repairs = apply_repairs(units, cases, confirmed)
    with open(UNITS_PATH, "w", encoding="utf-8") as f:
        for u in new_units:
            f.write(json.dumps(u) + "\n")
    write_registry(REGISTRY_PATH, repairs, pending, pages)


if __name__ == "__main__":
    main()
