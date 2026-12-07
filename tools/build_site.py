#!/usr/bin/env python3
"""
Build a static site from the corpus JSONL files and the manifest.

Usage:
    python tools/build_site.py                 build site/ from corpus + manifest
    python tools/build_site.py --check        report whether site/ matches the
                                                committed site (drift check)

The site is fully static: HTML only, no JavaScript, no external fonts, no CDN,
no trackers, no third-party services. Every page is derived from the JSONL and
the manifest; no text is hand-written and no unit is modified. When the JSONL
changes, regenerate the site. The --check flag reports whether the committed
site is aligned with the current corpus + manifest.

Output layout:
    site/
        index.html                  home: list of registered instruments
        method.html                 methodology page (from manifest)
        <instrument>/
            index.html              instrument page: list of articles
            article-<id>.html       article page: full text + citation + source URL
            ...

Article anchors are stable and readable: each article page is a separate file
site/<instrument>/article-<id>.html, and articles on an instrument page link to
each other by URL (not by in-page anchor), so they can be cited individually.
Within an article page, the citation string and source URL appear in the header.
"""

import hashlib
import json
import re
import sys
from html import escape as html_escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
SITE_DIR = REPO_ROOT / "site"
MANIFEST_PATH = REPO_ROOT / "corpus" / "manifest.json"


def _load_jsonl(path: Path) -> list[dict]:
    records = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            records.append(json.loads(line))
    return records


def _load_manifest() -> dict:
    with MANIFEST_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _slugify(s: str) -> str:
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"^-|-$", "", s)
    return s or "instrument"


def _article_id_anchor(article_id: str) -> str:
    slug = _slugify(article_id)
    return f"article-{slug}"


def _citation_text(source: dict) -> str:
    parts = []
    url = source.get("url", "")
    sha = source.get("sha256", "")
    citation = source.get("citation", "")
    depositary = source.get("depositary", "")
    authentic = source.get("authentic_texts", [])
    concluded = source.get("concluded", "")
    entry = source.get("entry_into_force", "")
    if url:
        parts.append(f'Source: <a href="{html_escape(url)}">{html_escape(url)}</a>')
    if sha:
        parts.append(f"Source SHA-256: {html_escape(sha)}")
    if citation:
        parts.append(f"Citation: {html_escape(citation)}")
    if depositary:
        parts.append(f"Depositary: {html_escape(depositary)}")
    if authentic:
        parts.append(f"Authentic texts: {html_escape(', '.join(authentic))}")
    if concluded:
        parts.append(f"Concluded: {html_escape(concluded)}")
    if entry:
        parts.append(f"Entry into force: {html_escape(entry)}")
    return "<br>".join(parts)


def _build_header(instrument: str, label: str, source: dict, article_id: str,
                  article_title: str) -> str:
    return f"""<header class="article-header">
  <h1>{html_escape(label)} &mdash; {html_escape(article_title)}</h1>
  <p class="instrument">Instrument: <a href="../index.html">{html_escape(instrument)}</a></p>
  <div class="citation">{_citation_text(source)}</div>
</header>"""


def _build_index(instruments: list[dict]) -> str:
    rows = []
    for inst in instruments:
        path = inst.get("path", "")
        label = inst.get("label", inst.get("instrument", ""))
        expected = inst.get("expected_units", "?")
        sha = inst.get("sha256", "")
        rows.append(
            f"""      <tr>
        <td><a href="{html_escape(_slugify(inst['instrument']) + '/index.html')}">
            {html_escape(label)}</a></td>
        <td>{html_escape(path)}</td>
        <td>{expected}</td>
        <td>{html_escape(sha)}</td>
      </tr>"""
        )
    body = "\n".join(rows)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>International Law Corpus — Index</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <h1>International Law Corpus</h1>
    <p>Static corpus of international agreements, derived from the JSONL units
    and the manifest. Each instrument has its own page listing every article,
    and each article has its own page with the full text and the full citation
    in the header.</p>
    <p>The corpus is regenerated from the source PDFs by the build script;
    this site is regenerated from the JSONL by <code>tools/build_site.py</code>.
    No text is hand-written and no unit is modified.</p>
    <table>
      <thead>
        <tr><th>Instrument</th><th>Path</th><th>Units</th><th>JSONL SHA-256</th></tr>
      </thead>
      <tbody>
{body}
      </tbody>
    </table>
  </main>
  <footer>
    <p>Generated by <code>tools/build_site.py</code> from
    <code>corpus/manifest.json</code> and the JSONL units.</p>
  </footer>
</body>
</html>"""


def _build_instrument_page(inst: dict, records: list[dict]) -> str:
    instrument = inst.get("instrument", "")
    label = inst.get("label", instrument)
    slug = _slugify(instrument)
    article_rows = []
    for rec in records:
        aid = rec.get("article", "")
        text = rec.get("text", "")
        anchor = _article_id_anchor(aid)
        article_rows.append(
            f'        <li><a href="article-{anchor}.html">{html_escape(aid)}</a></li>'
        )
    body = "\n".join(article_rows)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{html_escape(label)} — Articles</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="../style.css">
</head>
<body>
  <main>
    <h1>{html_escape(label)}</h1>
    <p class="instrument-path">Corpus file: {html_escape(inst.get('path', ''))}</p>
    <nav class="article-list">
      <ul>
{body}
      </ul>
    </nav>
  </main>
  <footer>
    <p><a href="../index.html">Corpus index</a> &middot;
       <a href="../method.html">Method</a></p>
  </footer>
</body>
</html>"""


def _build_article_page(inst: dict, rec: dict) -> str:
    instrument = inst.get("instrument", "")
    label = inst.get("label", instrument)
    aid = rec.get("article", "")
    text = rec.get("text", "")
    anchor = _article_id_anchor(aid)
    source = rec.get("source", {})
    # Derive a title from the article text's first heading line, if any.
    title = aid
    first_line = ""
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped and not stripped.startswith("Article") and not stripped.startswith("PART"):
            first_line = stripped
            break
    if first_line and first_line != aid:
        title = f"{aid} — {first_line[:120]}"
    header = _build_header(instrument, label, source, aid, title)
    escaped_text = html_escape(text)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{html_escape(title)} — {html_escape(label)}</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="../style.css">
  <link rel="canonical" href="{html_escape(instrument)}/{html_escape('article-' + anchor + '.html')}">
</head>
<body>
  {header}
  <main>
    <article class="full-text">
      <h2>Full text</h2>
      <pre>{escaped_text}</pre>
    </article>
  </main>
  <footer>
    <p><a href="index.html">All articles</a> &middot;
       <a href="../index.html">Corpus index</a> &middot;
       <a href="../method.html">Method</a></p>
  </footer>
</body>
</html>"""


def _build_method_page(manifest: dict) -> str:
    instruments = manifest.get("instruments", [])
    rows = []
    for inst in instruments:
        path = inst.get("path", "")
        label = inst.get("label", inst.get("instrument", ""))
        expected = inst.get("expected_units", "?")
        sha = inst.get("sha256", "")
        source = inst.get("source", {})
        url = source.get("url", "")
        source_sha = source.get("sha256", "")
        extraction_date = inst.get("extraction_date", "")
        extractor = inst.get("extractor", "")
        rows.append(
            f"""      <tr>
        <td colspan="2"><a href="{html_escape(_slugify(inst['instrument']) + '/index.html')}">
            {html_escape(label)}</a>
            ({html_escape(path)})</td>
      </tr>
      <tr>
        <td>Source URL</td>
        <td><a href="{html_escape(url)}">{html_escape(url)}</a></td>
      </tr>
      <tr>
        <td>Source SHA-256</td>
        <td>{html_escape(source_sha)}</td>
      </tr>
      <tr>
        <td>Citation</td>
        <td>{html_escape(source.get('citation', ''))}</td>
      </tr>
      <tr>
        <td>Depositary</td>
        <td>{html_escape(source.get('depositary', ''))}</td>
      </tr>
      <tr>
        <td>Authentic texts</td>
        <td>{html_escape(', '.join(source.get('authentic_texts', [])))}</td>
      </tr>
      <tr>
        <td>Concluded</td>
        <td>{html_escape(source.get('concluded', ''))}</td>
      </tr>
      <tr>
        <td>Entry into force</td>
        <td>{html_escape(source.get('entry_into_force', ''))}</td>
      </tr>
      <tr>
        <td>Extraction date</td>
        <td>{html_escape(extraction_date)}</td>
      </tr>
      <tr>
        <td>Extractor</td>
        <td>{html_escape(extractor)}</td>
      </tr>
      <tr>
        <td>Expected units</td>
        <td>{expected}</td>
      </tr>
      <tr>
        <td>JSONL SHA-256</td>
        <td>{html_escape(sha)}</td>
      </tr>"""
        )
    body = "\n".join(rows)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>International Law Corpus — Method</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <h1>Method</h1>
    <p>This page describes how each corpus instrument was produced, so that a
    colleague can decide whether to trust it. Every value on this page is drawn
    from <code>corpus/manifest.json</code>; nothing here is hand-written.</p>
    <h2>Instruments</h2>
    <table>
      <tbody>
{body}
      </tbody>
    </table>
    <h2>What is not in the corpus</h2>
    <ul>
      <li>Any text that is not in the committed JSONL units — the corpus contains
      exactly the units declared in the manifest, no more and no less.</li>
      <li>Reservations and declarations (where they exist as separate instruments)
      are not extracted here unless they are a separate registered instrument.</li>
      <li>Other authentic-language texts (for example the French, Chinese, Russian
      or Spanish versions of a treaty) are each a separate instrument; this corpus
      holds only the instruments registered in the manifest.</li>
      <li>The full build (which downloads the source PDF and extracts the text) is
      manual and documented in each instrument's README; the automated check only
      validates the existing JSONL against the schema and the manifest.</li>
    </ul>
    <h2>How to verify</h2>
    <ul>
      <li>The JSONL SHA-256 on this page must match the file served by the remote
      (<code>sha256sum</code> on the raw file from GitHub).</li>
      <li>Each unit's <code>source</code> field is identical across all rows of its
      JSONL file.</li>
      <li>The automated check (<code>.github/workflows/check.yml</code>) runs on
      every push and pull request to <code>main</code> and validates every
      JSONL against the schema and the manifest without re-downloading the PDF.</li>
      <li>The full build (<code>bash build.sh</code>) is manual and downloads the
      declared source PDF, verifies its SHA-256, extracts the text, and regenerates
      the JSONL; it fails if the result differs byte-for-byte from the committed
      file.</li>
    </ul>
  </main>
  <footer>
    <p>Generated by <code>tools/build_site.py</code> from
    <code>corpus/manifest.json</code>.</p>
  </footer>
</body>
</html>"""


def _build_style() -> str:
    return """/* Minimal, readable, no external fonts, no CDN, no tracker. */
:root {
  --bg: #faf9f6;
  --text: #1a1a1a;
  --muted: #555;
  --border: #c9c7c1;
  --link: #1a4b8c;
}
html { background: var(--bg); color: var(--text); }
body {
  font-family: Georgia, "Times New Roman", serif;
  line-height: 1.6;
  margin: 0;
  padding: 0;
}
main {
  max-width: 720px;
  margin: 0 auto;
  padding: 2rem 1rem;
}
h1 { font-size: 1.6rem; margin: 0 0 0.5rem; }
h2 { font-size: 1.2rem; margin: 1.5rem 0 0.5rem; border-bottom: 1px solid var(--border); padding-bottom: 0.25rem; }
p { margin: 0 0 1rem; }
a { color: var(--link); }
pre {
  background: #fff;
  border: 1px solid var(--border);
  padding: 0.75rem;
  overflow-x: auto;
  font-family: "Courier New", Courier, monospace;
  font-size: 0.85rem;
  line-height: 1.4;
  white-space: pre-wrap;
  word-wrap: break-word;
}
table {
  width: 100%;
  border-collapse: collapse;
  margin: 1rem 0;
  font-size: 0.9rem;
}
th, td {
  border: 1px solid var(--border);
  padding: 0.4rem 0.6rem;
  text-align: left;
  vertical-align: top;
}
th { background: #f0efec; }
code {
  font-family: "Courier New", Courier, monospace;
  background: #f0efec;
  padding: 0.1rem 0.2rem;
}
.article-header { margin-bottom: 1.5rem; border-bottom: 1px solid var(--border); padding-bottom: 1rem; }
.citation { font-size: 0.85rem; color: var(--muted); margin-top: 0.5rem; }
.citation br { margin-bottom: 0.2rem; }
.instrument-path { font-size: 0.85rem; color: var(--muted); }
footer { margin-top: 2rem; padding-top: 0.5rem; border-top: 1px solid var(--border); font-size: 0.85rem; color: var(--muted); }
footer a { color: var(--muted); }
ul { margin: 0 0 1rem; padding-left: 1.5rem; }
li { margin-bottom: 0.25rem; }
"""


def _write_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def build() -> dict:
    """Build the site. Returns a summary of what was written."""
    manifest = _load_manifest()
    instruments = manifest.get("instruments", [])
    summary = {"pages": [], "instruments": []}

    # Style
    style_path = SITE_DIR / "style.css"
    _write_file(style_path, _build_style())
    summary["pages"].append("style.css")

    # Index
    index_path = SITE_DIR / "index.html"
    _write_file(index_path, _build_index(instruments))
    summary["pages"].append("index.html")

    # Method
    method_path = SITE_DIR / "method.html"
    _write_file(method_path, _build_method_page(manifest))
    summary["pages"].append("method.html")

    # Per instrument
    for inst in instruments:
        instrument = inst.get("instrument", "")
        if not instrument:
            continue
        slug = _slugify(instrument)
        jsonl_path = REPO_ROOT / inst.get("path", "")
        if not jsonl_path.is_file():
            print(f"WARNING: JSONL not found for {instrument!r}: {jsonl_path}",
                  file=sys.stderr)
            continue
        records = _load_jsonl(jsonl_path)
        summary["instruments"].append({"instrument": instrument, "units": len(records)})

        # Instrument page
        inst_dir = SITE_DIR / slug
        inst_path = inst_dir / "index.html"
        _write_file(inst_path, _build_instrument_page(inst, records))
        summary["pages"].append(f"{slug}/index.html")

        # Article pages
        for rec in records:
            aid = rec.get("article", "")
            anchor = _article_id_anchor(aid)
            art_path = inst_dir / f"article-{anchor}.html"
            _write_file(art_path,
                        _build_article_page(inst, rec))
            summary["pages"].append(f"{slug}/article-{anchor}.html")

    return summary


def check() -> list[str]:
    """Check whether the committed site/ matches what the current corpus+manifest
    would produce. Returns a list of drift descriptions (empty = aligned)."""
    errors = []
    manifest = _load_manifest()
    instruments = manifest.get("instruments", [])

    # Build in memory and compare against committed files
    style_expected = _build_style()
    style_actual_path = SITE_DIR / "style.css"
    if not style_actual_path.is_file():
        errors.append("missing site/style.css")
    elif style_actual_path.read_text(encoding="utf-8") != style_expected:
        errors.append("site/style.css differs from current corpus+manifest")

    index_expected = _build_index(instruments)
    index_actual_path = SITE_DIR / "index.html"
    if not index_actual_path.is_file():
        errors.append("missing site/index.html")
    elif index_actual_path.read_text(encoding="utf-8") != index_expected:
        errors.append("site/index.html differs from current corpus+manifest")

    method_expected = _build_method_page(manifest)
    method_actual_path = SITE_DIR / "method.html"
    if not method_actual_path.is_file():
        errors.append("missing site/method.html")
    elif method_actual_path.read_text(encoding="utf-8") != method_expected:
        errors.append("site/method.html differs from current corpus+manifest")

    for inst in instruments:
        instrument = inst.get("instrument", "")
        if not instrument:
            continue
        slug = _slugify(instrument)
        jsonl_path = REPO_ROOT / inst.get("path", "")
        if not jsonl_path.is_file():
            errors.append(f"cannot check {instrument!r}: JSONL missing at {jsonl_path}")
            continue
        records = _load_jsonl(jsonl_path)

        inst_dir = SITE_DIR / slug
        inst_expected = _build_instrument_page(inst, records)
        inst_actual_path = inst_dir / "index.html"
        if not inst_actual_path.is_file():
            errors.append(f"missing site/{slug}/index.html")
        elif inst_actual_path.read_text(encoding="utf-8") != inst_expected:
            errors.append(f"site/{slug}/index.html differs from current corpus+manifest")

        for rec in records:
            aid = rec.get("article", "")
            anchor = _article_id_anchor(aid)
            art_expected = _build_article_page(inst, rec)
            art_actual_path = inst_dir / f"article-{anchor}.html"
            if not art_actual_path.is_file():
                errors.append(f"missing site/{slug}/article-{anchor}.html")
            elif art_actual_path.read_text(encoding="utf-8") != art_expected:
                errors.append(
                    f"site/{slug}/article-{anchor}.html differs "
                    f"(article {aid!r} of {instrument!r})"
                )

    return errors


def main() -> None:
    args = sys.argv[1:]
    check_mode = "--check" in args

    if check_mode:
        if not SITE_DIR.is_dir():
            print("site/ does not exist; run build_site.py first to create it.",
                  file=sys.stderr)
            sys.exit(2)
        errors = check()
        if errors:
            print("SITE DRIFT DETECTED:")
            for e in errors:
                print(f"  - {e}")
            print()
            print("The committed site/ does not match what the current corpus +")
            print("manifest would produce. Regenerate with: python tools/build_site.py")
            sys.exit(1)
        else:
            print("site/ is aligned with the current corpus + manifest.")
            sys.exit(0)

    summary = build()
    print("Site built:")
    print(f"  {len(summary['pages'])} pages")
    for p in summary["pages"]:
        print(f"    site/{p}")
    print(f"  {len(summary['instruments'])} instruments")
    for inst in summary["instruments"]:
        print(f"    {inst['instrument']}: {inst['units']} units")


if __name__ == "__main__":
    main()
