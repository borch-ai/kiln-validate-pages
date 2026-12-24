#!/usr/bin/env python3
"""Static site safety, accessibility, asset, and Sinope Press compliance checker."""

from __future__ import annotations

import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

EXPECTED_CNAME = "sinopepress.com"
SITE_ORIGIN = "https://sinopepress.com"
LIGHTHOUSE_SCRIPT = "https://lh.sinopepress.com/js/lighthouse.js"
WAITLIST_ENDPOINT = "https://lh.sinopepress.com/api/waitlist"
CONTACT_EMAIL = "hello@sinopepress.com"
MAX_IMAGE_BYTES = 3 * 1024 * 1024  # 3.0 MiB ceiling to block print-res assets

IMAGE_MAGIC = {
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".webp": (b"RIFF",),
}

VOID_ELEMENTS = frozenset({
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
})

PLACEHOLDER_PATTERNS = (
    re.compile(r"\blorem\s+ipsum\b", re.IGNORECASE),
    re.compile(r"\b(?:TODO|FIXME)\b"),
)


class PageInspector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.html_lang: str | None = None
        self.has_title = False
        self.in_title = False
        self.title_text = ""
        self.has_viewport = False
        self.meta_names: dict[str, str] = {}
        self.meta_props: dict[str, str] = {}
        self.imgs: list[dict[str, str]] = []
        self.links: list[dict[str, str]] = []
        self.scripts: list[dict[str, str]] = []
        self.forms: list[dict[str, str]] = []
        self.card_hrefs: list[str] = []
        self.ids: set[str] = set()
        self.unclosed_errors: list[str] = []
        self._stack: list[str] = []
        self._in_script_or_style = False
        self.visible_text_chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        t = tag.lower()
        if "id" in attr_map and attr_map["id"]:
            self.ids.add(attr_map["id"])

        if t == "html":
            self.html_lang = attr_map.get("lang", "").strip() or None
        elif t == "title":
            self.has_title = True
            self.in_title = True
        elif t == "meta":
            name = attr_map.get("name", "").lower()
            prop = attr_map.get("property", "").lower()
            content = attr_map.get("content", "").strip()
            if name == "viewport" and content:
                self.has_viewport = True
            if name:
                self.meta_names[name] = content
            if prop:
                self.meta_props[prop] = content
        elif t == "img":
            self.imgs.append(attr_map)
        elif t in ("a", "link"):
            self.links.append({"tag": t, **attr_map})
            if t == "a" and "card" in attr_map.get("class", "").split():
                href = attr_map.get("href", "").strip()
                if href:
                    self.card_hrefs.append(href)
        elif t == "script":
            self.scripts.append(attr_map)
            self._in_script_or_style = True
        elif t == "style":
            self._in_script_or_style = True
        elif t == "form":
            self.forms.append(attr_map)

        if t not in VOID_ELEMENTS:
            self._stack.append(t)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "title":
            self.in_title = False
        if t in ("script", "style"):
            self._in_script_or_style = False
        if t in VOID_ELEMENTS:
            return
        if not self._stack:
            self.unclosed_errors.append(f"unexpected closing </{t}>")
            return
        if self._stack[-1] == t:
            self._stack.pop()
            return
        if t in self._stack:
            while self._stack and self._stack[-1] != t:
                popped = self._stack.pop()
                self.unclosed_errors.append(f"unclosed <{popped}> before </{t}>")
            if self._stack:
                self._stack.pop()
        else:
            self.unclosed_errors.append(f"mismatched closing </{t}>")

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_text += data
        if not self._in_script_or_style:
            self.visible_text_chunks.append(data)

    def finalize(self) -> None:
        for leftover in reversed(self._stack):
            self.unclosed_errors.append(f"unclosed <{leftover}>")


def resolve_local_ref(root: Path, page_path: Path, raw_ref: str) -> Path | None:
    ref = raw_ref.strip()
    if not ref or ref.startswith(("#", "mailto:", "tel:", "javascript:", "data:")):
        return None
    parsed = urlparse(ref)
    if parsed.scheme in ("http", "https"):
        return None
    rel_path = parsed.path
    if not rel_path:
        return None
    if rel_path.startswith("/"):
        candidate = (root / rel_path.lstrip("/")).resolve()
    else:
        candidate = (page_path.parent / rel_path).resolve()
    if candidate.is_dir():
        candidate = candidate / "index.html"
    return candidate


def check_images(root: Path) -> list[str]:
    errors: list[str] = []
    for path in sorted(root.rglob("*")):
        if ".git" in path.parts or not path.is_file():
            continue
        ext = path.suffix.lower()
        if ext not in IMAGE_MAGIC:
            continue
        rel = path.relative_to(root)
        size = path.stat().st_size
        if size == 0:
            errors.append(f"{rel}: empty image file")
            continue
        if size > MAX_IMAGE_BYTES:
            mb = size / (1024 * 1024)
            errors.append(f"{rel}: {mb:.2f} MiB exceeds 3.00 MiB web image budget")
        with path.open("rb") as f:
            header = f.read(12)
        valid_prefixes = IMAGE_MAGIC[ext]
        if not any(header.startswith(prefix) for prefix in valid_prefixes):
            errors.append(f"{rel}: file bytes do not match {ext} magic header")
    return errors


def check_page(root: Path, page_path: Path, is_catalog_page: bool, is_edition_page: bool) -> tuple[PageInspector, list[str]]:
    errors: list[str] = []
    rel = page_path.relative_to(root)
    raw = page_path.read_text(encoding="utf-8")

    inspector = PageInspector()
    inspector.feed(raw)
    inspector.close()
    inspector.finalize()

    for err in inspector.unclosed_errors:
        errors.append(f"{rel}: HTML structure error: {err}")

    if not inspector.has_title or not inspector.title_text.strip():
        errors.append(f"{rel}: missing or empty <title>")
    if not inspector.has_viewport:
        errors.append(f"{rel}: missing <meta name=\"viewport\">")

    root_resolved = root.resolve()

    # Check every <img> for non-empty alt and existing local file
    for img in inspector.imgs:
        src = img.get("src", "").strip()
        if src and not img.get("alt", "").strip() and img.get("aria-hidden", "").lower() != "true":
            errors.append(f"{rel}: <img> missing descriptive alt text (src={src!r})")
        if src:
            if src.startswith("http://"):
                errors.append(f"{rel}: insecure http:// image src {src!r}")
            target = resolve_local_ref(root, page_path, src)
            if target is not None:
                if not target.is_relative_to(root_resolved) or not target.exists():
                    errors.append(f"{rel}: broken local image src {src!r}")

    # Check every <a> / <link> for local target existence and no mixed-content http://
    for link in inspector.links:
        href = link.get("href", "").strip()
        if not href:
            continue
        if href.startswith("http://"):
            errors.append(f"{rel}: insecure http:// href {href!r}")
        target = resolve_local_ref(root, page_path, href)
        if target is not None:
            if not target.is_relative_to(root_resolved) or not target.exists():
                errors.append(f"{rel}: broken local link href {href!r}")

    # Check scripts for insecure http://
    for sc in inspector.scripts:
        src = sc.get("src", "").strip()
        if src.startswith("http://"):
            errors.append(f"{rel}: insecure http:// script src {src!r}")

    # Strict Sinope Press storefront checks for homepage + active catalog edition pages
    if is_catalog_page or is_edition_page:
        if not inspector.html_lang:
            errors.append(f"{rel}: <html> missing lang attribute")
        if not inspector.meta_names.get("description"):
            errors.append(f"{rel}: missing <meta name=\"description\">")
        for prop in ("og:title", "og:description", "og:image"):
            if not inspector.meta_props.get(prop):
                errors.append(f"{rel}: missing <meta property=\"{prop}\">")
        og_img = inspector.meta_props.get("og:image", "")
        if og_img.startswith(SITE_ORIGIN + "/"):
            og_rel = og_img[len(SITE_ORIGIN) + 1:]
            if not (root / og_rel).is_file():
                errors.append(f"{rel}: og:image points to missing repo asset {og_rel!r}")

        has_lh = any(
            s.get("src", "").strip() == LIGHTHOUSE_SCRIPT
            and s.get("data-domain", "").strip() == EXPECTED_CNAME
            for s in inspector.scripts
        )
        if not has_lh:
            errors.append(f"{rel}: missing Lighthouse analytics script ({LIGHTHOUSE_SCRIPT} with data-domain={EXPECTED_CNAME})")

        if "privacy" not in inspector.ids:
            errors.append(f"{rel}: missing Privacy Policy disclosure (id=\"privacy\")")
        if CONTACT_EMAIL not in raw:
            errors.append(f"{rel}: missing contact email {CONTACT_EMAIL}")

        visible_text = " ".join(inspector.visible_text_chunks)
        for pat in PLACEHOLDER_PATTERNS:
            if pat.search(visible_text):
                errors.append(f"{rel}: visible placeholder text matched {pat.pattern!r}")

    if is_edition_page:
        has_waitlist = any(
            f.get("data-endpoint", "").strip() == WAITLIST_ENDPOINT
            and f.get("data-site-id", "").strip() == EXPECTED_CNAME
            and bool(f.get("data-book-id", "").strip())
            for f in inspector.forms
        )
        if not has_waitlist:
            errors.append(f"{rel}: missing waitlist form wired to {WAITLIST_ENDPOINT} with data-book-id")
        if "utm_source" not in raw:
            errors.append(f"{rel}: missing utm_source attribution capture for paid validation")

    return inspector, errors


def check_site(root: Path) -> list[str]:
    errors: list[str] = []

    cname = root / "CNAME"
    if not cname.is_file():
        errors.append("CNAME file is missing")
    elif cname.read_text(encoding="utf-8").strip() != EXPECTED_CNAME:
        errors.append(f"CNAME must be {EXPECTED_CNAME!r}, got {cname.read_text(encoding='utf-8').strip()!r}")

    if not (root / ".nojekyll").is_file():
        errors.append(".nojekyll file is missing")

    errors.extend(check_images(root))

    home = root / "index.html"
    edition_pages: set[Path] = set()
    if not home.is_file():
        errors.append("root index.html is missing")
    else:
        home_insp, home_errs = check_page(root, home, is_catalog_page=True, is_edition_page=False)
        errors.extend(home_errs)
        for href in home_insp.card_hrefs:
            target = resolve_local_ref(root, home, href)
            if target is not None and target.is_file():
                edition_pages.add(target.resolve())

    for html_path in sorted(root.rglob("*.html")):
        if ".git" in html_path.parts or html_path.resolve() == home.resolve():
            continue
        is_edition = html_path.resolve() in edition_pages
        _, page_errs = check_page(root, html_path, is_catalog_page=False, is_edition_page=is_edition)
        errors.extend(page_errs)

    return errors


def main(argv: list[str]) -> int:
    root = Path(argv[1]).resolve() if len(argv) > 1 else Path(__file__).resolve().parent.parent
    errors = check_site(root)
    if errors:
        print(f"Site validation failed with {len(errors)} error(s):", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print(f"Site validation passed cleanly for {root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
