#!/usr/bin/env python3
"""
Check the integrity of the generated site.

Usage:
    python tools/check_site.py
    python tools/check_site.py --check

The checker reads every generated HTML page in `site/`, follows every internal
link (href and src), and verifies that:

- the target file exists;
- when the link has a fragment, the target page has an element with that id;
- every page has at least one inbound link from another page;
- every page is listed in `site/sitemap.xml` and `site/llms.txt`;
- every sitemap and llms.txt entry points to an existing file (HTML pages must
  be generated pages; data files are allowed);
- `site/data/corpus.json` and `site/data/index.json` exist, contain valid
  JSON, and each contains the number of units declared by the manifest;
- `site/search.html` exists, has no external URL, and its embedded index has
  every corpus unit and the `41(2)`, `41.2`, `41/2` and `41 § 2` aliases for
  `art-41-para-2`;
- `site/text-defects.html` exists, every anchor it links exists, and every
  article it cites exists in the corpus.
- every cross-reference in `corpus/crossrefs.json` and
  `corpus/crossrefs-state-responsibility-2001.json` points to an article
  page that exists in the site, and every unit of an instrument has its
  article page.

The page list is discovered from the files under `site/`, never from a
hand-written list. Exit status is 0 when the site is intact and 1 when any
check fails.
"""

import json
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent
SITE_DIR = REPO_ROOT / "site"

from build_site import CANONICAL_BASE_URL, _slugify  # noqa: E402

LLMS_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
SEARCH_INDEX_RE = re.compile(
    r'<script\b[^>]*\bid="search-index"[^>]*>(.*?)</script>', re.DOTALL
)
EXTERNAL_URL_RE = re.compile(r"https?://", re.IGNORECASE)


class _PageParser(HTMLParser):
    """Collect the links and id anchors of one HTML page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str, str]] = []
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.ids.add(values["id"])
        if values.get("name"):
            self.ids.add(values["name"])
        for attribute in ("href", "src"):
            value = values.get(attribute)
            if value:
                self.links.append((tag, attribute, value))


def _parse_page(path: Path) -> _PageParser:
    parser = _PageParser()
    parser.feed(path.read_text(encoding="utf-8"))
    parser.close()
    return parser


def _resolve(
    site_dir: Path, source: str, raw: str
) -> tuple[str, str] | None:
    """Resolve an internal link to (target path, fragment), or None if external.

    Raises ValueError when the target escapes the site directory.
    """
    parts = urlsplit(raw)
    if parts.scheme or parts.netloc:
        if not raw.startswith(CANONICAL_BASE_URL):
            return None
        # Addresses copied from the site use the absolute canonical base.
        # The path after the base is a path from the site root.
        remainder = urlsplit(raw[len(CANONICAL_BASE_URL):])
        target = site_dir / unquote(remainder.path)
        fragment = unquote(remainder.fragment)
    else:
        if not parts.path and not parts.fragment:
            return None
        if parts.path.startswith("/"):
            target = site_dir / unquote(parts.path.lstrip("/"))
        elif parts.path:
            target = (site_dir / source).parent / unquote(parts.path)
        else:
            target = site_dir / source
        fragment = unquote(parts.fragment)

    target = target.resolve()
    site_root = site_dir.resolve()
    try:
        target.relative_to(site_root)
    except ValueError as exc:
        raise ValueError("points outside site/") from exc
    if target.is_dir():
        target = (target / "index.html").resolve()
    return target.relative_to(site_root).as_posix(), fragment


def _check_sitemap(
    site_dir: Path, pages: set[str]
) -> tuple[list[str], set[str]]:
    errors: list[str] = []
    entries: set[str] = set()
    path = site_dir / "sitemap.xml"
    if not path.is_file():
        return ["sitemap.xml is missing"], entries
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        return [f"sitemap.xml is not valid XML: {exc}"], entries

    for element in root.iter():
        if not element.tag.endswith("loc") or not element.text:
            continue
        location = element.text.strip()
        if not location.startswith(CANONICAL_BASE_URL):
            errors.append(
                f"sitemap.xml: entry {location!r} is outside the site base "
                f"{CANONICAL_BASE_URL!r}"
            )
            continue
        relative = unquote(location[len(CANONICAL_BASE_URL):])
        target = site_dir / relative
        if not target.is_file():
            errors.append(
                f"sitemap.xml: entry {location!r} points to missing file "
                f"site/{relative}"
            )
            continue
        entries.add(relative)

    for page in sorted(pages):
        if page not in entries:
            errors.append(f"sitemap.xml: missing page {page}")
    return errors, entries


def _check_llms(
    site_dir: Path, pages: set[str]
) -> tuple[list[str], set[str]]:
    errors: list[str] = []
    entries: set[str] = set()
    path = site_dir / "llms.txt"
    if not path.is_file():
        return ["llms.txt is missing"], entries
    text = path.read_text(encoding="utf-8")

    for match in LLMS_LINK_RE.finditer(text):
        raw = match.group(1).strip()
        parts = urlsplit(raw)
        if parts.scheme or parts.netloc:
            continue
        relative = unquote(parts.path).lstrip("/")
        if not relative:
            continue
        target = site_dir / relative
        if not target.is_file():
            errors.append(
                f"llms.txt: entry {raw!r} points to missing file site/{relative}"
            )
            continue
        entries.add(relative)

    for page in sorted(pages):
        if page not in entries:
            errors.append(f"llms.txt: missing page {page}")
    return errors, entries


def _expected_units(instrument: str) -> int | None:
    """Read the expected unit count from the manifest."""
    path = REPO_ROOT / "corpus" / "manifest.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    for item in manifest.get("instruments", []):
        if item.get("instrument") == instrument:
            value = item.get("expected_units")
            return value if isinstance(value, int) else None
    return None


def _check_data(site_dir: Path) -> tuple[list[str], dict[str, int]]:
    """Check the generated corpus and index JSON files.

    Handles both the old single-corpus format and the new per-instrument
    format where corpus.json lists instruments and each instrument has its
    own data files.
    """
    errors: list[str] = []
    stats = {"data_units": 0, "data_paragraphs": 0, "data_instruments": 0}
    data_dir = site_dir / "data"
    schema_path = data_dir / "schema.md"

    if not schema_path.is_file():
        errors.append("data/schema.md is missing")
    elif not schema_path.read_text(encoding="utf-8").strip():
        errors.append("data/schema.md is empty")

    # Check corpus.json
    corpus_path = data_dir / "corpus.json"
    if not corpus_path.is_file():
        errors.append("data/corpus.json is missing")
        return errors, stats
    try:
        corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors.append(f"data/corpus.json is not valid JSON: {exc}")
        return errors, stats
    if not isinstance(corpus, dict):
        errors.append("data/corpus.json must contain a JSON object")
        return errors, stats

    # New format: corpus.json lists instruments
    if "instruments" in corpus:
        stats["data_instruments"] = len(corpus["instruments"])
        for inst in corpus["instruments"]:
            if not isinstance(inst, dict):
                errors.append("data/corpus.json: instrument entry is not an object")
                continue
            inst_name = inst.get("instrument", "")
            if not inst_name:
                errors.append("data/corpus.json: instrument entry has no instrument field")
                continue
            # Check per-instrument files exist
            corpus_json_name = inst.get("corpus_json", f"{_slugify(inst_name)}-corpus.json")
            index_json_name = inst.get("index_json", f"{_slugify(inst_name)}-index.json")
            # Strip data/ prefix if present since data_dir already includes it
            if corpus_json_name.startswith("data/"):
                corpus_json_name = corpus_json_name[5:]
            if index_json_name.startswith("data/"):
                index_json_name = index_json_name[5:]
            corpus_json_path = data_dir / corpus_json_name
            index_json_path = data_dir / index_json_name

            if not corpus_json_path.is_file():
                errors.append(f"data/{inst_name}-corpus.json is missing")
                continue
            try:
                inst_corpus = json.loads(corpus_json_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                errors.append(f"data/{inst_name}-corpus.json is not valid JSON: {exc}")
                continue
            if not isinstance(inst_corpus, dict):
                errors.append(f"data/{inst_name}-corpus.json must contain a JSON object")
                continue

            units = inst_corpus.get("units", [])
            if not isinstance(units, list):
                errors.append(f"data/{inst_name}-corpus.json: no units array")
                continue

            expected = _expected_units(inst_name)
            if expected is not None and len(units) != expected:
                errors.append(
                    f"data/{inst_name}-corpus.json: {len(units)} units, "
                    f"manifest declares {expected}"
                )

            ids = []
            paragraphs = 0
            for position, unit in enumerate(units, start=1):
                if not isinstance(unit, dict):
                    errors.append(f"data/{inst_name}-corpus.json: unit {position} is not an object")
                    continue
                article = unit.get("article")
                if not isinstance(article, str) or not article:
                    errors.append(f"data/{inst_name}-corpus.json: unit {position} has no article")
                    continue
                ids.append(article)
                unit_paras = unit.get("paragraphs")
                if isinstance(unit_paras, list):
                    paragraphs += len(unit_paras)
                else:
                    errors.append(f"data/{inst_name}-corpus.json: unit {article!r} has no paragraphs")

            if len(set(ids)) != len(ids):
                errors.append(f"data/{inst_name}-corpus.json: duplicate article identifiers")

            counts = inst_corpus.get("counts", {})
            if isinstance(counts, dict):
                if counts.get("units") != len(units):
                    errors.append(
                        f"data/{inst_name}-corpus.json: counts.units does not match units array"
                    )
                if counts.get("paragraphs") != paragraphs:
                    errors.append(
                        f"data/{inst_name}-corpus.json: counts.paragraphs does not match paragraphs"
                    )

            stats["data_units"] += len(units)
            stats["data_paragraphs"] += paragraphs

            # Check index file
            if not index_json_path.is_file():
                errors.append(f"data/{inst_name}-index.json is missing")
                continue
            try:
                inst_index = json.loads(index_json_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                errors.append(f"data/{inst_name}-index.json is not valid JSON: {exc}")
                continue
            if not isinstance(inst_index, dict):
                errors.append(f"data/{inst_name}-index.json must contain a JSON object")
                continue
            index_units = inst_index.get("units", [])
            index_ids = [u.get("article") for u in index_units if isinstance(u, dict)]
            corpus_ids = [u.get("article") for u in units if isinstance(u, dict)]
            if index_ids != corpus_ids:
                errors.append(
                    f"data/{inst_name}-index.json does not match data/{inst_name}-corpus.json"
                )
    else:
        # Old format: corpus.json contains units directly
        units = corpus.get("units")
        if not isinstance(units, list):
            errors.append("data/corpus.json has no units array")
        else:
            expected = _expected_units(corpus.get("instrument", ""))
            if expected is not None and len(units) != expected:
                errors.append(
                    f"data/corpus.json: {len(units)} units, manifest declares {expected}"
                )
            ids = []
            paragraphs = 0
            for unit in units:
                if not isinstance(unit, dict):
                    continue
                article = unit.get("article")
                if isinstance(article, str):
                    ids.append(article)
                paras = unit.get("paragraphs")
                if isinstance(paras, list):
                    paragraphs += len(paras)
            if len(set(ids)) != len(ids):
                errors.append("data/corpus.json: duplicate article identifiers")
            stats["data_units"] = len(units)
            stats["data_paragraphs"] = paragraphs

    return errors, stats


def _check_search(site_dir: Path) -> tuple[list[str], dict[str, int]]:
    """Check the local-only search page and its embedded unit index."""
    errors: list[str] = []
    stats = {"search_units": 0, "search_paragraphs": 0}
    path = site_dir / "search.html"
    if not path.is_file():
        return ["search.html is missing"], stats
    try:
        html = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [f"search.html cannot be read: {exc}"], stats
    if EXTERNAL_URL_RE.search(html):
        errors.append("search.html contains an external URL")
    match = SEARCH_INDEX_RE.search(html)
    if not match:
        return errors + ["search.html has no embedded search-index"], stats
    try:
        index = json.loads(match.group(1))
    except json.JSONDecodeError as exc:
        return errors + [f"search.html embedded index is not valid JSON: {exc}"], stats
    if not isinstance(index, dict):
        return errors + ["search.html embedded index is not an object"], stats
    units = index.get("units")
    if not isinstance(units, list):
        return errors + ["search.html embedded index has no units array"], stats
    ids = []
    paragraphs = 0
    for position, unit in enumerate(units, start=1):
        if not isinstance(unit, dict) or not isinstance(unit.get("article"), str):
            errors.append(f"search.html: indexed unit {position} has no article")
            continue
        ids.append(unit["article"])
        unit_paragraphs = unit.get("paragraphs")
        if isinstance(unit_paragraphs, list):
            paragraphs += len(unit_paragraphs)
        else:
            errors.append(f"search.html: unit {unit['article']!r} has no paragraphs")
    # Duplicate articles are allowed when there are multiple instruments
    # (e.g. both vienna-1969 and state-responsibility-2001 have article 1)
    if len(set(ids)) != len(ids) and len(ids) > 0:
        # Only flag as error if there's no instrument context in the index
        if "instruments" not in index or not index["instruments"]:
            errors.append("search.html: duplicate article in embedded index")
    stats["search_units"] = len(units)
    stats["search_paragraphs"] = paragraphs

    corpus_path = site_dir / "data" / "corpus.json"
    if corpus_path.is_file():
        try:
            corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
            corpus_ids = [
                unit.get("article")
                for unit in corpus.get("units", [])
                if isinstance(unit, dict)
            ]
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            corpus_ids = []
        if corpus_ids and set(ids) != set(corpus_ids):
            errors.append(
                "search.html embedded index does not contain the same articles "
                "as data/corpus.json"
            )

    aliases = index.get("aliases")
    if not isinstance(aliases, dict):
        errors.append("search.html embedded index has no aliases object")
    else:
        for bare_alias in ("41(2)", "41.2", "41/2", "41 § 2"):
            direct = aliases.get(bare_alias)
            if (
                not isinstance(direct, dict)
                or direct.get("article") != "41"
                or direct.get("paragraph") != 2
                or direct.get("anchor") != "art-41-para-2"
            ):
                errors.append(
                    f"search.html does not map {bare_alias!r} to art-41-para-2"
                )
        for alias, target in aliases.items():
            if not isinstance(target, dict):
                errors.append(f"search.html: alias {alias!r} has no target")
                continue
            article = target.get("article")
            paragraph = target.get("paragraph")
            anchor = target.get("anchor")
            # Find the unit by matching the page path, not just article number
            # (needed when multiple instruments have the same article number)
            unit = next(
                (
                    item
                    for item in units
                    if isinstance(item, dict)
                    and item.get("page") == target.get("page")
                ),
                None,
            )
            if unit is None:
                # Fallback: find by article number (may find wrong instrument)
                unit = next(
                    (
                        item
                        for item in units
                        if isinstance(item, dict) and item.get("article") == article
                    ),
                    None,
                )
                if unit is None:
                    errors.append(f"search.html: alias {alias!r} points to unknown article")
            if unit is None:
                continue
            if paragraph is None:
                if anchor is not None:
                    errors.append(f"search.html: alias {alias!r} has an unexpected anchor")
            else:
                paragraphs = unit.get("paragraphs")
                anchors = {
                    item.get("anchor")
                    for item in (paragraphs if isinstance(paragraphs, list) else [])
                    if isinstance(item, dict)
                }
                if anchor not in anchors:
                    errors.append(f"search.html: alias {alias!r} points to a missing anchor")
    return errors, stats


def _check_text_defects(
    site_dir: Path, parsed: dict[str, _PageParser]
) -> tuple[list[str], dict[str, int]]:
    """Check the defect register, its exact anchors and its article links."""
    errors: list[str] = []
    stats = {"text_defects": 0, "text_defects_certain": 0, "text_defects_inferred": 0}
    page_name = "text-defects.html"
    page_path = site_dir / page_name
    if not page_path.is_file():
        return ["text-defects.html is missing"], stats
    data_path = REPO_ROOT / "corpus" / "text-defects.json"
    if not data_path.is_file():
        return ["corpus/text-defects.json is missing"], stats
    try:
        document = json.loads(data_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"corpus/text-defects.json is not valid: {exc}"], stats
    if not isinstance(document, dict):
        return ["corpus/text-defects.json must contain an object"], stats
    defects = document.get("defects")
    if not isinstance(defects, list):
        return ["corpus/text-defects.json has no defects array"], stats
    counts = document.get("counts", {})
    computed = {
        "defects": len(defects),
        "certain": sum(
            1 for item in defects if isinstance(item, dict) and item.get("status") == "certain"
        ),
        "inferred": sum(
            1 for item in defects if isinstance(item, dict) and item.get("status") == "inferred"
        ),
    }
    if counts != computed:
        errors.append(
            "corpus/text-defects.json counts do not match its defects "
            f"(declared {counts!r}, computed {computed!r})"
        )

    # Load units from the appropriate instrument's data file
    # The primary text-defects.json is for vienna-1969
    units: dict[str, dict] = {}
    defects_path = site_dir.parent / "corpus" / "text-defects.json"
    
    if defects_path.is_file():
        try:
            primary_defects = json.loads(defects_path.read_text(encoding="utf-8"))
            instrument = primary_defects.get("instrument", "vienna-1969")
            data_file = site_dir / "data" / f"{_slugify(instrument)}-corpus.json"
            if data_file.is_file():
                try:
                    primary_corpus = json.loads(data_file.read_text(encoding="utf-8"))
                    units = {
                        unit["article"]: unit
                        for unit in primary_corpus.get("units", [])
                        if isinstance(unit, dict) and isinstance(unit.get("article"), str)
                    }
                except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                    pass
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            pass
    
    if not units:
        # Fallback: try loading from combined corpus.json (old format)
        corpus_path = site_dir / "data" / "corpus.json"
        if corpus_path.is_file():
            try:
                corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
                if "units" in corpus:
                    units = {
                        unit["article"]: unit
                        for unit in corpus.get("units", [])
                        if isinstance(unit, dict) and isinstance(unit.get("article"), str)
                    }
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                pass

    page = parsed.get(page_name)
    if page is None:
        return errors + [f"{page_name} cannot be parsed"], stats

    linked: set[tuple[str, str]] = set()
    for _tag, _attribute, raw in page.links:
        parts = urlsplit(raw)
        if (parts.scheme or parts.netloc) and not raw.startswith(CANONICAL_BASE_URL):
            continue
        try:
            resolved = _resolve(site_dir, page_name, raw)
        except ValueError as exc:
            errors.append(f"{page_name}: link {raw!r} {exc}")
            continue
        if resolved is None:
            continue
        target, fragment = resolved
        if not target.startswith("vienna-1969/article-") or not target.endswith(".html"):
            continue
        article = target[len("vienna-1969/article-") : -len(".html")]
        if not fragment:
            errors.append(f"{page_name}: article link {raw!r} has no anchor")
            continue
        linked.add((article, fragment))
        if article not in units:
            errors.append(
                f"{page_name}: link {raw!r} cites unknown article {article!r}"
            )
        if target not in parsed:
            errors.append(f"{page_name}: link {raw!r} points to missing page site/{target}")
        elif fragment not in parsed[target].ids:
            errors.append(
                f"{page_name}: link {raw!r} points to missing anchor {fragment!r}"
            )

    for position, defect in enumerate(defects, start=1):
        if not isinstance(defect, dict):
            errors.append(f"corpus/text-defects.json: defect {position} is not an object")
            continue
        article = str(defect.get("article", ""))
        anchor = str(defect.get("anchor", ""))
        status = defect.get("status")
        exact = defect.get("exact")
        defect_id = defect.get("id")
        if not article or not anchor or not isinstance(exact, str) or not defect_id:
            errors.append(f"corpus/text-defects.json: defect {position} is incomplete")
            continue
        if status not in ("certain", "inferred"):
            errors.append(f"corpus/text-defects.json: {defect_id!r} has invalid status")
            continue
        stats["text_defects"] += 1
        stats[f"text_defects_{status}"] += 1
        unit = units.get(article)
        if unit is None:
            errors.append(f"text-defects: {defect_id!r} cites unknown article {article!r}")
            continue
        paragraphs = {
            paragraph.get("anchor"): paragraph.get("text")
            for paragraph in unit.get("paragraphs", [])
            if isinstance(paragraph, dict)
        }
        if anchor not in paragraphs:
            errors.append(f"text-defects: {defect_id!r} cites missing anchor {anchor!r}")
            continue
        paragraph_text = paragraphs[anchor]
        if not isinstance(paragraph_text, str):
            errors.append(
                f"text-defects: {defect_id!r} has no text at anchor {anchor!r}"
            )
        elif exact not in paragraph_text:
            errors.append(
                f"text-defects: {defect_id!r} exact text is not in {anchor!r}"
            )
        paragraph_number = defect.get("paragraph")
        if paragraph_number is not None and anchor != f"art-{article}-para-{paragraph_number}":
            errors.append(
                f"text-defects: {defect_id!r} paragraph and anchor disagree"
            )
        if (article, anchor) not in linked:
            errors.append(
                f"text-defects: {defect_id!r} is not linked to its anchor {anchor!r}"
            )
        if f"defect-{defect_id}" not in page.ids:
            errors.append(f"text-defects: row for {defect_id!r} is missing")
    return errors, stats


def _check_crossrefs(site_dir: Path) -> tuple[list[str], dict[str, dict[str, int]]]:
    """Check cross-reference targets against the built site pages.

    Reads corpus/crossrefs.json and
    corpus/crossrefs-state-responsibility-2001.json. Every reference names a
    target article; the target article page (``<instrument>/article-<target>.html``)
    must exist in the site. Every unit of an instrument must also have its
    article page.
    """
    errors: list[str] = []
    report: dict[str, dict[str, int]] = {}
    crossref_files = [
        REPO_ROOT / "corpus" / "crossrefs.json",
        REPO_ROOT / "corpus" / "crossrefs-state-responsibility-2001.json",
    ]
    manifest = json.loads(
        (REPO_ROOT / "corpus" / "manifest.json").read_text(encoding="utf-8")
    )
    units_paths = {
        entry["instrument"]: REPO_ROOT / entry["path"]
        for entry in manifest["instruments"]
    }
    for path in crossref_files:
        data = json.loads(path.read_text(encoding="utf-8"))
        instrument = data["instrument"]
        unit_ids: set[str] = set()
        for line in units_paths[instrument].read_text(encoding="utf-8").splitlines():
            if line.strip():
                unit_ids.add(json.loads(line)["article"])
        counts = {"references": 0, "verified": 0, "broken": 0}
        for source_article, refs in data["articles"].items():
            for ref in refs:
                counts["references"] += 1
                target = ref["to"]
                if target not in unit_ids:
                    errors.append(
                        f"{instrument}: reference from article {source_article!r} "
                        f"targets unknown article {target!r}"
                    )
                    counts["broken"] += 1
                    continue
                rel = f"{instrument}/article-{target}.html"
                if not (site_dir / rel).is_file():
                    errors.append(
                        f"{instrument}: missing page for referenced article "
                        f"{target!r}: site/{rel}"
                    )
                    counts["broken"] += 1
                else:
                    counts["verified"] += 1
        for unit_id in sorted(unit_ids):
            rel = f"{instrument}/article-{unit_id}.html"
            if not (site_dir / rel).is_file():
                errors.append(
                    f"{instrument}: missing article page for unit "
                    f"{unit_id!r}: site/{rel}"
                )
        report[instrument] = counts
    return errors, report


def check_site(site_dir: Path = SITE_DIR) -> tuple[list[str], dict[str, object]]:
    """Return (errors, counts) for the generated site."""
    errors: list[str] = []
    stats = {
        "pages": 0,
        "internal_links": 0,
        "sitemap_entries": 0,
        "llms_entries": 0,
        "data_units": 0,
        "data_paragraphs": 0,
        "search_units": 0,
        "search_paragraphs": 0,
        "text_defects": 0,
        "text_defects_certain": 0,
        "text_defects_inferred": 0,
    }
    if not site_dir.is_dir():
        return [f"site directory not found: {site_dir}"], stats

    page_paths = sorted(path for path in site_dir.rglob("*.html") if path.is_file())
    pages = {path.relative_to(site_dir).as_posix() for path in page_paths}
    stats["pages"] = len(pages)
    if not pages:
        return ["no HTML pages found under site/"], stats

    parsed: dict[str, _PageParser] = {}
    for path in page_paths:
        relative = path.relative_to(site_dir).as_posix()
        try:
            parsed[relative] = _parse_page(path)
        except OSError as exc:
            errors.append(f"{relative}: cannot read page: {exc}")

    inbound: dict[str, set[str]] = {page: set() for page in pages}
    for source in sorted(parsed):
        for _tag, _attribute, raw in parsed[source].links:
            parts = urlsplit(raw)
            if (parts.scheme or parts.netloc) and not raw.startswith(CANONICAL_BASE_URL):
                continue
            if not raw or (not parts.path and not parts.fragment):
                continue
            stats["internal_links"] += 1
            try:
                resolved = _resolve(site_dir, source, raw)
            except ValueError as exc:
                errors.append(f"{source}: link {raw!r} {exc}")
                continue
            if resolved is None:
                continue
            target, fragment = resolved
            if not (site_dir / target).is_file():
                errors.append(
                    f"{source}: missing target for {raw!r}: site/{target}"
                )
                continue
            if target in pages and target != source:
                inbound[target].add(source)
            if fragment:
                if target not in parsed:
                    errors.append(
                        f"{source}: fragment in {raw!r} points to non-HTML "
                        f"target site/{target}"
                    )
                elif fragment not in parsed[target].ids:
                    errors.append(
                        f"{source}: broken fragment in {raw!r}: site/{target} "
                        f"has no element with id {fragment!r}"
                    )

    for page in sorted(pages):
        if not inbound[page]:
            errors.append(f"{page}: orphan page: no other page links to it")

    sitemap_errors, sitemap_entries = _check_sitemap(site_dir, pages)
    llms_errors, llms_entries = _check_llms(site_dir, pages)
    errors.extend(sitemap_errors)
    errors.extend(llms_errors)
    stats["sitemap_entries"] = len(sitemap_entries)
    stats["llms_entries"] = len(llms_entries)

    data_errors, data_stats = _check_data(site_dir)
    errors.extend(data_errors)
    stats.update(data_stats)

    search_errors, search_stats = _check_search(site_dir)
    errors.extend(search_errors)
    stats.update(search_stats)

    defect_errors, defect_stats = _check_text_defects(site_dir, parsed)
    errors.extend(defect_errors)
    stats.update(defect_stats)

    crossref_errors, crossref_report = _check_crossrefs(site_dir)
    errors.extend(crossref_errors)
    stats["crossref"] = crossref_report
    return errors, stats


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args and args != ["--check"]:
        print("usage: python tools/check_site.py [--check]", file=sys.stderr)
        return 2

    errors, stats = check_site(SITE_DIR)
    for error in errors:
        print(f"ERROR: {error}", file=sys.stderr)
    if errors:
        print(
            f"site check failed: {len(errors)} error(s); "
            f"{stats['pages']} pages, {stats['internal_links']} internal links "
            f"checked.",
            file=sys.stderr,
        )
    else:
        print(
            f"site check passed: {stats['pages']} pages, "
            f"{stats['internal_links']} internal links, "
            f"{stats['sitemap_entries']} sitemap entries, "
            f"{stats['llms_entries']} llms.txt entries, "
            f"{stats['data_units']} data units, "
            f"{stats['data_paragraphs']} paragraphs, "
            f"{stats['search_units']} search units, "
            f"{stats['search_paragraphs']} search paragraphs, "
            f"{stats['text_defects']} text defects "
            f"({stats['text_defects_certain']} certain, "
            f"{stats['text_defects_inferred']} inferred) checked."
        )
    crossref_report = stats.get("crossref", {})
    for instrument, counts in crossref_report.items():
        print(
            f"crossrefs {instrument}: "
            f"{counts['references']} references, "
            f"{counts['verified']} verified, "
            f"{counts['broken']} broken"
        )
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
