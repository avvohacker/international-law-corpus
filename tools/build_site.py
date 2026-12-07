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
CROSSREFS_PATH = REPO_ROOT / "corpus" / "crossrefs.json"

# Base URL for article pages. When GitHub Pages is enabled and the site is
# published, change this to the published origin (for example
# "https://avvohacker.github.io/international-law-corpus/"). Until then the
# canonical address is the file on GitHub (raw or blob).
CANONICAL_BASE_URL = "https://github.com/avvohacker/international-law-corpus/blob/main/site/"


# Paragraph segmentation.
#
# A top-level paragraph begins on a line that starts with a number and a
# period: either the marker alone ("1.", "2. ") or the marker followed by the
# paragraph text on the same line ("1. A State may not ..."). Sub-paragraph
# markers such as "(a)" or "(i)" stay inside their paragraph and never start a
# new one. The marker belongs to the paragraph it opens, so joining the
# paragraph texts in order reproduces the unit text byte for byte.
PARA_MARKER_RE = re.compile(r"^[0-9]+\.(\s|$)")
STANDALONE_MARKER_RE = re.compile(r"^[0-9]+\.\s*$")


def split_paragraphs(text: str) -> list[str]:
    """Split an article's text into its top-level numbered paragraphs.

    A paragraph starts at a line matching PARA_MARKER_RE and runs until the
    line before the next such marker. The marker may share its line with the
    paragraph text. Anchors are numbered by order of appearance (para-1,
    para-2, ...), not by the number printed in the text.
    A unit with no marker is returned as one paragraph.

    The concatenation of the returned paragraphs must equal the input text
    exactly; the build fails otherwise.
    """
    paragraphs: list[str] = []
    current: list[str] = []
    for line in text.split("\n"):
        if PARA_MARKER_RE.match(line) and current:
            paragraphs.append("\n".join(current))
            current = [line]
        else:
            current.append(line)
    if current:
        paragraphs.append("\n".join(current))

    # Text before the first marker (for example the article heading) is not a
    # paragraph of its own: it belongs to the first paragraph, so that anchors
    # line up with the numbering printed in the text (para-1 is paragraph "1.").
    if len(paragraphs) > 1 and not any(
        PARA_MARKER_RE.match(line) for line in paragraphs[0].split("\n")
    ):
        paragraphs[1] = paragraphs[0] + "\n" + paragraphs[1]
        del paragraphs[0]

    rebuilt = "\n".join(paragraphs)
    if rebuilt != text:
        raise SystemExit(
            "BUILD FAILED: paragraph segmentation does not reproduce the unit "
            "text byte for byte"
        )
    return paragraphs


def _segmentation_doubts(manifest: dict) -> list[dict]:
    """Units with no top-level paragraph marker.

    Such a unit cannot be segmented by the corpus rule, so it is kept as one
    anchored block and listed on the method page for review instead of being
    split on a guess.
    """
    doubts = []
    for inst in manifest.get("instruments", []):
        instrument = inst.get("instrument", "")
        jsonl_path = REPO_ROOT / inst.get("path", "")
        if not instrument or not jsonl_path.is_file():
            continue
        for rec in _load_jsonl(jsonl_path):
            text = rec.get("text", "")
            if not any(PARA_MARKER_RE.match(line) for line in text.split("\n")):
                doubts.append(
                    {
                        "instrument": instrument,
                        "article": rec.get("article", ""),
                        "reason": (
                            "no top-level paragraph marker (a line beginning "
                            "with a number and a period, alone or followed by "
                            "the paragraph text); kept as a single block with "
                            "anchor para-1"
                        ),
                    }
                )
    return doubts


def _inline_marker_units(manifest: dict) -> list[dict]:
    """Units whose paragraph numbers all share the line with the text.

    Such a unit has numbered paragraphs but no marker on a line of its own, so
    it is not a segmentation doubt. It is reported separately on the method
    page so that the register of unnumbered articles stays unambiguous.
    """
    out = []
    for inst in manifest.get("instruments", []):
        instrument = inst.get("instrument", "")
        jsonl_path = REPO_ROOT / inst.get("path", "")
        if not instrument or not jsonl_path.is_file():
            continue
        for rec in _load_jsonl(jsonl_path):
            text = rec.get("text", "")
            lines = text.split("\n")
            markers = [line for line in lines if PARA_MARKER_RE.match(line)]
            standalone = [line for line in lines if STANDALONE_MARKER_RE.match(line)]
            if markers and not standalone:
                out.append(
                    {
                        "instrument": instrument,
                        "article": rec.get("article", ""),
                        "paragraphs": len(split_paragraphs(text)),
                    }
                )
    return out


def _inline_marker_note(units: list[dict]) -> str:
    """One separate line per unit whose paragraph numbers sit on the text line."""
    if not units:
        return ""
    parts = []
    for unit in units:
        article = html_escape(unit["article"])
        count = unit["paragraphs"]
        anchors = ", ".join(
            f"<code>art-{article}-para-{i}</code>" for i in range(1, count + 1)
        )
        parts.append(
            f"<strong>article {article}</strong> &mdash; none of its paragraph "
            f"numbers stands alone on a line; each is printed at the start of "
            f"the paragraph text (for example <code>1. ...</code>). The rule "
            f"recognises that form, so the unit is segmented into {count} "
            f"paragraphs ({anchors}) and is not part of the register above"
        )
    return "    <p>Not in this register: " + "; ".join(parts) + ".</p>"


# End of paragraph segmentation.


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


def _load_crossrefs() -> dict:
    if not CROSSREFS_PATH.is_file():
        sys.exit(
            "BUILD FAILED: corpus/crossrefs.json not found; "
            "run python tools/build_crossrefs.py"
        )
    with CROSSREFS_PATH.open("r", encoding="utf-8") as f:
        return json.load(f)


def _crossrefs_mismatch(crossrefs: dict, instruments: list[dict]) -> str | None:
    known = {inst.get("instrument") for inst in instruments}
    if crossrefs.get("instrument") not in known:
        return (
            f"corpus/crossrefs.json describes {crossrefs.get('instrument')!r}, "
            f"which is not in corpus/manifest.json"
        )
    return None


def _slugify(s: str) -> str:
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"^-|-$", "", s)
    return s or "instrument"


def _article_filename(article_id: str) -> str:
    """Return the article page filename for a given article id.

    The filename is article-<id>.html where <id> is the article id exactly as
    it appears in the JSONL (for example article-41.html, article-preamble.html,
    article-annex.html). The word "article" is not added when the id already
    contains it.
    """
    return f"article-{article_id}.html"


def _article_anchor_id(article_id: str) -> str:
    """Return the in-page anchor id for an article, consistent with the
    filename: #article-41, #article-preamble, #article-annex."""
    return f"article-{article_id}"


def _article_display(article_id: str) -> str:
    """Readable label for a unit id: Article 41, Preamble, Annex."""
    if article_id in ("preamble", "annex"):
        return article_id.capitalize()
    return f"Article {article_id}"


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
    <p><a href="method.html">Method</a> &middot;
       <a href="crossrefs.html">Cross-references</a></p>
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
        article_rows.append(
            f'        <li><a href="{_article_filename(aid)}">{html_escape(aid)}</a></li>'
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
       <a href="../method.html">Method</a> &middot;
       <a href="../crossrefs.html">Cross-references</a></p>
  </footer>
</body>
</html>"""


def _build_article_page(inst: dict, rec: dict) -> str:
    instrument = inst.get("instrument", "")
    label = inst.get("label", instrument)
    citation_title = inst.get("citation_title", label)
    aid = rec.get("article", "")
    text = rec.get("text", "")
    filename = _article_filename(aid)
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

    # Paragraph segmentation: stable in-page anchors for each top-level
    # paragraph, numbered by order of appearance.
    paragraphs = split_paragraphs(text)
    if len(paragraphs) > 1:
        nav_items = "\n".join(
            f'          <li><a href="#art-{html_escape(aid)}-para-{i}">{i}</a></li>'
            for i in range(1, len(paragraphs) + 1)
        )
        paragraph_nav = f"""    <nav class="paragraph-nav" aria-label="Paragraphs">
      <p>Paragraphs on this page:</p>
      <ul>
{nav_items}
      </ul>
    </nav>"""
    else:
        paragraph_nav = ""
    paragraph_blocks = "\n".join(
        f'      <p class="treaty-paragraph" id="art-{html_escape(aid)}-para-{i}">'
        f"{html_escape(para)}</p>"
        for i, para in enumerate(paragraphs, start=1)
    )

    # Citation line ready to copy:
    #   Vienna Convention on the Law of Treaties (1969), art. 41 — text and source: <URL>
    # For preamble: Vienna Convention on the Law of Treaties (1969), preamble — text and source: <URL>
    # For annex: Vienna Convention on the Law of Treaties (1969), annex — text and source: <URL>
    # The URL is absolute; until GitHub Pages is published the canonical address
    # is the file on GitHub.
    article_label = aid if aid == "preamble" or aid == "annex" else f"art. {aid}"
    page_url = CANONICAL_BASE_URL + instrument + "/" + filename
    citation_line = (
        f"{html_escape(citation_title)}, {html_escape(article_label)} — "
        f"text and source: "
        f"<a href=\"{html_escape(page_url)}\">{html_escape(page_url)}</a>"
    )
    canonical_note = (
        f"Canonical page once the site is published: "
        f"<a href=\"{html_escape(page_url)}\">{html_escape(page_url)}</a>."
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{html_escape(title)} — {html_escape(label)}</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="../style.css">
  <link rel="canonical" href="{html_escape(page_url)}">
</head>
<body>
  {header}
  <main>
    <div class="copy-citation">
      <p><span class="copy-label">To cite this article, copy:</span>
      <span class="copy-line">{citation_line}</span></p>
      <p><span class="copy-label">Canonical page once the site is published:</span>
      <span class="copy-line">{canonical_note}</span></p>
    </div>
    <article class="full-text">
      <h2>Full text</h2>
{paragraph_nav}
{paragraph_blocks}
    </article>
  </main>
  <footer>
    <p><a href="index.html">All articles</a> &middot;
       <a href="../index.html">Corpus index</a> &middot;
       <a href="../method.html">Method</a> &middot;
       <a href="../crossrefs.html">Cross-references</a></p>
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
    doubts = _segmentation_doubts(manifest)
    if doubts:
        doubt_rows = "\n".join(
            f"""      <tr>
        <td>{html_escape(d['instrument'])}</td>
        <td><a href="{html_escape(_slugify(d['instrument']) + '/' + _article_filename(d['article']))}">{html_escape(d['article'])}</a></td>
        <td>{html_escape(d['reason'])}</td>
      </tr>"""
            for d in doubts
        )
        doubts_body = f"""    <table>
      <thead>
        <tr><th>Instrument</th><th>Unit</th><th>Reason</th></tr>
      </thead>
      <tbody>
{doubt_rows}
      </tbody>
    </table>"""
    else:
        doubts_body = "    <p>No unit currently lacks a paragraph marker.</p>"
    inline_note = _inline_marker_note(_inline_marker_units(manifest))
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
    <h2>Articles without numbered paragraphs</h2>
    <p>This is a compliance register, not a list of problems. Each unit below
    has no numbered paragraphs, because no line begins with a number and a
    period, so the whole unit is one block with anchor <code>para-1</code>.
    That is the correct result of the rule, not a defect.</p>
    <p>Article pages split a unit into paragraphs where a line begins with a
    number and a period: the marker may stand alone (for example
    <code>1.</code>) or be followed by the paragraph text on the same line
    (for example <code>1. A State may not...</code>). Letters such as
    <code>(a)</code> and roman numerals such as <code>(i)</code> stay inside the
    paragraph and do not start a new one. Anchors follow the order of
    appearance (<code>art-41-para-1</code>, <code>art-41-para-2</code>), not the
    number printed in the text, and the paragraph texts joined in order are
    checked at build time to reproduce the unit text exactly.</p>
{doubts_body}
{inline_note}
  </main>
  <footer>
    <p><a href="index.html">Corpus index</a> &middot;
       <a href="crossrefs.html">Cross-references</a></p>
    <p>Generated by <code>tools/build_site.py</code> from
    <code>corpus/manifest.json</code>.</p>
  </footer>
</body>
</html>"""


def _build_crossrefs_page(crossrefs: dict) -> str:
    instrument = crossrefs.get("instrument", "")
    slug = _slugify(instrument)
    counts = crossrefs.get("counts", {})
    sections = []
    for source, references in crossrefs.get("articles", {}).items():
        row_block = "\n".join(
            _crossref_row(slug, reference) for reference in references
        )
        source_url = slug + "/" + _article_filename(source)
        sections.append(
            f"""    <section class="crossrefs-article">
      <h2><a href="{html_escape(source_url)}">{html_escape(_article_display(source))}</a></h2>
      <table>
        <thead>
          <tr><th>Target</th><th>Paragraph</th><th>As cited</th><th>Sentence</th></tr>
        </thead>
        <tbody>
{row_block}
        </tbody>
      </table>
    </section>"""
        )
    sections_body = "\n".join(sections)

    invalid = crossrefs.get("invalid", [])
    if invalid:
        invalid_rows = "\n".join(
            f"""        <tr>
          <td>{html_escape(_article_display(item['from']))}</td>
          <td>{html_escape(item['to'])}</td>
          <td>{html_escape(item['sentence'])}</td>
        </tr>"""
            for item in invalid
        )
        invalid_block = f"""    <h2>References to articles that do not exist</h2>
    <p>These citations could not be resolved; the tool reports them as errors.</p>
    <table>
      <thead>
        <tr><th>Citing article</th><th>Cited article</th><th>Sentence</th></tr>
      </thead>
      <tbody>
{invalid_rows}
      </tbody>
    </table>"""
    else:
        invalid_block = ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Cross-references — International Law Corpus</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <h1>Cross-references</h1>
    <p>Every internal reference from one article to another, as printed in the
    text: the target article, the paragraph when the citation names one, the
    citation as printed, and the sentence that contains it.
    {counts.get('references', 0)} references from
    {counts.get('articles_with_references', 0)} articles.</p>
    <p>The graph is derived from the corpus text, not curated by hand, and it
    does not replace reading the text: it tells you where an article is cited,
    not whether the citation is apposite.</p>
{invalid_block}
{sections_body}
  </main>
  <footer>
    <p><a href="index.html">Corpus index</a> &middot;
       <a href="{html_escape(slug)}/index.html">Articles</a> &middot;
       <a href="method.html">Method</a></p>
  </footer>
</body>
</html>"""


def _crossref_row(slug: str, reference: dict) -> str:
    target = reference["to"]
    paragraph = reference.get("paragraph")
    page = slug + "/" + _article_filename(target)
    target_cell = (
        f'<a href="{html_escape(page)}">{html_escape(_article_display(target))}</a>'
    )
    if paragraph is None:
        paragraph_cell = "&mdash;"
    else:
        anchor = f"{page}#art-{target}-para-{paragraph}"
        paragraph_cell = (
            f'<a href="{html_escape(anchor)}">paragraph {paragraph}</a>'
        )
    return f"""        <tr>
          <td>{target_cell}</td>
          <td>{paragraph_cell}</td>
          <td>{html_escape(reference['text'])}</td>
          <td>{html_escape(reference['sentence'])}</td>
        </tr>"""


def _build_llms_txt(manifest: dict) -> str:
    """Short machine-readable index of the site for language-model readers."""
    lines = [
        "# International Law Corpus",
        "",
        "> Static corpus of general public international law with stable article",
        "> and paragraph anchors for citation, generated from the source texts.",
        "",
        "## Pages",
        "",
        "- [Corpus index](index.html)",
        "- [Method](method.html)",
        "- [Cross-references](crossrefs.html)",
    ]
    for inst in manifest.get("instruments", []):
        slug = _slugify(inst.get("instrument", ""))
        label = inst.get("label", inst.get("instrument", ""))
        lines.extend(["", f"## {label}", "", f"- [All articles]({slug}/index.html)"])
        jsonl_path = REPO_ROOT / inst.get("path", "")
        if jsonl_path.is_file():
            for record in _load_jsonl(jsonl_path):
                article_id = record.get("article", "")
                lines.append(
                    f"- [{_article_display(article_id)}]"
                    f"({slug}/{_article_filename(article_id)})"
                )
    return "\n".join(lines) + "\n"


def _build_sitemap(instruments: list[dict]) -> str:
    urls = ["index.html", "method.html", "crossrefs.html"]
    for inst in instruments:
        slug = _slugify(inst.get("instrument", ""))
        urls.append(slug + "/index.html")
        jsonl_path = REPO_ROOT / inst.get("path", "")
        if jsonl_path.is_file():
            for record in _load_jsonl(jsonl_path):
                urls.append(slug + "/" + _article_filename(record.get("article", "")))
    entries = "\n".join(
        f"  <url><loc>{html_escape(CANONICAL_BASE_URL + url)}</loc></url>"
        for url in urls
    )
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{entries}
</urlset>
"""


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
.treaty-paragraph { white-space: pre-wrap; }
.paragraph-nav { font-size: 0.85rem; margin: 0 0 1rem; }
.paragraph-nav p { margin: 0 0 0.25rem; color: var(--muted); }
.paragraph-nav ul { display: flex; flex-wrap: wrap; gap: 0.5rem; list-style: none; padding-left: 0; margin: 0; }
.paragraph-nav li { margin: 0; }
.article-header { margin-bottom: 1.5rem; border-bottom: 1px solid var(--border); padding-bottom: 1rem; }
.citation { font-size: 0.85rem; color: var(--muted); margin-top: 0.5rem; }
.citation br { margin-bottom: 0.2rem; }
.copy-citation {
  background: #eef3f8;
  border: 1px dashed var(--border);
  padding: 0.6rem 0.75rem;
  margin: 0 0 1.5rem;
  font-size: 0.85rem;
}
.copy-label { color: var(--muted); font-style: italic; margin-right: 0.4rem; }
.copy-line { color: var(--text); }
.copy-line a { color: var(--link); word-break: break-all; }
.instrument-path { font-size: 0.85rem; color: var(--muted); }
footer { margin-top: 2rem; padding-top: 0.5rem; border-top: 1px solid var(--border); font-size: 0.85rem; color: var(--muted); }
footer a { color: var(--muted); }
ul { margin: 0 0 1rem; padding-left: 1.5rem; }
li { margin-bottom: 0.25rem; }
"""


def _write_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _check_filename_collisions(instruments: list[dict]) -> list[str]:
    """Check whether two units across all instruments would produce the same
    article filename. Returns a list of collision descriptions (empty = none)."""
    seen: dict[str, list[tuple[str, str]]] = {}  # filename -> [(instrument, article_id)]
    collisions: list[str] = []
    for inst in instruments:
        instrument = inst.get("instrument", "")
        if not instrument:
            continue
        jsonl_path = REPO_ROOT / inst.get("path", "")
        if not jsonl_path.is_file():
            continue
        records = _load_jsonl(jsonl_path)
        for rec in records:
            aid = rec.get("article", "")
            fname = _article_filename(aid)
            key = (instrument, aid)
            if fname in seen:
                for other in seen[fname]:
                    collisions.append(
                        f"collision: {fname!r} produced by both "
                        f"({other[0]}, {other[1]!r}) and ({instrument}, {aid!r})"
                    )
            seen.setdefault(fname, []).append(key)
    return collisions


def build() -> dict:
    """Build the site. Returns a summary of what was written."""
    manifest = _load_manifest()
    instruments = manifest.get("instruments", [])
    crossrefs = _load_crossrefs()
    mismatch = _crossrefs_mismatch(crossrefs, instruments)
    if mismatch:
        print(f"BUILD FAILED: {mismatch}", file=sys.stderr)
        sys.exit(1)
    summary = {"pages": [], "instruments": []}

    # Check for filename collisions before writing anything.
    collisions = _check_filename_collisions(instruments)
    if collisions:
        print("BUILD FAILED: filename collisions detected:", file=sys.stderr)
        for c in collisions:
            print(f"  - {c}", file=sys.stderr)
        sys.exit(1)

    # Remove old site so stale files (e.g. article-article-1.html) are not
    # left behind when the naming scheme changes.
    if SITE_DIR.is_dir():
        import shutil
        shutil.rmtree(SITE_DIR)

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

    # Cross-references
    _write_file(SITE_DIR / "crossrefs.html", _build_crossrefs_page(crossrefs))
    summary["pages"].append("crossrefs.html")

    # llms.txt and sitemap.xml
    _write_file(SITE_DIR / "llms.txt", _build_llms_txt(manifest))
    summary["pages"].append("llms.txt")
    _write_file(SITE_DIR / "sitemap.xml", _build_sitemap(instruments))
    summary["pages"].append("sitemap.xml")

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
            filename = _article_filename(aid)
            art_path = inst_dir / filename
            _write_file(art_path, _build_article_page(inst, rec))
            summary["pages"].append(f"{slug}/{filename}")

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

    if not CROSSREFS_PATH.is_file():
        errors.append("missing corpus/crossrefs.json (run tools/build_crossrefs.py)")
    else:
        crossrefs = _load_crossrefs()
        mismatch = _crossrefs_mismatch(crossrefs, instruments)
        if mismatch:
            errors.append(mismatch)
        else:
            expected_files = {
                "crossrefs.html": _build_crossrefs_page(crossrefs),
                "llms.txt": _build_llms_txt(manifest),
                "sitemap.xml": _build_sitemap(instruments),
            }
            for name, expected in expected_files.items():
                path = SITE_DIR / name
                if not path.is_file():
                    errors.append(f"missing site/{name}")
                elif path.read_text(encoding="utf-8") != expected:
                    errors.append(
                        f"site/{name} differs from current corpus+manifest"
                    )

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
            art_expected = _build_article_page(inst, rec)
            art_actual_path = inst_dir / _article_filename(aid)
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
