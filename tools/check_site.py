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

from build_site import CANONICAL_BASE_URL  # noqa: E402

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
    """Check the generated corpus and index JSON files."""
    errors: list[str] = []
    stats = {"data_units": 0, "data_paragraphs": 0}
    data_dir = site_dir / "data"
    corpus_path = data_dir / "corpus.json"
    index_path = data_dir / "index.json"
    schema_path = data_dir / "schema.md"

    if not corpus_path.is_file():
        errors.append("data/corpus.json is missing")
    if not index_path.is_file():
        errors.append("data/index.json is missing")
    if not schema_path.is_file():
        errors.append("data/schema.md is missing")
    elif not schema_path.read_text(encoding="utf-8").strip():
        errors.append("data/schema.md is empty")

    documents: dict[str, dict] = {}
    for name, path in (("data/corpus.json", corpus_path), ("data/index.json", index_path)):
        if not path.is_file():
            continue
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            errors.append(f"{name} is not valid JSON: {exc}")
            continue
        if not isinstance(value, dict):
            errors.append(f"{name} must contain a JSON object")
            continue
        documents[name] = value

    if not documents:
        return errors, stats

    expected = None
    instrument = documents.get("data/corpus.json", {}).get("instrument")
    if isinstance(instrument, str):
        expected = _expected_units(instrument)
    if expected is None:
        errors.append("cannot determine the expected unit count from corpus/manifest.json")

    article_ids: dict[str, list[str]] = {}
    for name, document in documents.items():
        units = document.get("units")
        if not isinstance(units, list):
            errors.append(f"{name} has no units array")
            continue
        if expected is not None and len(units) != expected:
            errors.append(
                f"{name} has {len(units)} units, manifest declares {expected}"
            )
        ids: list[str] = []
        paragraphs = 0
        for position, unit in enumerate(units, start=1):
            if not isinstance(unit, dict):
                errors.append(f"{name}: unit {position} is not an object")
                continue
            article = unit.get("article")
            if not isinstance(article, str) or not article:
                errors.append(f"{name}: unit {position} has no article identifier")
                continue
            ids.append(article)
            unit_paragraphs = unit.get("paragraphs")
            if isinstance(unit_paragraphs, list):
                paragraphs += len(unit_paragraphs)
            elif name == "data/corpus.json":
                errors.append(f"{name}: unit {article!r} has no paragraphs array")
        if len(set(ids)) != len(ids):
            errors.append(f"{name} contains duplicate article identifiers")
        article_ids[name] = ids
        counts = document.get("counts", {})
        if isinstance(counts, dict):
            if counts.get("units") != len(units):
                errors.append(f"{name}: counts.units does not match the units array")
            if name == "data/corpus.json" and counts.get("paragraphs") != paragraphs:
                errors.append(
                    f"{name}: counts.paragraphs does not match the paragraphs arrays"
                )
        stats["data_units"] = max(stats["data_units"], len(units))
        if name == "data/corpus.json":
            stats["data_paragraphs"] = paragraphs

    if (
        "data/corpus.json" in article_ids
        and "data/index.json" in article_ids
        and article_ids["data/corpus.json"] != article_ids["data/index.json"]
    ):
        errors.append("data/index.json does not list the same articles as data/corpus.json")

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
    if len(set(ids)) != len(ids):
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
            elif paragraph is None:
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

    corpus_path = site_dir / "data" / "corpus.json"
    units: dict[str, dict] = {}
    if corpus_path.is_file():
        try:
            corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
            units = {
                unit["article"]: unit
                for unit in corpus.get("units", [])
                if isinstance(unit, dict) and isinstance(unit.get("article"), str)
            }
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            units = {}
    else:
        errors.append("data/corpus.json is missing; cannot check defect articles")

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


def check_site(site_dir: Path = SITE_DIR) -> tuple[list[str], dict[str, int]]:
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
        return 1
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
