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
- every sitemap and llms.txt entry points to an existing generated HTML page.

The page list is discovered from the files under `site/`, never from a
hand-written list. Exit status is 0 when the site is intact and 1 when any
check fails.
"""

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
        if relative not in pages:
            errors.append(
                f"sitemap.xml: entry {location!r} is not a generated HTML page"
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
        if relative not in pages:
            errors.append(
                f"llms.txt: entry {raw!r} is not a generated HTML page"
            )
            continue
        entries.add(relative)

    for page in sorted(pages):
        if page not in entries:
            errors.append(f"llms.txt: missing page {page}")
    return errors, entries


def check_site(site_dir: Path = SITE_DIR) -> tuple[list[str], dict[str, int]]:
    """Return (errors, counts) for the generated site."""
    errors: list[str] = []
    stats = {
        "pages": 0,
        "internal_links": 0,
        "sitemap_entries": 0,
        "llms_entries": 0,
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
        f"{stats['llms_entries']} llms.txt entries checked."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
