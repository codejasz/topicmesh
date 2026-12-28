import re
from dataclasses import dataclass
from urllib.parse import urldefrag, urljoin, urlsplit

from selectolax.lexbor import LexborHTMLParser, LexborNode

from topicmesh.ingest.chunk import Section

_IGNORED = {"script", "style", "noscript", "template", "svg", "iframe", "select", "textarea"}
_NOT_CONTENT = {"nav", "footer", "aside", "form", "button", "dialog"}
_HEADINGS = {"h1": 1, "h2": 2, "h3": 3}
_INLINE = {
    "a", "abbr", "b", "bdi", "bdo", "cite", "code", "data", "del", "dfn", "em", "font", "i",
    "ins", "kbd", "label", "mark", "q", "s", "samp", "small", "span", "strong", "sub", "sup",
    "time", "u", "var", "wbr",
}  # fmt: skip


@dataclass
class PageLink:
    target_url: str
    anchor: str
    paragraph: str | None
    in_body: bool


@dataclass(frozen=True)
class ExtractedPage:
    title: str | None
    meta_description: str | None
    canonical: str | None
    meta_robots: str | None
    sections: list[Section]
    links: list[PageLink]

    @property
    def noindex(self) -> bool:
        return is_noindex(self.meta_robots)


def is_noindex(directives: str | None) -> bool:
    return bool(set(re.findall(r"[a-z]+", (directives or "").lower())) & {"noindex", "none"})


def same_site(left: str, right: str) -> bool:
    return _site_host(left) == _site_host(right)


def extract_page(html: str, url: str) -> ExtractedPage:
    tree = LexborHTMLParser(html)
    walker = _Walker(url, has_main=tree.css_first("main") is not None)
    if tree.body is not None:
        walker.walk(tree.body, in_content=not walker.has_main)
        walker.finish()
    title = tree.css_first("head title")
    canonical = _attribute(tree, 'link[rel="canonical" i]', "href")
    return ExtractedPage(
        title=(_squash(title.text()) or None) if title else None,
        meta_description=_attribute(tree, 'meta[name="description" i]', "content"),
        canonical=_resolve(url, canonical) if canonical else None,
        meta_robots=_attribute(tree, 'meta[name="robots" i]', "content"),
        sections=walker.sections,
        links=walker.links,
    )


class _Walker:
    def __init__(self, url: str, *, has_main: bool) -> None:
        self.has_main = has_main
        self.sections: list[Section] = []
        self.links: list[PageLink] = []
        self._url = url
        self._buffer: list[str] = []
        self._blocks: list[str] = []
        self._headings: list[tuple[int, str]] = []
        self._pending: list[PageLink] = []

    def walk(self, node: LexborNode, *, in_content: bool) -> None:
        previous_was_element = False
        for child in node.iter(include_text=True):
            if child.is_text_node:
                if in_content:
                    self._buffer.append(child.text_content or "")
                previous_was_element = False
                continue
            tag = child.tag
            if not child.is_element_node or tag is None or tag in _IGNORED:
                continue
            attributes = child.attributes
            hidden = "hidden" in attributes or attributes.get("aria-hidden") == "true"
            excluded = tag in _NOT_CONTENT or (tag == "header" and not self.has_main)
            content = (in_content or tag == "main") and not hidden and not excluded
            if tag == "a":
                self._add_link(child, content)
            if tag not in _INLINE:
                self._flush()
            elif previous_was_element and content:
                # Adjacent elements without whitespace are laid out apart, e.g. price labels.
                self._buffer.append(" ")
            self.walk(child, in_content=content)
            if content and tag in _HEADINGS:
                self._start_section(_HEADINGS[tag])
            elif tag not in _INLINE:
                self._flush()
            previous_was_element = True

    def finish(self) -> None:
        self._flush()
        self._close_section()

    def _add_link(self, node: LexborNode, in_body: bool) -> None:
        href = (node.attributes.get("href") or "").strip()
        target = _resolve(self._url, href) if href and not href.startswith("#") else None
        if target is None or not same_site(target, self._url):
            return
        link = PageLink(target, _squash(node.text(separator=" ")), None, in_body)
        self.links.append(link)
        if in_body:
            self._pending.append(link)

    def _take_buffer(self) -> str:
        text = _squash("".join(self._buffer))
        self._buffer.clear()
        if text:
            for link in self._pending:
                link.paragraph = text
            self._pending.clear()
        return text

    def _flush(self) -> None:
        if text := self._take_buffer():
            self._blocks.append(text)

    def _start_section(self, level: int) -> None:
        heading = self._take_buffer()
        if not heading:
            return
        self._close_section()
        self._headings = [h for h in self._headings if h[0] < level]
        self._headings.append((level, heading))

    def _close_section(self) -> None:
        if self._blocks:
            path = tuple(text for _, text in self._headings)
            self.sections.append(Section(path, "\n".join(self._blocks)))
            self._blocks = []


def _attribute(tree: LexborHTMLParser, selector: str, name: str) -> str | None:
    node = tree.css_first(selector)
    return ((node.attributes.get(name) or "").strip() or None) if node else None


def _resolve(base: str, href: str) -> str | None:
    try:
        url = urldefrag(urljoin(base, href)).url
        parts = urlsplit(url)
    except ValueError:
        return None
    return url if parts.scheme in ("http", "https") and parts.hostname else None


def _site_host(url: str) -> str:
    return urlsplit(url).netloc.lower().removeprefix("www.")


def _squash(text: str) -> str:
    return " ".join(text.split())
