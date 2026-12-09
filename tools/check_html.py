#!/usr/bin/env python3
"""Check that every generated HTML page is well-formed.

Checks:
- balanced and properly nested tags;
- every internal link resolves to an existing file;
- every external (http/https) link has a scheme and a domain;
- every fragment target (#id or file#id) exists in the receiving page;
- every CSS class used in the markup is defined in the stylesheet.

Verdicts:
  valida                - all checks pass;
  tag-sbilanciato       - unbalanced or wrongly nested tag (line reported);
  link-rotto            - internal link target missing (address reported);
  ancora-mancante       - fragment identifier missing (id reported);
  classe-mancante       - CSS class used but not defined (name reported);
  link-esterno-malformato - external link without scheme/domain (address reported).

Usage: python tools/check_html.py [--check] [repo_root]
"""
import argparse
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []  # list of (tag, line)
        self.tag_errors = []  # list of (line, detail)
        self.ids = set()
        self.links = []  # list of (attr_value, line)
        self.classes = set()

    def handle_starttag(self, tag, attrs):
        line = self.getpos()[0]
        for name, value in attrs:
            if name == "id" and value:
                self.ids.add(value)
            if name == "class" and value:
                self.classes.update(value.split())
            if name in ("href", "src") and value:
                self.links.append((value, line))
        if tag not in VOID_TAGS:
            self.stack.append((tag, line))

    def handle_startendtag(self, tag, attrs):
        # Self-closing tag: do not push.
        line = self.getpos()[0]
        for name, value in attrs:
            if name == "id" and value:
                self.ids.add(value)
            if name == "class" and value:
                self.classes.update(value.split())
            if name in ("href", "src") and value:
                self.links.append((value, line))

    def handle_endtag(self, tag):
        line = self.getpos()[0]
        if tag in VOID_TAGS:
            return
        # Pop until matching tag.
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                # Any tags in between are unclosed (improper nesting).
                if i != len(self.stack) - 1:
                    self.tag_errors.append((line, f"improperly nested <{tag}>"))
                del self.stack[i:]
                return
        self.tag_errors.append((line, f"unexpected closing </{tag}>"))


def _css_classes(css_text: str) -> set:
    # Collect class names from selectors: .name
    return set(re.findall(r"\.([A-Za-z_][\w-]*)", css_text))


def _ids_of(path: Path, cache: dict) -> set:
    if path in cache:
        return cache[path]
    if not path.is_file() or path.suffix.lower() != ".html":
        cache[path] = set()
        return cache[path]
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        cache[path] = set()
        return cache[path]
    collector = _Collector()
    try:
        collector.feed(text)
    except Exception:
        pass
    cache[path] = collector.ids
    return cache[path]


def check(root: Path) -> list[dict]:
    root = Path(root)
    site_dir = root / "site"
    results: list[dict] = []

    css_classes = set()
    for css_path in site_dir.rglob("*.css"):
        try:
            css_classes |= _css_classes(css_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError):
            pass

    id_cache: dict[Path, set] = {}

    html_files = sorted(site_dir.rglob("*.html"))
    for html_path in html_files:
        rel = html_path.relative_to(site_dir).as_posix()
        text = html_path.read_text(encoding="utf-8")
        collector = _Collector()
        try:
            collector.feed(text)
        except Exception as exc:
            collector.tag_errors.append((0, f"parse error: {exc}"))

        # Unclosed tags.
        defects = []
        for tag, line in collector.stack:
            defects.append(("tag-sbilanciato", line, f"unclosed <{tag}>"))
        for line, detail in collector.tag_errors:
            defects.append(("tag-sbilanciato", line, detail))

        # Links.
        for value, line in collector.links:
            parsed = urlparse(value)
            if value.startswith("#"):
                # same page anchor
                anchor = value[1:]
                if anchor and anchor not in collector.ids:
                    defects.append(("ancora-mancante", line, anchor))
                continue
            if parsed.scheme in ("http", "https"):
                if not parsed.netloc:
                    defects.append(("link-esterno-malformato", line, value))
                continue
            if parsed.scheme in ("mailto", "tel", "data", "javascript"):
                continue
            # Internal link.
            target = value.split("#", 1)[0].split("?", 1)[0]
            if not target:
                # fragment-only already handled
                continue
            target_path = (html_path.parent / target).resolve()
            try:
                target_path.relative_to(site_dir.resolve())
            except ValueError:
                defects.append(("link-rotto", line, value))
                continue
            if not target_path.is_file():
                defects.append(("link-rotto", line, value))
                continue
            # Fragment check.
            if "#" in value:
                anchor = value.split("#", 1)[1]
                if anchor:
                    ids = _ids_of(target_path, id_cache)
                    if anchor not in ids:
                        defects.append(("ancora-mancante", line, anchor))

        # CSS classes.
        for cls in sorted(collector.classes):
            if cls not in css_classes:
                defects.append(("classe-mancante", line if False else 0, cls))

        if not defects:
            results.append(
                {
                    "file": rel,
                    "verdict": "valida",
                    "detail": "",
                    "line": 0,
                    "value": "",
                }
            )
        else:
            for verdict, line, value in defects:
                results.append(
                    {
                        "file": rel,
                        "verdict": verdict,
                        "detail": value,
                        "line": line,
                        "value": value,
                    }
                )

    return results


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Check generated HTML pages.")
    parser.add_argument("root", nargs="?", help="repository root")
    parser.add_argument("--check", action="store_true", help="exit 1 on problems")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else REPO_ROOT
    results = check(root)

    counts = {
        "valida": 0,
        "tag-sbilanciato": 0,
        "link-rotto": 0,
        "ancora-mancante": 0,
        "classe-mancante": 0,
        "link-esterno-malformato": 0,
    }
    for r in results:
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1

    pages = len({r["file"] for r in results})
    # Count pages with at least one defect.
    bad_pages = {r["file"] for r in results if r["verdict"] != "valida"}

    for r in results:
        if r["verdict"] != "valida":
            suffix = ""
            if r["verdict"] == "tag-sbilanciato":
                suffix = f" (line {r['line']}: {r['value']})"
            elif r["verdict"] in ("link-rotto", "link-esterno-malformato"):
                suffix = f" ({r['value']})"
            elif r["verdict"] == "ancora-mancante":
                suffix = f" ({r['value']})"
            elif r["verdict"] == "classe-mancante":
                suffix = f" ({r['value']})"
            print(f"{r['verdict']}: {r['file']}{suffix}")

    print(
        f"html: pages={pages}, valida={counts['valida']}, "
        f"tag-sbilanciato={counts['tag-sbilanciato']}, "
        f"link-rotto={counts['link-rotto']}, "
        f"ancora-mancante={counts['ancora-mancante']}, "
        f"classe-mancante={counts['classe-mancante']}, "
        f"link-esterno-malformato={counts['link-esterno-malformato']}"
    )

    if args.check and (counts["tag-sbilanciato"] or counts["link-rotto"] or counts["ancora-mancante"] or counts["classe-mancante"] or counts["link-esterno-malformato"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
