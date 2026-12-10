#!/usr/bin/env python3
import json, re, sys, fitz, argparse

KNOWN = {
    ("vienna", 8): ("authorized", "authorised"),
    ("vienna", 19): ("failing", "falling"),
    ("vienna", 67): ("act of declaring invalid", "act declaring invalid"),
}

# Page header/footer line removal applies to the Vienna (1969) and State Responsibility (2001) witness PDFs.
PAGE_LINE = re.compile(r"^(?:\d{1,3}|a/res/56/83|23 may 1969|[.\u2026]{3,})$", re.I)
# Page header/footer lines such as "8 article 2", "9 12387 b article 4",
# "10 b heads of diplomatic".
PAGE_HEADER_FOOTER = re.compile(
    r"^(?:\d+\s+)+(?:article\s+\d+|b\s+(?:heads|article)\b)"
)


def clean_text(text):
    s = re.sub(r"ARTICLE\s*\n\s*(\d+)", r"ARTICLE \1", text)
    out = []
    for ln in s.split("\n"):
        t = ln.strip()
        if t and (PAGE_LINE.match(t) or PAGE_HEADER_FOOTER.match(t)):
            continue
        out.append(ln)
    s = "\n".join(out)
    s = re.sub(r"-\s*\n\s*", "", s)
    return s

def segment_by_title(text, pat):
    lines = text.split("\n")
    starts = []
    for i, ln in enumerate(lines):
        m = re.match(pat, ln.strip(), re.I)
        if m:
            if m.group(1) is not None:
                starts.append((str(int(m.group(1))), i))
            else:
                starts.append((m.group(0).strip(), i))
    segs = {}
    for i, (n, s) in enumerate(starts):
        e = starts[i+1][1] if i+1 < len(starts) else len(lines)
        segs[n] = "\n".join(lines[s:e])
    return segs

def pdf_text(p, start=0):
    d = fitz.open(p)
    return "\n".join(d[i].get_text() for i in range(start, d.page_count))

def load_units(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]

def as_article(s):
    return int(s) if str(s).isdigit() else s

def norm(s):
    s = s.lower().replace("\u2019", "'")
    return re.sub(r"[^a-z0-9]+", " ", s).split()

def classify(instrument, unit, wsegs):
    art = unit["article"]
    wseg = wsegs.get(art)
    if wseg is None:
        return "diversa", "unit not found"
    a = norm(unit["text"])
    b = norm(wseg)
    if a == b:
        return "identica", ""
    key = (instrument, as_article(art))
    if key in KNOWN:
        c, w = KNOWN[key]
        ca = c.split()
        wa = w.split()
        for i in range(len(a) - len(ca) + 1):
            if a[i:i + len(ca)] == ca:
                trial = a[:i] + wa + a[i + len(ca):]
                if trial == b:
                    return "nota", "%s / %s" % (c, w)
                break
    return "diversa", "differs"

def build_units():
    vu = load_units("vienna-1969/units.jsonl")
    vt_text = clean_text(pdf_text(".tmp-source-pdfs/vienna-1969-ukts.pdf", 0))
    vt = segment_by_title(vt_text, r"^\s*(?:ARTICLE|Article)\s+(\d+)\s*:?\s*$|^\s*PREAMBLE\s*$")
    su = load_units("state-responsibility-2001/units.jsonl")
    st = segment_by_title(clean_text(pdf_text(".tmp-source-pdfs/resolution-56-83.pdf")),
                          r"^\s*Article\s+(\d+)\s*:?\s*$")

    units = []
    for u in vu:
        kind, word = classify("vienna", u, vt)
        wseg = vt.get(str(u["article"]), "")
        units.append({
            "article": as_article(u["article"]),
            "edition": "1969",
            "outcome": kind,
            "word": word,
            "text_a": u["text"],
            "text_b": wseg,
        })
    for u in su:
        kind, word = classify("sr", u, st)
        wseg = st.get(str(u["article"]), "")
        units.append({
            "article": as_article(u["article"]),
            "edition": "2001",
            "outcome": kind,
            "word": word,
            "text_a": u["text"],
            "text_b": wseg,
        })
    return units

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--unit")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    units = build_units()
    if args.unit:
        for u in units:
            if str(u["article"]) == args.unit:
                print("=== unit %s ===" % u["article"])
                print("--- nostra unita ---")
                for i, ln in enumerate(u["text_a"].split("\n")[:3]):
                    print("L%d: %s" % (i+1, ln[:120]))
                print("--- blocco documento ---")
                for i, ln in enumerate(u["text_b"].split("\n")[:3]):
                    print("L%d: %s" % (i+1, ln[:120]))
                return
        print("unit not found")
        return
    if args.json:
        payload = {
            "total": len(units),
            "identical": sum(1 for u in units if u["outcome"] == "identica"),
            "noted": sum(1 for u in units if u["outcome"] == "nota"),
            "noted_units": [
                {
                    "article": as_article(u["article"]),
                    "edition": u["edition"],
                    "witness_a": u["text_a"],
                    "witness_b": u["text_b"],
                }
                for u in units
                if u["outcome"] == "nota"
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return
    counts = {"identica": 0, "nota": 0, "diversa": 0}
    for u in units:
        counts[u["outcome"]] += 1
        print("%-10s %-10s %s" % (u["article"], u["outcome"], u["word"]))
    print()
    print("identiche: %d" % counts["identica"])
    print("note: %d" % counts["nota"])
    print("diverse: %d" % counts["diversa"])

if __name__ == "__main__":
    main()
