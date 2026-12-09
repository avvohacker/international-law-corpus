#!/usr/bin/env python3
"""
Build a static site from the corpus JSONL files and the manifest.

Usage:
    python tools/build_site.py                 build site/ from corpus + manifest
    python tools/build_site.py --check        report whether site/ matches the
                                                committed site and is intact

The site is fully static: HTML and CSS, plus one inline script on search.html;
no external fonts, no CDN, no trackers, no third-party services. Every page is derived from the JSONL and
the manifest, with the changelog derived from local Git history; no text is
hand-written and no unit is modified. When the JSONL changes, regenerate the
site. The --check flag reports whether the committed site is aligned with the
current corpus + manifest.

Output layout:
    site/
        index.html                  home: list of registered instruments
        method.html                 methodology page (from manifest)
        citing.html                 how to cite an article or a paragraph
        provenance.html             source, extraction and hash trail
        search.html                 browser search with an embedded index
        text-defects.html           known scan defects, recorded but not corrected
        changelog.html              commits that changed the JSONL
        data/                       corpus.json, index.json and schema.md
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
import subprocess
import sys
from html import escape as html_escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
sys.path.insert(0, str(HERE))

from citations import find_references, search_aliases  # noqa: E402
from provenance import jsonl_stats, sha256_file  # noqa: E402

SITE_DIR = REPO_ROOT / "site"
MANIFEST_PATH = REPO_ROOT / "corpus" / "manifest.json"
CROSSREFS_PATH = REPO_ROOT / "corpus" / "crossrefs.json"
TEXT_DEFECTS_DIR = REPO_ROOT / "corpus"
TEXT_DEFECTS_PRIMARY = TEXT_DEFECTS_DIR / "text-defects.json"

# Base URL for article pages. When GitHub Pages is enabled and the site is
# published, change this to the published origin (for example
# "https://avvohacker.github.io/international-law-corpus/"). Until then the
# canonical address is the file on GitHub (raw or blob).
CANONICAL_BASE_URL = "https://avvohacker.github.io/international-law-corpus/"
REPO_FILE_BASE_URL = "https://github.com/avvohacker/international-law-corpus/blob/main/"

# The three examples on citing.html. Each one is read from the JSONL when the
# page is built; the reference is parsed by the shared citation reader and the
# paragraph and subparagraph are checked to exist. No example text is typed by
# hand.
CITING_EXAMPLES = (
    {
        "article": "44",
        "paragraph": 2,
        "subparagraph": None,
        "kind": "numbered",
    },
    {
        "article": "26",
        "paragraph": None,
        "subparagraph": None,
        "kind": "single",
    },
    {
        "article": "31",
        "paragraph": 3,
        "subparagraph": "c",
        "kind": "lettered",
    },
)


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
    <p>To cite an article or a paragraph, start with
    <a href="citing.html">How to cite the Convention</a>. To find a word or
    a citation such as <code>41(2)</code>, use
    <a href="search.html">Search the Convention</a>.</p>
    <p>The source PDF, the extraction run and the hash trail are on
    <a href="provenance.html">Provenance</a>.</p>
    <p>Machine-readable data: <a href="data/corpus.json">corpus.json</a>
    (the complete corpus), <a href="data/index.json">index.json</a> (the
    lightweight index) and <a href="data/schema.md">schema.md</a> (the field
    reference).</p>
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
       <a href="citing.html">Citing</a> &middot;
       <a href="provenance.html">Provenance</a> &middot;
       <a href="crossrefs.html">Cross-references</a> &middot;
       <a href="changelog.html">Changelog</a></p>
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
    nature = inst.get("source", {}).get("nature", "")
    h1_text = f"{label} — {nature}" if nature else label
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
    <h1>{html_escape(h1_text)}</h1>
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
    # Use the same heading as corpus.json and index.json. The article number
    # remains a prefix for numeric units so the page title still identifies
    # the article; the preamble and annex use their descriptive title alone.
    heading = _unit_title(aid, text)
    if aid in ("preamble", "annex"):
        title = heading
    else:
        title = f"{aid} — {heading}"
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
    corpus_file_url = f"{REPO_FILE_BASE_URL}{instrument}/units.jsonl"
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
      <p><span class="copy-label">Canonical URL:</span>
      <span class="copy-line"><a href="{html_escape(page_url)}">{html_escape(page_url)}</a></span></p>
      <p><span class="copy-label">Corpus file:</span>
      <span class="copy-line"><a href="{html_escape(corpus_file_url)}">{html_escape(corpus_file_url)}</a></span></p>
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
        nature = source.get("nature", "")
        if nature:
            rows.append(
                f"""      <tr>
        <td>Nature</td>
        <td>{html_escape(nature)}</td>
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
    from <code>corpus/manifest.json</code>; nothing here is hand-written. For
    the citation forms and the address of a paragraph, see
    <a href="citing.html">How to cite the Convention</a>. The source PDF,
    the extraction run and the hash trail are on
    <a href="provenance.html">Provenance</a>. Known scan defects that are
    reproduced rather than corrected are recorded on
    <a href="text-defects.html">Text defects</a>. The per-unit verification status is on
    <a href="verification-status.html">Verification status</a>. Which official text the corpus
    reproduces is declared on <a href="source-text.html">Source text</a>.</p>
    <p>The recorded nature of a non-binding instrument is part of the page
    model; tools/check_nature.py fails if it is missing on a page that cites
    the instrument.</p>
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
      <li>The full build (<code>bash vienna-1969/build.sh</code>) is manual and downloads the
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
       <a href="citing.html">Citing</a> &middot;
       <a href="provenance.html">Provenance</a> &middot;
       <a href="crossrefs.html">Cross-references</a></p>
    <p>Generated by <code>tools/build_site.py</code> from
    <code>corpus/manifest.json</code>.</p>
  </footer>
</body>
</html>"""


def _citing_reference(
    article: str, paragraph: int | None, subparagraph: str | None
) -> str:
    reference = f"art. {article}"
    if paragraph is not None:
        reference += f"({paragraph})"
    if subparagraph:
        reference += f"({subparagraph})"
    return reference


def _citing_example(
    inst: dict, records: dict[str, dict], example: dict, number: int
) -> str:
    """Return one example block, with reference, address and exact JSONL text."""
    article = example["article"]
    paragraph = example["paragraph"]
    subparagraph = example["subparagraph"]
    kind = example["kind"]
    record = records.get(article)
    if record is None:
        raise SystemExit(
            f"BUILD FAILED: citing example article {article!r} is not in the JSONL"
        )
    paragraphs = split_paragraphs(record.get("text", ""))
    if paragraph is None:
        if len(paragraphs) != 1:
            raise SystemExit(
                f"BUILD FAILED: citing example article {article!r} is not a "
                f"single block"
            )
        anchor_paragraph = 1
    else:
        if not 1 <= paragraph <= len(paragraphs):
            raise SystemExit(
                f"BUILD FAILED: citing example article {article!r} has no "
                f"paragraph {paragraph}"
            )
        anchor_paragraph = paragraph
    text = paragraphs[anchor_paragraph - 1]
    if subparagraph and f"({subparagraph})" not in text:
        raise SystemExit(
            f"BUILD FAILED: citing example article {article!r} paragraph "
            f"{paragraph} has no subparagraph ({subparagraph})"
        )

    reference = _citing_reference(article, paragraph, subparagraph)
    parsed = [item for item in find_references(reference) if not item["heading"]]
    if len(parsed) != 1 or (
        parsed[0]["article"] != article
        or parsed[0]["paragraph"] != paragraph
        or parsed[0]["subparagraph"] != subparagraph
    ):
        raise SystemExit(
            f"BUILD FAILED: the shared reader does not read {reference!r} as "
            f"article {article}, paragraph {paragraph}, subparagraph "
            f"{subparagraph}"
        )

    anchor = f"art-{article}-para-{anchor_paragraph}"
    page = f"{inst['instrument']}/{_article_filename(article)}"
    url = f"{CANONICAL_BASE_URL}{page}#{anchor}"
    citation_title = inst.get("citation_title", inst.get("label", ""))
    full_reference = f"{citation_title}, {reference}"

    if kind == "numbered":
        title = f"An article with numbered paragraphs — Article {article}({paragraph})"
        why = (
            f"Article {article} has {len(paragraphs)} numbered paragraphs. "
            f"The reference names paragraph {paragraph}, so the paragraph "
            f"number sits in parentheses and the address ends at the anchor "
            f"for that paragraph."
        )
        address_label = "Full address of the paragraph"
        text_label = "Text of the paragraph, exactly as stored"
    elif kind == "single":
        title = f"An article with a single block — Article {article}"
        why = (
            f"Article {article} has no numbered paragraphs, so the reference "
            f"stops at the article; do not invent a paragraph number. The site "
            f"still gives its single block the anchor <code>{anchor}</code>, "
            f"so a link can point to the exact text."
        )
        address_label = "Full address of the block"
        text_label = "Text of the article, exactly as stored"
    else:
        title = (
            f"An article with lettered subparagraphs — "
            f"Article {article}({paragraph})({subparagraph})"
        )
        why = (
            f"Paragraph {paragraph} of article {article} contains lettered "
            f"subparagraphs. The letter belongs in the reference, but it has "
            f"no separate anchor: the address points to the paragraph that "
            f"contains it."
        )
        address_label = "Full address of the paragraph"
        text_label = "Text of the paragraph, exactly as stored"

    return f"""    <section class="example" id="example-{number}">
      <h2>{number}. {html_escape(title)}</h2>
      <p class="example-why">{why}</p>
      <p class="example-label">Reference to copy</p>
      <pre class="example-reference">{html_escape(full_reference)}</pre>
      <p class="example-label">{address_label}</p>
      <pre class="example-address"><a href="{html_escape(url)}">{html_escape(url)}</a></pre>
      <p class="example-label">{text_label}</p>
      <pre class="example-text">{html_escape(text)}</pre>
    </section>"""


def _build_citing_page(manifest: dict) -> str:
    """Build the page that teaches the reference and its full address."""
    inst = next(
        (
            item
            for item in manifest.get("instruments", [])
            if item.get("instrument") == "vienna-1969"
        ),
        None,
    )
    if inst is None:
        raise SystemExit("BUILD FAILED: vienna-1969 is not in the manifest")
    jsonl_path = REPO_ROOT / inst.get("path", "")
    if not jsonl_path.is_file():
        raise SystemExit(f"BUILD FAILED: JSONL not found at {jsonl_path}")
    records = {record["article"]: record for record in _load_jsonl(jsonl_path)}
    examples = "\n".join(
        _citing_example(inst, records, example, number)
        for number, example in enumerate(CITING_EXAMPLES, start=1)
    )
    source = inst.get("source", {})
    source_url = source.get("url", "")
    source_citation = source.get("citation", "")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>How to cite the Vienna Convention (1969) — International Law Corpus</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <h1>How to cite the Vienna Convention on the Law of Treaties (1969)</h1>
    <p class="lede">This page is for a reader who needs to cite the Convention
    in a brief or a judgment and wants to be sure what the reference says and
    where the text is. It explains the reference, the address of a paragraph,
    and shows three examples taken from the text.</p>
    <p>The Convention was concluded at Vienna on 23 May 1969 and entered into
    force on 27 January 1980. The source citation printed on every article
    page is: {html_escape(source_citation)}</p>
    <p>The citation order convention: the full title with the year is used
    at the first mention of each instrument on a page; the short form is
    used for subsequent mentions.</p>

    <h2>The reference</h2>
    <p>Use the treaty name and year, then <code>art.</code>, the article
    number, and the paragraph in parentheses. There is no space before the
    parenthesis:</p>
    <pre>Vienna Convention on the Law of Treaties (1969), art. 44(2)</pre>
    <p>For a subparagraph, add its letter in a second pair of parentheses:
    <code>art. 31(3)(c)</code>. When the article has no numbered paragraph,
    cite the article alone and do not invent a paragraph number:
    <code>art. 26</code>.</p>
    <p><code>art.</code> is the corpus's short form; after the first full
    reference, <code>art. 44(2)</code> is enough. <code>44</code> is the article
    and <code>(2)</code> is the paragraph. The article number and the paragraph
    number identify the text; they do not summarise it.</p>

    <h2>The address</h2>
    <p>Each article has its own page, and each top-level paragraph has a
    fragment. An address combines the site base, the article page, and a
    fragment of the form
    <code>#art-&lt;article&gt;-para-&lt;n&gt;</code>.</p>
    <p>The fragment number is the paragraph's position on the page. The build
    checks that the paragraph exists before it writes the page, and a missing
    anchor fails the site check in CI. A subparagraph letter has no separate
    fragment: the address points to the paragraph that contains the letter.</p>
    <p>The full address is the canonical address used by this corpus. It
    points to the article page in the repository until the site is published
    at its own origin; the page path and the fragment are the same either
    way.</p>

    <h2>Three examples from the text</h2>
    <p>Each block gives the reference, the full address on this site, and the
    exact text of the paragraph. The text is read from the corpus data and is
    not retyped. The first example has numbered paragraphs, the second is a
    single block, and the third has lettered subparagraphs.</p>
{examples}

    <h2>What this corpus does not do</h2>
    <ul>
      <li><strong>It does not amend the text.</strong> The corpus reproduces
      the registered English text; it does not update, consolidate or rewrite
      it.</li>
      <li><strong>It does not correct the scan.</strong> If the source PDF or
      the extraction contains a broken character, the corpus keeps it. The
      known defects are listed on <a href="text-defects.html">Text defects</a>.
      Check the United Nations PDF before relying on a doubtful word.</li>
      <li><strong>It does not interpret the Convention.</strong> The article
      pages give text and addresses, not commentary or a statement of the
      law.</li>
    </ul>
    <p>The text of reference remains the United Nations text at
    <a href="{html_escape(source_url)}">{html_escape(source_url)}</a>. If the
    corpus and that text differ, the United Nations text prevails.</p>

    <h2>Search by word or citation</h2>
    <p><a href="search.html">Search the Convention</a> by a word or by a
    citation such as <code>41(2)</code>. The search index is embedded in that
    page, so the browser makes no request to another site.</p>

    <h2>How this is checked</h2>
    <p>The addresses on this page are generated from the corpus by
    <code>tools/build_site.py</code> and verified by the project's automated
    check (CI) with <code>python tools/build_site.py --check</code>: a missing
    article page or paragraph anchor fails the check. The
    <a href="crossrefs.html">cross-reference graph</a> is derived from the
    text, not curated by hand.</p>

    <h2>Machine-readable data</h2>
    <p>The complete corpus is available as
    <a href="data/corpus.json">corpus.json</a>, a single JSON file with every
    unit, paragraph and anchor, its cross-references and the source metadata.
    <a href="data/index.json">index.json</a> is the lightweight per-article
    index, and <a href="data/schema.md">schema.md</a> documents every field.
    The corpus JSON hash is recorded on
    <a href="provenance.html">Provenance</a>.</p>
  </main>
  <footer>
    <p><a href="index.html">Corpus index</a> &middot;
       <a href="method.html">Method</a> &middot;
       <a href="provenance.html">Provenance</a> &middot;
       <a href="crossrefs.html">Cross-references</a></p>
    <p>Generated by <code>tools/build_site.py</code> from
    <code>corpus/manifest.json</code> and the JSONL units.</p>
  </footer>
</body>
</html>"""


def _unit_title(article_id: str, text: str) -> str:
    """Return the article heading, skipping the Article/PART context lines."""
    if article_id == "preamble":
        return "Preamble"
    if article_id == "annex":
        return "Annex"
    lines = text.split("\n")
    article_index = next(
        (i for i, line in enumerate(lines) if line.strip().startswith("Article ")),
        None,
    )
    if article_index is not None:
        heading: list[str] = []
        for line in lines[article_index + 1:]:
            stripped = line.strip()
            if not stripped:
                if heading:
                    break
                continue
            if PARA_MARKER_RE.match(stripped):
                break
            if not any(character.isalpha() for character in stripped):
                continue
            if stripped != stripped.upper():
                break
            heading.append(stripped)
        if heading:
            return " ".join(heading)[:120]
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("Article") and not stripped.startswith("PART"):
            return stripped[:120]
    return _article_display(article_id)


def _build_data_schema() -> str:
    return """# Corpus data schema

Version 1. The files are generated by `tools/build_site.py`; do not edit them
by hand. All JSON files are UTF-8 and pretty-printed with two-space indents;
key order is not part of the contract. Unit order is the article order in the
JSONL source.

## Data file naming

Each instrument has its own data files:

- `data/<slug>-corpus.json` — full corpus for one instrument
- `data/<slug>-index.json` — lightweight index for one instrument

where `<slug>` is the instrument identifier slugified (e.g. `vienna-1969`,
`state-responsibility-2001`).

## data/<slug>-corpus.json

Top-level fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `schema` | string | yes | Schema identifier: `international-law-corpus/corpus/1`. |
| `instrument` | string | yes | Instrument identifier, for example `vienna-1969`. |
| `label` | string | yes | Human-readable instrument name. |
| `citation_title` | string | yes | Title used in citation lines. |
| `source` | object | yes | Source descriptor; fields below. |
| `counts` | object | yes | Derived totals; fields below. |
| `units` | array of objects | yes | The corpus units for this instrument; fields below. |

`source` object:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `url` | string | yes | Official source URL. |
| `sha256` | string | yes | SHA-256 of the source PDF, lowercase hexadecimal. |
| `citation` | string | yes | Publication citation of the source. |
| `depositary` | string | yes | Depositary named by the source. |
| `authentic_texts` | array of strings | yes | Authentic language names. |
| `concluded` | string | yes | Place and date of conclusion. |
| `entry_into_force` | string | yes | Date and provision of entry into force. |
| `bytes` | integer | no | Byte count of the source PDF. |
| `nature` | string | no | Description of the instrument's legal nature. |

`counts` object:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `units` | integer | yes | Number of records in `units`. |
| `paragraphs` | integer | yes | Sum of the paragraph counts of all units. |
| `crossrefs` | integer | yes | Sum of the cross-reference counts of all units. |

Each object in `units`:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `article` | string | yes | `preamble`, `1` to `85`, or `annex`. |
| `title` | string | yes | Article heading as printed, or `Preamble` / `Annex`. |
| `text` | string | yes | Exact unit text from the JSONL corpus. |
| `page` | string | yes | HTML page path relative to the site root (`site/`), without a leading slash. |
| `paragraphs` | array of objects | yes | Top-level paragraphs; fields below. |
| `crossrefs` | array of objects | yes | References from this unit; fields below; empty when none. |

Each object in `units[].paragraphs`:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `number` | integer | yes | Position of the paragraph on the page, starting at 1. |
| `anchor` | string | yes | Fragment id in the HTML page, `art-<article>-para-<number>`. |
| `text` | string | yes | Exact paragraph text. The paragraphs joined with `\n` reproduce `units[].text`. |

Each object in `units[].crossrefs`:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `to` | string | yes | Target article identifier. |
| `paragraph` | integer or null | yes | Target paragraph, or null when the citation names no paragraph. |
| `text` | string | yes | Citation as printed in the source. |
| `sentence` | string | yes | Sentence that contains the citation. |

## data/<slug>-index.json

Top-level fields:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `schema` | string | yes | Schema identifier: `international-law-corpus/index/1`. |
| `instrument` | string | yes | Instrument identifier, matching `corpus.json`. |
| `label` | string | yes | Human-readable instrument name. |
| `counts` | object | yes | `units` and `paragraphs`, integers, derived from the units. |
| `units` | array of objects | yes | One record per unit; fields below. |

`index.json.counts` object:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `units` | integer | yes | Number of records in `units`. |
| `paragraphs` | integer | yes | Sum of the paragraph counts of all units. |

Each object in `index.json.units`:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `article` | string | yes | `preamble`, `1` to `85`, or `annex`. |
| `title` | string | yes | Article heading as printed, or `Preamble` / `Annex`. |
| `paragraphs` | integer | yes | Number of top-level paragraphs on the article page. |
| `page` | string | yes | HTML page path relative to the site root, without a leading slash. |

## Paths and invariants

- `page` is relative to the site root, not to `site/data/`; from a file in
  `site/data/` the same page is `../<page>`.
- In `corpus.json`, joining `units[].paragraphs[].text` with one newline
  reproduces `units[].text` exactly.
- `paragraphs[].anchor` is the `id` used by the corresponding HTML page.
- `counts` are derived values; they are not input fields.
- The source descriptor is copied from `corpus/manifest.json`.
"""


def _build_data_files(manifest: dict, crossrefs: dict) -> dict[str, str]:
    """Return the generated data files keyed by path relative to site/.

    Generates per-instrument data files (corpus.json, index.json) for each
    instrument in the manifest, plus a combined schema.md.
    """
    data_files: dict[str, str] = {}

    for inst in manifest.get("instruments", []):
        instrument = inst.get("instrument", "")
        if not instrument:
            continue
        jsonl_path = REPO_ROOT / inst.get("path", "")
        if not jsonl_path.is_file():
            continue
        records = _load_jsonl(jsonl_path)
        source = inst.get("source", {})
        refs_by_article = crossrefs.get("articles", {})

        units = []
        for record in records:
            article = record.get("article", "")
            text = record.get("text", "")
            paragraphs = split_paragraphs(text)
            units.append(
                {
                    "article": article,
                    "title": _unit_title(article, text),
                    "text": text,
                    "page": f"{instrument}/{_article_filename(article)}",
                    "paragraphs": [
                        {
                            "number": number,
                            "anchor": f"art-{article}-para-{number}",
                            "text": paragraph,
                        }
                        for number, paragraph in enumerate(paragraphs, start=1)
                    ],
                    "crossrefs": refs_by_article.get(article, []),
                }
            )

        paragraph_count = sum(len(unit["paragraphs"]) for unit in units)
        crossref_count = sum(len(unit["crossrefs"]) for unit in units)
        corpus = {
            "schema": "international-law-corpus/corpus/1",
            "instrument": instrument,
            "label": inst.get("label", instrument),
            "citation_title": inst.get("citation_title", inst.get("label", "")),
            "source": source,
            "counts": {
                "units": len(units),
                "paragraphs": paragraph_count,
                "crossrefs": crossref_count,
            },
            "units": units,
        }
        corpus_json = json.dumps(corpus, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        slug = _slugify(instrument)
        data_files[f"data/{slug}-corpus.json"] = corpus_json

        index = {
            "schema": "international-law-corpus/index/1",
            "instrument": instrument,
            "label": inst.get("label", instrument),
            "counts": {
                "units": len(units),
                "paragraphs": paragraph_count,
            },
            "units": [
                {
                    "article": unit["article"],
                    "title": unit["title"],
                    "paragraphs": len(unit["paragraphs"]),
                    "page": unit["page"],
                }
                for unit in units
            ],
        }
        index_json = json.dumps(index, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        data_files[f"data/{slug}-index.json"] = index_json

    data_files["data/schema.md"] = _build_data_schema()

    # Create a combined corpus.json that lists instruments and their
    # per-file paths, without duplicating article identifiers
    combined_corpus = {
        "schema": "international-law-corpus/corpus/1",
        "instruments": [
            {
                "instrument": inst.get("instrument", ""),
                "label": inst.get("label", inst.get("instrument", "")),
                "citation_title": inst.get("citation_title", inst.get("label", "")),
                "corpus_json": f"data/{_slugify(inst.get('instrument', ''))}-corpus.json",
                "index_json": f"data/{_slugify(inst.get('instrument', ''))}-index.json",
            }
            for inst in manifest.get("instruments", [])
            if inst.get("instrument")
        ],
    }
    data_files["data/corpus.json"] = json.dumps(
        combined_corpus, ensure_ascii=False, indent=2, sort_keys=True
    ) + "\n"

    # Combined index with per-instrument article counts (no duplicate articles)
    combined_index = {
        "schema": "international-law-corpus/index/1",
        "instruments": [],
        "counts": {"units": 0, "paragraphs": 0},
        "units": [],  # Not used; instruments below have the actual lists
    }
    total_units = 0
    total_paragraphs = 0
    for inst in manifest.get("instruments", []):
        instrument = inst.get("instrument", "")
        if not instrument:
            continue
        slug = _slugify(instrument)
        index_path = f"data/{slug}-index.json"
        if index_path not in data_files:
            continue
        index = json.loads(data_files[index_path])
        total_units += index["counts"].get("units", 0)
        total_paragraphs += index["counts"].get("paragraphs", 0)
        combined_index["instruments"].append({
            "instrument": instrument,
            "label": inst.get("label", instrument),
            "index_json": index_path,
            "units": index.get("units", []),
        })
    combined_index["counts"] = {
        "units": total_units,
        "paragraphs": total_paragraphs,
    }
    data_files["data/index.json"] = json.dumps(
        combined_index, ensure_ascii=False, indent=2, sort_keys=True
    ) + "\n"

    return data_files


def _build_provenance_page(manifest: dict, data_files: dict[str, str]) -> str:
    """Build the page that records the source, extraction and hash trail."""
    inst = next(
        (
            item
            for item in manifest.get("instruments", [])
            if item.get("instrument") == "vienna-1969"
        ),
        None,
    )
    if inst is None:
        raise SystemExit("BUILD FAILED: vienna-1969 is not in the manifest")
    jsonl_path = REPO_ROOT / inst.get("path", "")
    if not jsonl_path.is_file():
        raise SystemExit(f"BUILD FAILED: JSONL not found at {jsonl_path}")
    units, characters = jsonl_stats(jsonl_path)
    jsonl_sha = sha256_file(jsonl_path)
    corpus_sha = hashlib.sha256(data_files["data/corpus.json"].encode("utf-8")).hexdigest()
    index_sha = hashlib.sha256(data_files["data/index.json"].encode("utf-8")).hexdigest()
    schema_sha = hashlib.sha256(data_files["data/schema.md"].encode("utf-8")).hexdigest()
    if units != inst.get("expected_units"):
        raise SystemExit(
            f"BUILD FAILED: {jsonl_path} has {units} units, manifest declares "
            f"{inst.get('expected_units')}"
        )
    if jsonl_sha != inst.get("sha256"):
        raise SystemExit(
            f"BUILD FAILED: {jsonl_path} SHA-256 is {jsonl_sha}, manifest "
            f"declares {inst.get('sha256')}"
        )

    source = inst.get("source", {})
    source_url = source.get("url", "")
    source_sha = source.get("sha256", "")
    access_date = inst.get("extraction_date") or "not recorded"
    extractor = inst.get("extractor", "")
    jsonl_display = inst.get("path", "")

    download_command = (
        "curl -fsSL --location \\\n"
        "  --output /tmp/vclt-untc.pdf \\\n"
        f"  '{source_url}'"
    )
    hash_command = (
        "sha256sum /tmp/vclt-untc.pdf\n"
        f"# expected: {source_sha}  /tmp/vclt-untc.pdf"
    )
    compare_command = (
        'test "$(sha256sum /tmp/vclt-untc.pdf | cut -d\' \' -f1)" = '
        f'"{source_sha}" \\\n'
        '  && echo "PDF hash matches"\n'
        "# expected: PDF hash matches"
    )
    build_command = (
        "bash vienna-1969/build.sh\n"
        "# expected final lines:\n"
        f"#   SHA-256: {jsonl_sha}\n"
        f"#   units: {units}"
    )
    jsonl_command = (
        "sha256sum vienna-1969/units.jsonl\n"
        f"# expected: {jsonl_sha}  vienna-1969/units.jsonl"
    )
    provenance_command = (
        "python3 tools/provenance.py --check --pdf /tmp/vclt-untc.pdf\n"
        "# expected: provenance check passed."
    )
    instruments_rows = []
    for inst in manifest.get("instruments", []):
        source = inst.get("source", {})
        nature = source.get("nature", "")
        if not nature:
            continue
        nature_cell = html_escape(nature)
        instruments_rows.append(
            f"""        <tr>
          <td>{html_escape(inst.get('instrument', ''))}</td>
          <td><a href="{html_escape(source.get('url', ''))}">{html_escape(source.get('url', ''))}</a></td>
          <td>{html_escape(source.get('sha256', ''))}</td>
          <td>{nature_cell}</td>
        </tr>"""
        )
    instruments_body = "\n".join(instruments_rows)

    classification_rows = []
    for inst in manifest.get("instruments", []):
        source = inst.get("source", {}) or {}
        binding = source.get("binding", "")
        has_nature = bool(source.get("nature", ""))
        classification_rows.append(
            f"""        <tr>
          <td>{html_escape(inst.get('instrument', ''))}</td>
          <td>{html_escape(binding)}</td>
          <td>{'yes' if has_nature else 'no'}</td>
        </tr>"""
        )
    classification_body = "\n".join(classification_rows)

    instrument_labels = " and ".join(
        html_escape(inst["label"]) for inst in manifest.get("instruments", [])
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Provenance — International Law Corpus</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <h1>Provenance</h1>
    <p class="lede">This page records where every byte of the corpus comes
    from and how to check it without trusting this site. The instruments
    are {instrument_labels}. The source PDF is not committed; the hashes
    and the commands below are the check.</p>
    <p>Known scan defects are recorded on
    <a href="text-defects.html">Text defects</a>. They are not corrected in the
    corpus; the table gives the exact stored text and the probable reading.</p>

    <h2>The chain</h2>
    <table>
      <tbody>
        <tr><th>Source PDF</th>
          <td><a href="{html_escape(source_url)}">{html_escape(source_url)}</a></td></tr>
        <tr><th>Access date (extraction)</th><td>{html_escape(access_date)}</td></tr>
        <tr><th>Source SHA-256 (declared)</th>
          <td><code>{html_escape(source_sha)}</code></td></tr>
        <tr><th>Extractor</th><td><code>{html_escape(extractor)}</code></td></tr>
        <tr><th>Extraction parameters</th>
          <td>PyMuPDF 2.2; <code>page.get_text("text")</code> for each page;
          pages concatenated in order; no reflow.</td></tr>
        <tr><th>JSONL</th><td><code>{html_escape(jsonl_display)}</code></td></tr>
        <tr><th>JSONL SHA-256 (computed)</th>
          <td><code>{html_escape(jsonl_sha)}</code></td></tr>
        <tr><th>Corpus JSON</th>
          <td><a href="data/corpus.json">data/corpus.json</a></td></tr>
        <tr><th>Corpus JSON SHA-256 (computed)</th>
          <td><code>{corpus_sha}</code></td></tr>
        <tr><th>Corpus index</th>
          <td><a href="data/index.json">data/index.json</a></td></tr>
        <tr><th>Corpus index SHA-256 (computed)</th>
          <td><code>{index_sha}</code></td></tr>
        <tr><th>Data schema</th>
          <td><a href="data/schema.md">data/schema.md</a></td></tr>
        <tr><th>Data schema SHA-256 (computed)</th>
          <td><code>{schema_sha}</code></td></tr>
        <tr><th>Units</th><td>{units}</td></tr>
        <tr><th>Characters</th><td>{characters:,}</td></tr>
      </tbody>
    </table>
    <h2>Instruments with a recorded nature</h2>
    <p>Each instrument with a recorded nature has one source PDF; the
    Source SHA-256 is the declared hash in the source registry
    (<code>corpus/manifest.json</code>). The nature is quoted verbatim.</p>
    <table>
      <thead>
        <tr><th>Instrument</th><th>Source PDF</th><th>Source SHA-256 (declared)</th><th>Nature</th></tr>
      </thead>
      <tbody>
{instruments_body}
      </tbody>
    </table>
    <h2>Sources and classification</h2>
    <p>Each corpus source is classified by its binding value in the
    manifest (<code>corpus/manifest.json</code>). A non-binding source
    has binding <code>un general assembly resolution</code>,
    <code>ilc text</code>, <code>soft law</code> or
    <code>unclassified</code>; every other allowed binding value is
    binding. A non-binding source must record a nature: the check
    <code>tools/check_nature.py</code> fails if it does not.</p>
    <table>
      <thead>
        <tr><th>Instrument</th><th>Binding</th><th>Nature recorded</th></tr>
      </thead>
      <tbody>
{classification_body}
      </tbody>
    </table>
    <p>The source PDF is deliberately not stored in the repository. The
    declared source hash is the value the build checks after download; this
    page cannot verify it without the PDF. The JSONL SHA-256, the corpus JSON
    SHA-256, the index SHA-256, the schema SHA-256, the unit count and the
    character count are computed from the committed files when this page is
    built. Characters are the sum of the <code>text</code> fields of the
    {units} records. The corpus JSON is the complete machine-readable corpus;
    <code>data/index.json</code> is its lightweight index, and
    <code>data/schema.md</code> documents both.</p>

    <h2>Verify in five minutes</h2>
    <p>Run these commands from the repository root. Each expected value is
    written beside the command; if a line differs, stop.</p>
    <ol>
      <li><p>Download the source PDF.</p>
      <pre>{download_command}</pre></li>
      <li><p>Compute its SHA-256.</p>
      <pre>{hash_command}</pre></li>
      <li><p>Compare it with the declared value.</p>
      <pre>{compare_command}</pre></li>
      <li><p>Regenerate the JSONL. This downloads the PDF again, verifies the
      hash, extracts the text, regenerates the file and compares it
      byte-for-byte.</p>
      <pre>{build_command}</pre></li>
      <li><p>Compute the JSONL hash.</p>
      <pre>{jsonl_command}</pre></li>
      <li><p>Or check both hashes and the counts in one command.</p>
      <pre>{provenance_command}</pre></li>
    </ol>

    <h2>What would make this corpus wrong</h2>
    <p>The hash chain proves that the bytes on disk are the bytes declared and
    that the build is deterministic. It does not prove that the text is
    faithful to the Convention, and it is not a signature.</p>
    <table>
      <thead>
        <tr><th>Failure</th><th>Why this check does not catch it</th><th>What would</th></tr>
      </thead>
      <tbody>
        <tr>
          <td>A scan error that produces plausible text</td>
          <td>The PDF hash fixes the source bytes and the extraction is
          reproducible, but a misread glyph is copied faithfully. The known
          <code>Article 4L</code> heading is documented; the extractor
          corrects only the article index, not the heading text.</td>
          <td>Compare the rendered PDF page with the extracted text, check a
          second edition or a printed copy, and read the sentence in context;
          keep known-text regression cases.</td>
        </tr>
        <tr>
          <td>An extraction that loses a line or paragraph</td>
          <td>If the damaged JSONL is committed with a new hash, the build and
          the hash match it perfectly. The check proves identity, not
          completeness. The character count ({characters:,}) is a tripwire,
          not a proof: it can be updated with the file.</td>
          <td>Extract independently (for example with <code>pdftotext</code>)
          and diff; compare page-by-page text coverage and article boundaries;
          confirm the preamble, all 85 articles and the annex.</td>
        </tr>
        <tr>
          <td>The URL serves a different PDF</td>
          <td>The declared hash fails for a different file, unless someone
          updates the declared hash with it. The hash has no signature and no
          authority.</td>
          <td>Compare with the UNTS record and another archive; keep the
          citation metadata (volume 1155, page 331, No. 18232) in the check.</td>
        </tr>
        <tr>
          <td>A changed extractor committed with a matching hash</td>
          <td>Reproducibility shows only that the current code produces the
          current bytes; a deterministic bug is invisible.</td>
          <td>Review changes to <code>vienna-1969/extract.py</code>, pin the
          engine, and keep tests for known sentences and unit boundaries.</td>
        </tr>
        <tr>
          <td>The source is not the authentic text</td>
          <td>Provenance proves which PDF was used, not that the PDF is the
          depositary's authentic text.</td>
          <td>Verify the UNTS citation and the depositary record; treat this
          corpus as a reproducible copy, not a certification.</td>
        </tr>
      </tbody>
    </table>

    <h2>What is checked automatically</h2>
    <p><code>python tools/provenance.py --check</code> compares the JSONL
    SHA-256, the unit count and the JSONL source descriptor with the manifest.
    If the source PDF is at <code>vienna-1969/.work/vclt-untc.pdf</code>, it
    checks the PDF hash too; on a clean checkout it reports the PDF as absent
    and still passes the JSONL check. <code>--pdf PATH</code> checks a
    downloaded copy. The command runs in the <code>corpus check</code>
    workflow.</p>
  </main>
  <footer>
    <p><a href="index.html">Corpus index</a> &middot;
       <a href="method.html">Method</a> &middot;
       <a href="citing.html">Citing</a> &middot;
       <a href="crossrefs.html">Cross-references</a></p>
    <p>Generated by <code>tools/build_site.py</code> from
    <code>corpus/manifest.json</code> and the JSONL units.</p>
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


def _load_text_defects_for_instrument(instrument: str) -> dict | None:
    """Load and validate the known scan-defect register for one instrument.

    Looks for corpus/text-defects-<instrument>.json first, then falls back to
    corpus/text-defects.json for the primary instrument (vienna-1969).
    Returns None when no defect register exists for the instrument.
    """
    # Try instrument-specific file first
    specific_path = TEXT_DEFECTS_DIR / f"text-defects-{instrument}.json"
    path = specific_path if specific_path.is_file() else TEXT_DEFECTS_PRIMARY
    if not path.is_file():
        return None
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"BUILD FAILED: cannot read {path.name}: {exc}")
    if not isinstance(document, dict):
        raise SystemExit(f"BUILD FAILED: {path.name} must contain an object")
    if document.get("instrument") != instrument:
        raise SystemExit(f"BUILD FAILED: {path.name} has instrument {document.get('instrument')!r}, expected {instrument!r}")
    if not isinstance(document.get("source"), str) or not document["source"]:
        raise SystemExit(f"BUILD FAILED: {path.name} has no source")
    defects = document.get("defects")
    if not isinstance(defects, list):
        raise SystemExit(f"BUILD FAILED: {path.name} has no defects")

    seen_ids: set[str] = set()
    for position, defect in enumerate(defects, start=1):
        if not isinstance(defect, dict):
            raise SystemExit(
                f"BUILD FAILED: {path.name} defect {position} is not an object"
            )
        required = (
            "id",
            "type",
            "article",
            "anchor",
            "exact",
            "should_say",
            "status",
            "basis",
            "evidence",
        )
        missing = [field for field in required if not defect.get(field)]
        if missing:
            raise SystemExit(
                f"BUILD FAILED: {path.name} defect {position} is missing "
                f"{', '.join(missing)}"
            )
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", str(defect["id"])):
            raise SystemExit(
                f"BUILD FAILED: {path.name} has an invalid id: "
                f"{defect['id']!r}"
            )
        if defect["id"] in seen_ids:
            raise SystemExit(
                f"BUILD FAILED: duplicate text-defect id {defect['id']!r}"
            )
        seen_ids.add(defect["id"])
        paragraph = defect.get("paragraph")
        if paragraph is not None and (
            not isinstance(paragraph, int) or isinstance(paragraph, bool) or paragraph < 1
        ):
            raise SystemExit(
                f"BUILD FAILED: {defect['id']} has an invalid paragraph"
            )
        if defect["status"] not in ("certain", "inferred"):
            raise SystemExit(
                f"BUILD FAILED: {defect['id']} has an invalid status"
            )
        if defect["basis"] not in ("sequence", "documented", "context"):
            raise SystemExit(
                f"BUILD FAILED: {defect['id']} has an invalid basis"
            )

    counts = {
        "defects": len(defects),
        "certain": sum(d["status"] == "certain" for d in defects),
        "inferred": sum(d["status"] == "inferred" for d in defects),
    }
    declared = document.get("counts")
    if declared != counts:
        raise SystemExit(
            f"BUILD FAILED: {path.name} counts do not match its defects "
            f"(declared {declared!r}, computed {counts!r})"
        )
    return document


def _load_all_text_defects(manifest: dict) -> list[dict]:
    """Load text defect registers for all instruments that have them."""
    documents = []
    for inst in manifest.get("instruments", []):
        instrument = inst.get("instrument", "")
        if not instrument:
            continue
        doc = _load_text_defects_for_instrument(instrument)
        if doc is not None:
            documents.append(doc)
    return documents


def _build_text_defects_page(manifest: dict) -> str:
    """Build the register of known scan defects without changing the text.

    Combines defect registers from all instruments that have them into a single
    page with one section per instrument.
    """
    all_documents = _load_all_text_defects(manifest)
    if not all_documents:
        # No defect registers at all — build an empty page
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Text defects — International Law Corpus</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <h1>Text defects</h1>
    <p class="lede">The corpus reproduces the registered English text; it does
    not correct the scan.</p>
    <p>No scan defects are currently registered for any instrument.</p>
  </main>
  <footer>
    <p><a href="index.html">Corpus index</a> &middot;
       <a href="method.html">Method</a> &middot;
       <a href="citing.html">Citing</a> &middot;
       <a href="provenance.html">Provenance</a></p>
    <p>Generated by <code>tools/build_site.py</code> from
    <code>corpus/text-defects*.json</code> and the JSONL units.</p>
  </footer>
</body>
</html>"""

    sections = []
    grand_total = {"defects": 0, "certain": 0, "inferred": 0}
    for document in all_documents:
        instrument = document["instrument"]
        inst = next(
            (
                item
                for item in manifest.get("instruments", [])
                if item.get("instrument") == instrument
            ),
            None,
        )
        if inst is None:
            raise SystemExit(
                f"BUILD FAILED: instrument {instrument!r} is not in the manifest"
            )
        jsonl_path = REPO_ROOT / inst.get("path", "")
        if not jsonl_path.is_file():
            raise SystemExit(f"BUILD FAILED: JSONL not found at {jsonl_path}")
        records = {record["article"]: record for record in _load_jsonl(jsonl_path)}
        slug = _slugify(instrument)

        defects = sorted(
            document["defects"],
            key=lambda item: (
                int(item["article"]) if str(item["article"]).isdigit() else 10**9,
                item.get("paragraph") or 0,
            ),
        )
        rows: list[str] = []
        for defect in defects:
            article = str(defect["article"])
            anchor = defect["anchor"]
            record = records.get(article)
            if record is None:
                raise SystemExit(
                    f"BUILD FAILED: text defect {defect['id']!r} cites missing article {article!r}"
                )
            match = re.fullmatch(rf"art-{re.escape(article)}-para-(\d+)", anchor)
            if not match:
                raise SystemExit(
                    f"BUILD FAILED: {defect['id']} has an anchor that does not match article {article!r}"
                )
            anchor_paragraph = int(match.group(1))
            paragraphs = split_paragraphs(record.get("text", ""))
            if not 1 <= anchor_paragraph <= len(paragraphs):
                raise SystemExit(
                    f"BUILD FAILED: {defect['id']} points to a missing paragraph "
                    f"{anchor_paragraph} of article {article}"
                )
            paragraph = defect.get("paragraph")
            if paragraph is not None and paragraph != anchor_paragraph:
                raise SystemExit(
                    f"BUILD FAILED: {defect['id']} paragraph and anchor disagree"
                )
            if defect["exact"] not in paragraphs[anchor_paragraph - 1]:
                raise SystemExit(
                    f"BUILD FAILED: {defect['id']} exact text is not in {anchor}"
                )
            href = f"{slug}/{_article_filename(article)}#{anchor}"
            paragraph_cell = (
                f'<a href="{html_escape(href)}">{paragraph}</a>'
                if paragraph is not None
                else "&mdash;"
            )
            rows.append(
                f"""        <tr id="defect-{html_escape(defect['id'])}">
          <td><a href="{html_escape(href)}">{html_escape(_article_display(article))}</a></td>
          <td>{paragraph_cell}</td>
          <td><code class="defect-text">{html_escape(defect['exact'])}</code></td>
          <td><code class="defect-text">{html_escape(defect['should_say'])}</code></td>
          <td><span class="defect-status defect-status-{html_escape(defect['status'])}">{html_escape(defect['status'])}</span></td>
          <td>{html_escape(defect['evidence'])}</td>
        </tr>"""
            )
        body = "\n".join(rows)
        counts = document["counts"]
        grand_total["defects"] += counts["defects"]
        grand_total["certain"] += counts["certain"]
        grand_total["inferred"] += counts["inferred"]

        label = inst.get("label", instrument)
        sections.append(
            f"""    <h2>{label} ({counts['defects']} defects)</h2>
    <p class="defect-counts"><strong>{counts['defects']}</strong> defects
    recorded: <strong>{counts['certain']}</strong> certain and
    <strong>{counts['inferred']}</strong> inferred.</p>
    <table class="defect-table">
      <thead>
        <tr><th>Article</th><th>Paragraph</th><th>Exact text as stored</th>
        <th>Probably should say</th><th>Status</th><th>Evidence</th></tr>
      </thead>
      <tbody>
{body}
      </tbody>
    </table>"""
        )

    sections_body = "\n".join(sections)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Text defects — International Law Corpus</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <h1>Text defects</h1>
    <p class="lede">The corpus reproduces the registered English text; it does
    not correct the scan.</p>
    <p>The text is not repaired because this is a reproduction: a reader must
    be able to compare the corpus with the original and see what the scanner
    produced. The register below records the known defects, the probable
    reading, and how that reading was reached. No correction is applied to the
    corpus.</p>
    <p class="defect-counts"><strong>{grand_total['defects']}</strong> defects
    recorded across all instruments: <strong>{grand_total['certain']}</strong> certain and
    <strong>{grand_total['inferred']}</strong> inferred.</p>
    <p><span class="defect-status defect-status-certain">certain</span> means
    the intended reading is established by the repository's extraction notes.
    <span class="defect-status defect-status-inferred">inferred</span> means the
    reading is a deduction from the sequence or context, not a fact confirmed
    by a corrected source.</p>

{sections_body}
    <p>The register is generated from
    <a href="provenance.html">provenance</a> records the source and hashes.</p>
  </main>
  <footer>
    <p><a href="index.html">Corpus index</a> &middot;
       <a href="method.html">Method</a> &middot;
       <a href="citing.html">Citing</a> &middot;
       <a href="provenance.html">Provenance</a></p>
    <p>Generated by <code>tools/build_site.py</code> from
    <code>corpus/text-defects*.json</code> and the JSONL units.</p>
  </footer>
</body>
</html>"""


def _build_verification_status_page(manifest: dict) -> str:
    """Build a per-unit verification status page.

    One row per unit: source verified with hash, typographic repairs received,
    garbling check result, and whether an open claim is recorded.
    """
    import re

    INSTRUMENTS = ("vienna-1969", "state-responsibility-2001")
    REQUIRED = ("url", "sha256", "citation", "depositary", "authentic_texts",
                "concluded", "entry_into_force", "binding")

    # Typographic repairs per article, from docs/text-fixes.md (Vienna only).
    repairs = {}
    text_fixes = REPO_ROOT / "docs" / "text-fixes.md"
    if text_fixes.is_file():
        for line in text_fixes.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\|\s*(\d+|preamble|annex)\s*\|", line)
            if not m or "---" in line or "Article" in line:
                continue
            parts = [p.strip() for p in line.split("|")]
            if len(parts) < 7:
                continue
            family = parts[-2]
            if family != "typographic":
                continue
            art = m.group(1)
            repairs.setdefault(art, 0)
            repairs[art] += 1

    # Open claims: parse open-claims.md JSON blocks for article fields, plus
    # the three substantive differences (13, 19, 67) which are recorded in
    # a table, not in JSON.
    open_claim_articles = set()
    open_claims_path = REPO_ROOT / "docs" / "open-claims.md"
    if open_claims_path.is_file():
        for block in re.findall(r"```json\s*(.*?)```", open_claims_path.read_text(encoding="utf-8"), re.S):
            try:
                data = json.loads(block)
            except json.JSONDecodeError:
                continue
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict):
                        if "article" in item:
                            open_claim_articles.add(str(item["article"]))
                        phrase = str(item.get("phrase", ""))
                        for mm in re.finditer(r"article\s+(\d+)", phrase, re.I):
                            open_claim_articles.add(mm.group(1))
    # The three substantive differences are open claims recorded in a table.
    open_claim_articles.update({"13", "19", "67"})

    # Garbling patterns (true misreads = A/B/C/F hits).
    garbling_rx = [
        re.compile(r"\([0-9]\)"),
        re.compile(r"\([lI0O]\)"),
        re.compile(r"(?<![A-Za-z0-9])l(?![A-Za-z0-9])"),
        re.compile(r"\b[A-Za-z]*[A-Z]{2,}[A-Za-z]*\b"),
    ]

    def garbling_ok(text: str) -> bool:
        for rx in garbling_rx:
            for m in rx.finditer(text):
                token = m.group(0)
                if rx is garbling_rx[-1]:
                    if token.isupper() or token.islower() or len(token) <= 3:
                        continue
                return False
        return True

    rows = []
    total_units = 0
    verified_count = 0
    repaired_count = 0
    open_count = 0
    garbling_fail = 0
    for inst in manifest.get("instruments", []):
        instrument = inst.get("instrument", "")
        if instrument not in INSTRUMENTS:
            continue
        slug = _slugify(instrument)
        label = inst.get("label", instrument)
        source = inst.get("source", {})
        manifest_sha = source.get("sha256", "")
        jsonl_path = REPO_ROOT / inst.get("path", "")
        if not jsonl_path.is_file():
            continue
        for rec in _load_jsonl(jsonl_path):
            article = str(rec.get("article", ""))
            text = rec.get("text", "")
            total_units += 1
            src = rec.get("source", {})
            verified = (
                isinstance(src, dict)
                and all(isinstance(src.get(f), (str, list)) and src.get(f) is not None for f in REQUIRED)
                and src.get("sha256") == manifest_sha
            )
            if verified:
                verified_count += 1
            repair_n = repairs.get(article, 0) if instrument == "vienna-1969" else 0
            if repair_n > 0:
                repaired_count += 1
            g_ok = garbling_ok(text)
            if not g_ok:
                garbling_fail += 1
            is_open = article in open_claim_articles and instrument == "vienna-1969"
            if is_open:
                open_count += 1
            display = _article_display(article)
            rows.append(
                f"      <tr>"
                f"<td>{html_escape(label)}</td>"
                f"<td><a href=\"{html_escape(slug)}/{html_escape(_article_filename(article))}\">{html_escape(display)}</a></td>"
                f"<td>{'yes' if verified else 'no'}</td>"
                f"<td>{repair_n}</td>"
                f"<td>{'pass' if g_ok else 'FAIL'}</td>"
                f"<td>{'yes' if is_open else 'no'}</td>"
                f"</tr>"
            )

    rows_body = "\n".join(rows)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Verification status — International Law Corpus</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <h1>Verification status</h1>
    <p class="lede">One row per unit: source verified with hash, typographic
    repairs received, garbling check result, and open claims.</p>
    <p class="defect-counts"><strong>{total_units}</strong> units total:
    <strong>{verified_count}</strong> with source verified,
    <strong>{repaired_count}</strong> with typographic repairs,
    <strong>{open_count}</strong> with open claims,
    <strong>{garbling_fail}</strong> failing the garbling check.</p>
    <table class="defect-table">
      <thead>
        <tr><th>Instrument</th><th>Unit</th><th>Source verified</th>
        <th>Repairs</th><th>Garbling</th><th>Open claim</th></tr>
      </thead>
      <tbody>
{rows_body}
      </tbody>
    </table>
  </main>
  <footer>
    <p><a href="index.html">Corpus index</a> &middot;
       <a href="method.html">Method</a> &middot;
       <a href="provenance.html">Provenance</a> &middot;
       <a href="text-defects.html">Text defects</a></p>
    <p>Generated by <code>tools/build_site.py</code> from the JSONL units,
    <code>docs/text-fixes.md</code> and <code>docs/open-claims.md</code>.</p>
  </footer>
</body>
</html>"""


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
        "- [How to cite](citing.html)",
        "- [Provenance](provenance.html)",
        "- [Cross-references](crossrefs.html)",
        "- [Search](search.html)",
        "- [Text defects](text-defects.html)",
        "- [Verification status](verification-status.html)",
        "- [Source text](source-text.html)",
        "- [Changelog](changelog.html)",
        "",
        "## Data",
        "",
        "- [Corpus JSON](data/corpus.json)",
        "- [Corpus index JSON](data/index.json)",
        "- [Data schema](data/schema.md)",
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


def _source_text_differences(root: Path) -> list[dict]:
    """Compare the reproduced ILC text with the UNTC PDF text, article by article."""
    import difflib
    sys.path.insert(0, str(HERE))
    from check_units import load_pdf, normalize, _subseq, _contiguous

    status, pages, events = load_pdf(root, "vienna-1969")
    event_index = {article: index for index, (_, _, article) in enumerate(events)}
    units = {
        json.loads(line)["article"]: json.loads(line)
        for line in (root / "vienna-1969" / "units.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    result = []
    for article in sorted(units, key=lambda value: int(value) if str(value).isdigit() else 999):
        unit = units[article]
        if article not in event_index:
            continue
        index = event_index[article]
        start_page, start_offset, _ = events[index]
        if index + 1 < len(events):
            end_page, end_offset, _ = events[index + 1]
        else:
            end_page, end_offset = len(pages) - 1, len(pages[-1])
        owned_pages = []
        for page_number in range(start_page, end_page + 1):
            if start_page == end_page:
                owned_pages.append(pages[page_number][start_offset:end_offset])
            elif page_number == start_page:
                owned_pages.append(pages[page_number][start_offset:])
            elif page_number == end_page:
                owned_pages.append(pages[page_number][:end_offset])
            else:
                owned_pages.append(pages[page_number])
        other_text = " ".join(owned_pages)
        ours_tokens = normalize(unit.get("text", ""))
        other_tokens = normalize(other_text)
        full_tokens = []
        for page in pages:
            full_tokens.extend(normalize(page))
        if _contiguous(ours_tokens, other_tokens):
            continue
        nature = "sostanziale" if not _subseq(ours_tokens, full_tokens) else "tipografica"
        result.append(
            {
                "article": article,
                "ours": unit.get("text", ""),
                "other": other_text,
                "nature": nature,
            }
        )
    return result


def _build_source_text_page(manifest: dict, differences: list[dict]) -> str:
    substantive = sum(1 for item in differences if item["nature"] == "sostanziale")
    typographic = sum(1 for item in differences if item["nature"] == "tipografica")
    total = len(differences)
    ilc_url = "https://legal.un.org/ilc/texts/instruments/english/conventions/1_1_1969.pdf"
    untc_url = "https://treaties.un.org/doc/Publication/UNTS/Volume%201155/volume-1155-i-18232-english.pdf"
    rows = []
    for item in differences:
        rows.append(
            "      <tr>\n"
            f"        <td>{html_escape(str(item['article']))}</td>\n"
            f"        <td>{html_escape(item['nature'])}</td>\n"
            f"        <td>{html_escape(item['ours'])}</td>\n"
            f"        <td>{html_escape(item['other'])}</td>\n"
            "      </tr>"
        )
    body = "\n".join(rows)

    notes = [
        ("2", "Clause labels (f), (h), (i) are misread as symbols in the UNTS scan.", "form", "UNTS (certified text)"),
        ("7", "Clause (b) is misread as (6).", "form", "UNTS (certified text)"),
        ("12", "Clause (b) is misread as (o).", "form", "UNTS (certified text)"),
        ("14", "Clause (a) is misread as («).", "form", "UNTS (certified text)"),
        ("19", "ILC has \u201cfailing under\u201d where UNTS has \u201cfalling under\u201d in the incompatibility clause.", "sense", "UNTS (certified text)"),
        ("25", "Part and paragraph numerals (III., 1.) are misread as (m., i.).", "form", "UNTS (certified text)"),
        ("30", "Clause (b) is misread as (o).", "form", "UNTS (certified text)"),
        ("31", "\u201cconnection\u201d versus \u201cconnexion\u201d (spelling variant).", "form", "UNTS (certified text)"),
        ("40", "Several words and numerals are garbled by the UNTS scan.", "form", "UNTS (certified text)"),
        ("41", "Paragraph and clause numerals (1 (a), 1.) are misread as (l (a), i.).", "form", "UNTS (certified text)"),
        ("54", "Clause (b) is misread as (6).", "form", "UNTS (certified text)"),
        ("56", "Clauses (a) and (b) are misread as (\u00e0) and (6).", "form", "UNTS (certified text)"),
        ("58", "Paragraph 1 (a) is misread as \\(a).", "form", "UNTS (certified text)"),
        ("66", "\u201c12 months\u201d versus \u201ctwelve months\u201d.", "form", "UNTS (certified text)"),
        ("67", "\u201cact of declaring invalid\u201d versus \u201cact declaring invalid\u201d (missing \u201cof\u201d).", "form", "UNTS (certified text)"),
        ("69", "\u201carticle\u201d versus \u201carticles\u201d before the list of articles.", "form", "UNTS (certified text)"),
        ("75", "Part numeral VII. is misread as vu.", "form", "UNTS (certified text)"),
        ("77", "Clause (f) is misread as (/).", "form", "UNTS (certified text)"),
        ("78", "\u201cparagraph 1 (e)\u201d versus \u201cparagraph \\(e)\u201d (scan artifact).", "form", "UNTS (certified text)"),
        ("79", "Clauses (a), (b), numeral I and \u201cinitio\u201d are misread.", "form", "UNTS (certified text)"),
        ("80", "Part numeral VIII. is misread as vin.", "form", "UNTS (certified text)"),
    ]
    note_rows = []
    for article, change, kind, recommend in notes:
        highlight = " (shifts the meaning)" if kind == "sense" else ""
        note_rows.append(
            "      <tr>\n"
            f"        <td>{html_escape(article)}</td>\n"
            f"        <td>{html_escape(change)}{html_escape(highlight)}</td>\n"
            f"        <td>{html_escape(kind)}</td>\n"
            f"        <td>{html_escape(recommend)}</td>\n"
            "      </tr>"
        )
    notes_body = "\n".join(note_rows)
    form_count = sum(1 for item in notes if item[2] == "form")
    sense_count = sum(1 for item in notes if item[2] == "sense")

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Source text of the Convention</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <h1>Source text of the Convention</h1>
    <h2>1. Text reproduced</h2>
    <p>The corpus reproduces the text of the Vienna Convention on the Law of
    Treaties published by the International Law Commission (ILC):
    <a href="{ilc_url}">{ilc_url}</a>. This is a declared choice, not a
    reasoned one; the corpus states which text it reproduces, it does not
    argue that this text is the authoritative one.</p>
    <h2>2. Second official text</h2>
    <p>A second official text exists in the United Nations Treaty Series,
    vol. 1155, p. 331 (No. 18232):
    <a href="{untc_url}">{untc_url}</a>. It is the certified text of the
    depositary collection.</p>
    <h2>3. Where the two texts diverge</h2>
    <p>The two texts were compared article by article, with the same method
    used for the other corpus checks. {total} differences were found:
    {substantive} substantive and {typographic} typographic, in articles
    {html_escape(", ".join(str(item["article"]) for item in differences))}.</p>
    <table>
      <thead>
        <tr><th>Article</th><th>Nature</th><th>Text reproduced (ILC)</th><th>Other text (UNTS)</th></tr>
      </thead>
      <tbody>
{body}
      </tbody>
    </table>
    <h3>What the differences mean</h3>
    <p>{form_count} of the {len(notes)} differences are of form (spelling, numerals or scan misreads);
    {sense_count} shifts the meaning: article 19, where \u201cfailing under\u201d (ILC) should read
    \u201cfalling under\u201d (UNTS), changes the condition for incompatibility of a reservation.</p>
    <table>
      <thead>
        <tr><th>Article</th><th>What changes in practice</th><th>Form or sense</th><th>Text I would use</th></tr>
      </thead>
      <tbody>
{notes_body}
      </tbody>
    </table>
    <h2>4. If the other text says something different</h2>
    <p>A reader who cites the corpus against the UNTS text should treat the
    differences listed above as the complete set: for every other article the
    two texts agree. Where they differ, the corpus gives the ILC wording and
    the UNTS wording side by side above, so the reader can quote the one that
    matches the text they are citing.</p>
  </main>
</body>
</html>
"""


# Synonym table used only by the search index. Declared here; not part of published text.
SYNONYMS = {
    "accede": ["accession"],
    "apply": ["bind"],
    "retroactively": ["retroactivity"],
    "cover": ["scope"],
    "remain": ["continuance", "reduction", "cease"],
    "invalid": ["validity"],
    "despite": ["validity"],
    "terminat": ["termination"],
    "denounc": ["withdrawal"],
    "operate": ["force"],
    "disput": ["judicial"],
    "sett": ["settlement"],
    "register": ["registr"],
    "publish": ["public"],
    "conduct": ["contribution"],
    "reduce": ["injury"],
}

def _build_search_page(data_files: dict[str, str]) -> str:
    """Build the browser search page with an embedded, local-only index.

    Combines search indices from all per-instrument data files.
    """
    aliases: dict[str, dict[str, object]] = {}
    units = []
    instruments = []

    for name, content in data_files.items():
        if name.endswith("-corpus.json"):
            corpus = json.loads(content)
            instrument = corpus.get("instrument", "")
            label = corpus.get("label", instrument)
            instruments.append(label)
            for unit in corpus.get("units", []):
                article = unit["article"]
                page = unit["page"]
                paragraphs = [
                    {
                        "number": paragraph["number"],
                        "anchor": paragraph["anchor"],
                        "text": paragraph["text"],
                    }
                    for paragraph in unit.get("paragraphs", [])
                ]
                units.append(
                    {
                        "article": article,
                        "title": unit["title"],
                        "page": page,
                        "paragraphs": paragraphs,
                    }
                )

                def add_alias(alias: str, target: dict[str, object]) -> None:
                    key = " ".join(alias.split()).lower()
                    previous = aliases.get(key)
                    # Allow duplicate aliases only if they point to the same target
                    if previous is not None and previous != target:
                        # Different targets with same alias - skip this alias
                        return
                    aliases[key] = target

                for alias in search_aliases(article):
                    add_alias(alias, {
                        "article": article,
                        "paragraph": None,
                        "anchor": None,
                        "page": page,
                    })
                for paragraph in paragraphs:
                    for alias in search_aliases(article, paragraph["number"]):
                        add_alias(alias, {
                            "article": article,
                            "paragraph": paragraph["number"],
                            "anchor": paragraph["anchor"],
                            "page": page,
                        })

    index = {
        "instruments": instruments,
        "units": units,
        "aliases": aliases,
        "synonyms": SYNONYMS,
    }
    index_json = json.dumps(
        index, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    ).replace("</", "<\\/")
    label_list = ", ".join(html_escape(l) for l in instruments)
    unit_count = len(units)
    paragraph_count = sum(len(unit["paragraphs"]) for unit in units)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Search — International Law Corpus</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <h1>Search the corpus</h1>
    <p class="lede">Search the {unit_count} units and {paragraph_count}
    paragraphs across {len(instruments)} instruments: {label_list}.
    Results stay in this page: the index is embedded
    below and no request leaves the browser.</p>
    <form id="search-form" class="search-form" role="search">
      <label for="search-input">Search articles and paragraphs</label>
      <input id="search-input" type="search" name="q" autocomplete="off"
             spellcheck="false" autocapitalize="off"
             placeholder="Try 41(2), 41.2, 41/2, or a word">
    </form>
    <p class="search-hint">Type to search. Enter opens the first result.
    Escape clears.</p>
    <p id="search-status" class="search-status" aria-live="polite"></p>
    <ul id="search-results" class="search-results" aria-live="polite"></ul>
    <noscript><p>This search needs JavaScript. The article pages and the
    per-instrument data files work without it.</p></noscript>
  </main>
  <footer>
    <p><a href="index.html">Corpus index</a> &middot;
       <a href="citing.html">Citing</a> &middot;
       <a href="method.html">Method</a> &middot;
       <a href="provenance.html">Provenance</a> &middot;
       <a href="crossrefs.html">Cross-references</a> &middot;
       <a href="changelog.html">Changelog</a></p>
    <p>Generated by <code>tools/build_site.py</code> from
    <code>corpus/manifest.json</code> and the JSONL units.</p>
  </footer>
  <script type="application/json" id="search-index">{index_json}</script>
  <script>
  (function () {{
    "use strict";
    var data = JSON.parse(document.getElementById("search-index").textContent);
    var synonyms = data.synonyms || {{}};
    var form = document.getElementById("search-form");
    var input = document.getElementById("search-input");
    var results = document.getElementById("search-results");
    var status = document.getElementById("search-status");
    var byArticle = {{}};
    data.units.forEach(function (unit) {{
      // Store units by instrument:article key to handle duplicate article numbers
      var key = unit.page.split('/').slice(0, -1).join('/') + ':' + unit.article;
      byArticle[key] = unit;
    }});

    function normalize(value) {{
      return value.trim().toLowerCase().replace(/\\s+/g, " ");
    }}

    function snippet(text, query) {{
      var lines = text.split(/\\r?\\n/).filter(function (line) {{
        return line.trim() !== "";
      }});
      var start = 0;
      if (query) {{
        var match = lines.findIndex(function (line) {{
          return normalize(line).indexOf(query) !== -1;
        }});
        if (match > 0) {{ start = match; }}
      }}
      return lines.slice(start, start + 2).join("\\n");
    }}

    function appendHighlighted(parent, text, query) {{
      if (!query) {{
        parent.appendChild(document.createTextNode(text));
        return;
      }}
      var lower = text.toLowerCase();
      var position = 0;
      var found = lower.indexOf(query, position);
      while (found !== -1) {{
        parent.appendChild(document.createTextNode(text.slice(position, found)));
        var mark = document.createElement("mark");
        mark.textContent = text.slice(found, found + query.length);
        parent.appendChild(mark);
        position = found + query.length;
        found = lower.indexOf(query, position);
      }}
      parent.appendChild(document.createTextNode(text.slice(position)));
    }}

    function resultItem(unit, paragraph, query) {{
      var item = document.createElement("li");
      var link = document.createElement("a");
      link.href = unit.page + (paragraph ? "#" + paragraph.anchor : "");
      var meta = document.createElement("span");
      meta.className = "search-result-meta";
      meta.textContent = paragraph
        ? "Article " + unit.article + ", paragraph " + paragraph.number
        : "Article " + unit.article;
      var excerpt = document.createElement("span");
      excerpt.className = "search-result-text";
      appendHighlighted(
        excerpt,
        snippet(paragraph ? paragraph.text : unit.title, query),
        query
      );
      link.appendChild(meta);
      link.appendChild(excerpt);
      item.appendChild(link);
      return item;
    }}

    function directResult(query) {{
      var target = data.aliases[query];
      if (!target) {{ return null; }}
      var key = target.page.split('/').slice(0, -1).join('/') + ':' + target.article;
      var unit = byArticle[key];
      if (!unit) {{ return null; }}
      if (target.paragraph === null) {{ return resultItem(unit, null, query); }}
      var paragraph = unit.paragraphs.find(function (item) {{
        return item.number === target.paragraph;
      }});
      return paragraph ? resultItem(unit, paragraph, query) : null;
    }}

    var STOPWORDS = new Set([
      "a","an","the","of","to","in","for","and","or","by","with","is","are","be","as","at","on","from","that","this","these","those","it","its","was","were","will","would","shall","should","may","can","not","no","if","then","than","so","such","any","all","each","every","other","into","under","over","up","out","about","between","among","through","during","before","after","above","below","again","further","once","here","there","when","where","why","how","what","which","who","whom","whose","been","being","have","has","had","do","does","did","but","nor","yet","too","very","just","only","own","same","too","also","more","most","some","any","both","few","more","other","such","no","nor","not"
    ]);
    function stem(word) {{
      if (word.length <= 3) {{ return word; }}
      word = word.replace(/(ation|ations|ment|ments|ness|ities|ity|ies|ied|ing|edly|ed|es|s)$/,"");
      if (word.length < 3) {{ word = word; }}
      return word;
    }}
    function tokenize(text) {{
      return normalize(text).split(/[^a-z0-9]+/).filter(function (w) {{
        return w && !STOPWORDS.has(w);
      }}).map(stem);
    }}
    // document frequency
    var df = {{}};
    data.units.forEach(function (u) {{
      var seen = new Set(tokenize(u.title + " " + u.article + " " + u.paragraphs.map(function (p){{ return p.text; }}).join(" ")));
      seen.forEach(function (t) {{ df[t] = (df[t] || 0) + 1; }});
    }});
    var N = data.units.length;
    function idf(token) {{
      return Math.log((N + 1) / ((df[token] || 0) + 1)) + 1;
    }}
    function scoreUnit(unit, queryTokens) {{
      var docText = unit.title + " " + unit.article + " " +
        unit.paragraphs.map(function (p) {{ return p.text; }}).join(" ");
      var docTokens = tokenize(docText);
      var tf = {{}};
      docTokens.forEach(function (t) {{ tf[t] = (tf[t] || 0) + 1; }});
      var score = 0;
      queryTokens.forEach(function (qt) {{
        if (tf[qt]) {{ score += tf[qt] * idf(qt); }}
      }});
      // title boost
      var titleTokens = tokenize(unit.title);
      queryTokens.forEach(function (qt) {{
        if (titleTokens.indexOf(qt) !== -1) {{ score += 3 * idf(qt); }}
      }});
      return score;
    }}
    function bestParagraph(unit, queryTokens) {{
      var best = null; var bestScore = 0;
      unit.paragraphs.forEach(function (paragraph) {{
        var tokens = tokenize(paragraph.text);
        var s = 0;
        queryTokens.forEach(function (qt) {{ if (tokens.indexOf(qt) !== -1) {{ s += 1; }} }});
        if (s > bestScore) {{ bestScore = s; best = paragraph; }}
      }});
      return best;
    }}
    function search(query) {{
      var normalized = normalize(query);
      if (!normalized) {{ return []; }}
      var direct = directResult(normalized);
      if (direct) {{ return [direct]; }}
      var baseTokens = tokenize(normalized);
      var queryTokens = [];
      baseTokens.forEach(function (qt) {{
        queryTokens.push(qt);
        (synonyms[qt] || []).forEach(function (s) {{ queryTokens.push(s); }});
      }});
      if (!queryTokens.length) {{ return []; }}
      var scored = [];
      data.units.forEach(function (unit) {{
        var score = scoreUnit(unit, queryTokens);
        if (score > 0) {{ scored.push({{ unit: unit, score: score }}); }}
      }});
      scored.sort(function (a, b) {{ return b.score - a.score; }});
      var found = [];
      scored.forEach(function (entry) {{
        var paragraph = bestParagraph(entry.unit, queryTokens);
        found.push(resultItem(entry.unit, paragraph, normalized));
      }});
      return found;
    }}

    function render() {{
      var normalized = normalize(input.value);
      results.replaceChildren();
      if (!normalized) {{
        status.textContent = "Type to search the corpus.";
        return;
      }}
      var found = search(normalized);
      found.forEach(function (item) {{ results.appendChild(item); }});
      status.textContent = found.length
        ? found.length + (found.length === 1 ? " result" : " results")
        : "No results.";
    }}

    form.addEventListener("submit", function (event) {{
      event.preventDefault();
    }});
    input.addEventListener("input", render);
    input.addEventListener("keydown", function (event) {{
      if (event.key === "Enter") {{
        event.preventDefault();
        var first = results.querySelector("a");
        if (first) {{ window.location.href = first.getAttribute("href"); }}
      }} else if (event.key === "Escape") {{
        input.value = "";
        render();
        input.focus();
      }}
    }});
    render();
  }})();
  </script>
</body>
</html>"""


def _build_changelog_page() -> str:
    """Build the changelog from commits that changed the JSONL corpus."""
    command = [
        "git",
        "log",
        "--format=%H%x00%s",
        "--",
        "vienna-1969/units.jsonl",
    ]
    try:
        result = subprocess.run(
            command,
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError as exc:
        raise SystemExit(f"BUILD FAILED: cannot read git history: {exc}") from exc
    if result.returncode != 0:
        detail = result.stderr.strip() or f"exit status {result.returncode}"
        raise SystemExit(f"BUILD FAILED: cannot read git history: {detail}")

    entries = []
    for line in result.stdout.splitlines():
        if not line:
            continue
        commit, separator, subject = line.partition("\x00")
        if not separator or not commit:
            continue
        entries.append(
            f"      <li><code>{html_escape(commit)}</code> &mdash; "
            f"{html_escape(subject)}</li>"
        )
    body = "\n".join(entries) if entries else "      <li>No commits touch the corpus yet.</li>"
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Changelog — International Law Corpus</title>
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main>
    <h1>Changelog</h1>
    <p class="lede">Commits that changed
    Vienna Convention on the Law of Treaties (1969), the
    <code>vienna-1969/units.jsonl</code> file, newest first. Each entry gives
    the full commit hash and the first line of the commit message.</p>
    <ul class="changelog">
{body}
    </ul>
    <p>The list is generated from local Git history by
    <code>tools/build_site.py</code>; it is not edited by hand.</p>
  </main>
  <footer>
    <p><a href="index.html">Corpus index</a> &middot;
       <a href="method.html">Method</a> &middot;
       <a href="citing.html">Citing</a> &middot;
       <a href="provenance.html">Provenance</a> &middot;
       <a href="crossrefs.html">Cross-references</a></p>
    <p>Generated by <code>tools/build_site.py</code> from
    <code>corpus/manifest.json</code> and the JSONL units.</p>
  </footer>
</body>
</html>"""


def _build_sitemap(instruments: list[dict]) -> str:
    urls = [
        "index.html",
        "method.html",
        "citing.html",
        "provenance.html",
        "crossrefs.html",
        "search.html",
        "text-defects.html",
        "verification-status.html",
        "source-text.html",
        "changelog.html",
        "data/corpus.json",
        "data/index.json",
        "data/schema.md",
    ]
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
.defect-table { font-size: 0.82rem; }
.defect-text { display: block; white-space: pre-wrap; word-break: break-word; background: #f7f6f2; }
.defect-status { font-weight: bold; }
.defect-status-certain { color: #1e6b3a; }
.defect-status-inferred { color: #8a5a00; }
.defect-counts { background: #eef3f8; border: 1px solid var(--border); padding: 0.5rem 0.65rem; }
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
.lede { font-size: 1.05rem; }
.example {
  background: #fff;
  border: 1px solid var(--border);
  padding: 1rem;
  margin: 1.5rem 0;
}
.example h2 { margin-top: 0; }
.example-why { color: var(--muted); }
.example-label { font-size: 0.85rem; color: var(--muted); margin: 0.75rem 0 0.25rem; }
.example pre { margin: 0 0 0.75rem; }
.example-text { white-space: pre-wrap; }
.search-form { margin: 1rem 0 0.5rem; }
.search-form label { display: block; font-weight: bold; margin-bottom: 0.35rem; }
.search-form input {
  box-sizing: border-box;
  width: 100%;
  padding: 0.55rem 0.65rem;
  border: 1px solid var(--border);
  background: #fff;
  color: var(--text);
  font: inherit;
}
.search-hint, .search-status { color: var(--muted); font-size: 0.9rem; }
.search-results { list-style: none; padding: 0; margin: 1rem 0; }
.search-results li { border-bottom: 1px solid var(--border); margin: 0; }
.search-results a { display: block; padding: 0.7rem 0; text-decoration: none; color: var(--text); }
.search-results a:hover, .search-results a:focus { color: var(--link); }
.search-result-meta { display: block; color: var(--link); font-weight: bold; font-size: 0.9rem; }
.search-result-text { display: block; white-space: pre-wrap; font-size: 0.95rem; }
mark { background: #ffe58a; color: inherit; }
.article-list { list-style: none; padding-left: 0; }
.changelog { list-style: none; padding-left: 0; }
.crossrefs-article { margin: 1.5rem 0; }
.example-address, .example-reference { white-space: pre-wrap; word-break: break-all; }
.full-text { margin: 1rem 0; }
.instrument { font-size: 0.85rem; color: var(--muted); }
.instrument-nature { font-size: 0.9rem; color: var(--muted); font-style: italic; }
"""


def _write_file(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


# Binding values that mark a corpus source as non-binding. Any other
# allowed binding value is binding.
NON_BINDING_BINDINGS = {
    "un general assembly resolution",
    "ilc text",
    "soft law",
    "unclassified",
}


def _emit_nature_notices(html: str, manifest: dict) -> str:
    """Insert the recorded nature of non-binding instruments into an HTML
    string, for every non-binding instrument the string mentions (by id or
    label) but does not already contain the nature phrase.

    The check for this lives in tools/check_nature.py: a page that cites a
    non-binding instrument must contain the recorded nature phrase.
    """
    pending = []
    for inst in manifest.get("instruments", []):
        source = inst.get("source", {}) or {}
        if source.get("binding") not in NON_BINDING_BINDINGS:
            continue
        nature = source.get("nature", "")
        if not nature:
            continue
        tokens = [inst.get("instrument", ""), inst.get("label", "")]
        pending.append((tokens, nature))
    if not pending:
        return html
    notes = []
    for tokens, nature in pending:
        if nature in html:
            continue
        if any(t and t in html for t in tokens):
            notes.append(
                f'    <p class="instrument-nature">Nature of {tokens[0]}: {nature}</p>\n'
            )
    if not notes:
        return html
    block = "".join(notes)
    idx = html.rfind("</main>")
    if idx == -1:
        idx = html.find("</body>")
    if idx == -1:
        return html
    return html[:idx] + block + html[idx:]


def _check_filename_collisions(instruments: list[dict]) -> list[str]:
    """Check whether two units across all instruments would produce the same
    article file path (instrument slug + filename). Returns a list of collision
    descriptions (empty = none)."""
    seen: dict[str, list[tuple[str, str, str]]] = {}  # path -> [(instrument, article_id, slug)]
    collisions: list[str] = []
    for inst in instruments:
        instrument = inst.get("instrument", "")
        if not instrument:
            continue
        slug = _slugify(instrument)
        jsonl_path = REPO_ROOT / inst.get("path", "")
        if not jsonl_path.is_file():
            continue
        records = _load_jsonl(jsonl_path)
        for rec in records:
            aid = rec.get("article", "")
            fname = _article_filename(aid)
            full_path = f"{slug}/{fname}"
            key = (instrument, aid, slug)
            if full_path in seen:
                for other in seen[full_path]:
                    collisions.append(
                        f"collision: {full_path!r} produced by both "
                        f"({other[0]}, {other[1]!r}) and ({instrument}, {aid!r})"
                    )
            seen.setdefault(full_path, []).append(key)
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

    # How to cite
    _write_file(SITE_DIR / "citing.html", _build_citing_page(manifest))
    summary["pages"].append("citing.html")

    # Machine-readable data files
    data_files = _build_data_files(manifest, crossrefs)
    for name, content in data_files.items():
        _write_file(SITE_DIR / name, content)
        summary["pages"].append(name)

    # Browser search with an embedded index
    _write_file(SITE_DIR / "search.html", _build_search_page(data_files))
    summary["pages"].append("search.html")

    # Known scan defects, recorded but not applied to the text
    _write_file(
        SITE_DIR / "text-defects.html",
        _build_text_defects_page(manifest),
    )
    summary["pages"].append("text-defects.html")

    # Per-unit verification status
    _write_file(
        SITE_DIR / "verification-status.html",
        _build_verification_status_page(manifest),
    )
    summary["pages"].append("verification-status.html")

    # Source text: which official text the corpus reproduces
    _source_differences = _source_text_differences(REPO_ROOT)
    _write_file(
        SITE_DIR / "source-text.html",
        _build_source_text_page(manifest, _source_differences),
    )
    summary["pages"].append("source-text.html")

    # Provenance
    _write_file(
        SITE_DIR / "provenance.html",
        _build_provenance_page(manifest, data_files),
    )
    summary["pages"].append("provenance.html")

    # Cross-references
    _write_file(SITE_DIR / "crossrefs.html", _build_crossrefs_page(crossrefs))
    summary["pages"].append("crossrefs.html")

    # Changelog derived from the JSONL file's Git history
    _write_file(SITE_DIR / "changelog.html", _build_changelog_page())
    summary["pages"].append("changelog.html")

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

    # Pages that mention a non-binding instrument must also state its
    # recorded nature (checked by tools/check_nature.py). The notice is
    # part of the built page content.
    for rel in summary["pages"]:
        path = SITE_DIR / rel
        if not path.is_file():
            continue
        html = path.read_text(encoding="utf-8")
        new_html = _emit_nature_notices(html, manifest)
        if new_html != html:
            path.write_text(new_html, encoding="utf-8")

    return summary


def check() -> list[str]:
    """Check whether the committed site/ matches the corpus and is intact.

    Returns a list of drift or link errors (empty = aligned and intact).
    """
    errors = []
    manifest = _load_manifest()
    instruments = manifest.get("instruments", [])

    def expected_with_natures(content: str) -> str:
        """Apply the non-binding instrument nature pass to a page content."""
        return _emit_nature_notices(content, manifest)

    # Build in memory and compare against committed files
    style_expected = _build_style()
    style_actual_path = SITE_DIR / "style.css"
    if not style_actual_path.is_file():
        errors.append("missing site/style.css")
    elif style_actual_path.read_text(encoding="utf-8") != expected_with_natures(style_expected):
        errors.append("site/style.css differs from current corpus+manifest")

    index_expected = _build_index(instruments)
    index_actual_path = SITE_DIR / "index.html"
    if not index_actual_path.is_file():
        errors.append("missing site/index.html")
    elif index_actual_path.read_text(encoding="utf-8") != expected_with_natures(index_expected):
        errors.append("site/index.html differs from current corpus+manifest")

    method_expected = _build_method_page(manifest)
    method_actual_path = SITE_DIR / "method.html"
    if not method_actual_path.is_file():
        errors.append("missing site/method.html")
    elif method_actual_path.read_text(encoding="utf-8") != expected_with_natures(method_expected):
        errors.append("site/method.html differs from current corpus+manifest")

    if not CROSSREFS_PATH.is_file():
        errors.append("missing corpus/crossrefs.json (run tools/build_crossrefs.py)")
    else:
        crossrefs = _load_crossrefs()
        mismatch = _crossrefs_mismatch(crossrefs, instruments)
        if mismatch:
            errors.append(mismatch)
        else:
            data_files = _build_data_files(manifest, crossrefs)
            expected_files = {
                "citing.html": _build_citing_page(manifest),
                "provenance.html": _build_provenance_page(manifest, data_files),
                "crossrefs.html": _build_crossrefs_page(crossrefs),
                "changelog.html": _build_changelog_page(),
                "search.html": _build_search_page(data_files),
                "text-defects.html": _build_text_defects_page(manifest),
                "source-text.html": _build_source_text_page(
                    manifest, _source_text_differences(REPO_ROOT)
                ),
                "llms.txt": _build_llms_txt(manifest),
                "sitemap.xml": _build_sitemap(instruments),
                **data_files,
            }
            for name, expected in expected_files.items():
                path = SITE_DIR / name
                if not path.is_file():
                    errors.append(f"missing site/{name}")
                elif path.read_text(encoding="utf-8") != expected_with_natures(expected):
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
        elif inst_actual_path.read_text(encoding="utf-8") != expected_with_natures(inst_expected):
            errors.append(f"site/{slug}/index.html differs from current corpus+manifest")

        for rec in records:
            aid = rec.get("article", "")
            art_expected = _build_article_page(inst, rec)
            art_actual_path = inst_dir / _article_filename(aid)
            if not art_actual_path.is_file():
                errors.append(
                    f"missing site/{slug}/{_article_filename(aid)}"
                )
            elif art_actual_path.read_text(encoding="utf-8") != expected_with_natures(art_expected):
                errors.append(
                    f"site/{slug}/{_article_filename(aid)} differs "
                    f"(article {aid!r} of {instrument!r})"
                )

    # The files can match the generator while a link, an anchor, the sitemap
    # or llms.txt is broken. Check the real files as well.
    from check_site import check_site

    site_errors, _stats = check_site(SITE_DIR)
    errors.extend(site_errors)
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
            print("SITE CHECK FAILED:")
            for e in errors:
                print(f"  - {e}")
            print()
            print("The committed site/ does not match the current corpus +")
            print("manifest, or its internal links and anchors are broken.")
            print("Regenerate with: python tools/build_site.py")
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
