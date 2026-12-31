"""Check the rendered mdBook and its local links before publishing to Pages."""

import posixpath
import re
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from unicodedata import normalize
from urllib.parse import unquote, urlsplit

from knowledge import SEARCH, search_data
from lacan import read_lacan
from parallel import PARAGRAPH_ID, source_ids


def nfc(value):
    return normalize("NFC", value)


def check_url(tag, name, value):
    # HTMLParser already decodes character references. Reject ambiguous inputs
    # before browsers can normalize backslashes, tabs and newlines.
    value = value.strip()
    if "\\" in value or re.search(r"[\x00-\x1f\x7f]", value) or value.startswith("//"):
        raise ValueError(f"Ambiguous URL in {tag}[{name}]")
    url = urlsplit(value)
    if tag == "base":
        if not re.fullmatch(r"/[\w./-]*", value):
            raise ValueError("Expected a local mdBook base path")
    elif url.scheme or url.netloc:
        if tag == "a" and name == "href" and (
            (url.scheme == "https" and url.hostname and not url.username)
            or (url.scheme == "mailto" and not url.netloc)
        ):
            return
        raise ValueError(f"Unexpected external resource or URL scheme in {tag}[{name}]")


class Page(HTMLParser):
    def __init__(self, path, seminars=None):
        super().__init__()
        self.ids = Counter()
        self.links = []
        self.images = Counter()
        self.seminars = seminars if path.name != "print.html" else None
        self.section = None
        self.expected_seminars = Counter()
        self.seminar_links = Counter()
        html = path.read_text(encoding="utf-8")
        try:
            self.feed(html)
            self.close()
        except ValueError as error:
            raise ValueError(f"{path}: {error}") from error
        if path == Path("book") / SEARCH:
            # The search page routes #title and creates passage links in JS.
            data = search_data(html)
            if not data.get("online"):
                raise ValueError("Expected reading edition search data")
            for card in data["cards"]:
                self.ids[nfc(card["title"])] += 1
                self.links.append(card["href"])
            for source in data["sources"].values():
                self.links.extend(source[k] for k in ("path", "zhPath") if source.get(k))

    def handle_starttag(self, tag, attrs):
        if tag == "section":
            self.section = dict(attrs).get("id")
        for name, value in attrs:
            if name.startswith("on") or name == "srcdoc":
                raise ValueError(f"Unexpected inline handler or embedded document in {tag}[{name}]")
            if name in ("href", "src", "xlink:href", "action", "formaction", "poster"):
                check_url(tag, name, value or "")
            if not value:
                continue
            if name == "id":
                self.ids[nfc(value)] += 1
                # Both the main ID and inline anchors of continued notes count.
                if self.seminars:
                    for ref in self.seminars.get(value, ()):
                        self.expected_seminars[self.section, ref.href] += 1
            if tag == "a" and name == "href" and value.startswith("/seminars/"):
                self.seminar_links[self.section, value] += 1
                continue
            # mdBook's 404 page has a deployment-specific <base href>.
            if name in ("href", "src") and tag != "base":
                self.links.append(value)
            if tag == "img" and name == "src":
                self.images[nfc(unquote(value))] += 1

    def handle_endtag(self, tag):
        if tag == "section":
            self.section = None


def check_paragraphs(path, source, page):
    # Compare with the unrendered manuscript independently of the paired
    # Markdown. Both languages share section IDs, but only the primary side
    # owns the unprefixed continuation and historical alias destinations.
    expected = Counter(source_ids(source))
    actual = {key for key in page.ids if re.fullmatch(PARAGRAPH_ID, key)}
    for key in expected.keys() | actual:
        if expected[key] != 1 or page.ids[key] != 1:
            yield f"{path}: missing, duplicate or unexpected paragraph #{key}"


def check_sources(pages):
    for path in Path("build").rglob("*.md"):
        if path == Path("build/SUMMARY.md"):
            continue
        target = path.relative_to("build").with_suffix(".html")
        if path.name == "README.md":
            target = target.with_name("index.html")
        page = pages.get(nfc(target.as_posix()))
        if page is None:
            yield f"{path}: missing {target}"
            continue

        # Ignore code examples of paragraph markup in CONTRIBUTING.md.
        source = path.read_text(encoding="utf-8")
        if '<div class="parallel-text">' in source:
            manuscript = path.relative_to("build")
            yield from check_paragraphs(manuscript, manuscript.read_text(encoding="utf-8"), page)
        source = re.sub(r"```.*?```|`[^`\n]*`", "", source, flags=re.S)
        for anchor in re.findall(r'<(?:a|section) id="([^"]+)"', source):
            if page.ids[nfc(anchor)] != 1:
                yield f"{path}: missing or duplicate anchor #{anchor}"
        sources = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", source)
        images = Counter(nfc(unquote(src)) for src in sources)
        for src in images - page.images:
            yield f"{path}: missing image {src}"


def check_links(pages, files):
    for path, page in pages.items():
        # The sibling book has a separate build. Only accept the exact URLs
        # from its index, in the sections of the paragraphs that it cites.
        for section, link in page.expected_seminars - page.seminar_links:
            yield f"{path}#{section}: missing seminar link {link}"
        for section, link in page.seminar_links - page.expected_seminars:
            yield f"{path}#{section}: unexpected seminar link {link}"
        for link in page.links:
            # Include links from knowledge-base JSON, too.
            check_url("a", "href", link)
            url = urlsplit(link)
            if url.scheme or url.netloc:
                continue
            target = path
            if url.path:
                dest = nfc(unquote(url.path))
                if dest.endswith("/"):
                    dest += "index.html"
                target = posixpath.normpath(posixpath.join(posixpath.dirname(path), dest))
            anchor = nfc(unquote(url.fragment))
            if target not in files:
                yield f"{path}: broken link {link}"
            elif anchor and target in pages and anchor not in pages[target].ids:
                yield f"{path}: missing anchor {link}"


def main():
    root = Path("book")
    files = {nfc(p.relative_to(root).as_posix()): p for p in root.rglob("*") if p.is_file()}
    seminars = read_lacan()
    pages = {key: Page(path, seminars) for key, path in files.items() if path.suffix == ".html"}
    if not Path("build/SUMMARY.md").is_file() or "index.html" not in pages:
        raise SystemExit("Missing build/SUMMARY.md or book/index.html")
    errors = list(check_sources(pages)) + list(check_links(pages, files))
    # Print both languages once per work. Check against the actual corpus rather
    # than a frozen paragraph count, including continuations of original notes.
    printed = pages["print.html"].ids
    for path, page in pages.items():
        if "/translation/" not in path:
            continue
        for anchor in page.ids:
            if re.fullmatch(r"(?:freud|gw)-[\w-]+-\d{4}", anchor) and printed[anchor] != 1:
                errors.append(f"print.html: missing or duplicate #{anchor}")
    if errors:
        print(*errors[:30], sep="\n")
        raise SystemExit(f"Found {len(errors)} errors in the rendered book")
    count = sum(len(p.links) + sum(p.seminar_links.values()) for p in pages.values())
    print(f"Checked {len(pages)} HTML pages and {count} references")


if __name__ == "__main__":
    main()
