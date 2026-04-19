import posixpath
import re
import urllib.parse
from dataclasses import dataclass
from html.parser import HTMLParser


TOKEN_RE = re.compile(r"[a-z0-9]+")
WS_RE = re.compile(r"\s+")


def normalize_url(candidate: str, base_url: str) -> str | None:
    if not candidate:
        return None
    raw = candidate.strip()
    low = raw.lower()
    if low.startswith(("javascript:", "mailto:", "tel:", "data:")):
        return None

    absolute = urllib.parse.urljoin(base_url, raw)
    absolute, _ = urllib.parse.urldefrag(absolute)
    parts = urllib.parse.urlsplit(absolute)
    scheme = parts.scheme.lower()
    if scheme not in ("http", "https"):
        return None
    host = (parts.hostname or "").lower()
    if not host:
        return None
    port = parts.port
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        netloc = host
    elif port:
        netloc = f"{host}:{port}"
    else:
        netloc = host
    path = parts.path or "/"
    path = posixpath.normpath(path)
    if not path.startswith("/"):
        path = "/" + path
    path = urllib.parse.quote(
        urllib.parse.unquote(path),
        safe="/:@-._~!$&'()*+,;=",
    )
    return urllib.parse.urlunsplit((scheme, netloc, path, parts.query, ""))


class PageHtmlParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.in_title = False
        self.ignore_depth = 0
        self.title_parts: list[str] = []
        self.text_parts: list[str] = []
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        attrs_dict = dict(attrs)
        if t in ("script", "style"):
            self.ignore_depth += 1
        elif t == "title":
            self.in_title = True
        elif t == "a":
            href = attrs_dict.get("href")
            if href:
                self.links.append(href)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style") and self.ignore_depth > 0:
            self.ignore_depth -= 1
        elif t == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.ignore_depth > 0:
            return
        s = data.strip()
        if not s:
            return
        if self.in_title:
            self.title_parts.append(s)
        else:
            self.text_parts.append(s)


@dataclass
class ParsedPage:
    title: str
    text: str
    links: list[str]


def decode_html(html: bytes) -> str:
    for encoding in ("utf-8", "latin-1"):
        try:
            return html.decode(encoding)
        except UnicodeDecodeError:
            continue
    return html.decode("utf-8", errors="ignore")


def parse_html(base_url: str, html: bytes) -> ParsedPage:
    text = decode_html(html)
    parser = PageHtmlParser()
    parser.feed(text)
    parser.close()

    normalized_links: list[str] = []
    seen: set[str] = set()
    for href in parser.links:
        u = normalize_url(href, base_url)
        if u and u not in seen:
            seen.add(u)
            normalized_links.append(u)

    title = WS_RE.sub(" ", " ".join(parser.title_parts)).strip()
    body = WS_RE.sub(" ", " ".join(parser.text_parts)).strip()
    return ParsedPage(title=title, text=body, links=normalized_links)


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(text.lower())

