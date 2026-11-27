#!/usr/bin/env python3
"""Build public Markdown representations from the existing static HTML build."""

import argparse
import html as html_module
import json
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit
from posixpath import normpath


ORIGIN = "https://pamyatniki34.ru"
PAGE_PATH = re.compile(r"/(?:uslugi|stati|katalog|raboty|informaciya)/(?:[a-z0-9-]+/)?\Z")
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
EXCLUDED = {"form", "script", "style", "button", "nav", "aside", "dialog", "iframe", "svg", "canvas", "template", "noscript", "input", "textarea", "select", "option", "label", "fieldset", "legend"}
BLOCKS = {"main", "section", "article", "div", "figure", "figcaption", "p", "address", "header", "footer", "details", "summary", "dl", "dt", "dd"}
PRIVATE_PATHS = {"/privacy.html", "/consent.html", "/review-consent.html"}


@dataclass
class Node:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)


class Document(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=True)
        self.root = Node("document")
        self.stack = [self.root]
        self.line_offsets = [0]
        for line in source.splitlines(keepends=True):
            self.line_offsets.append(self.line_offsets[-1] + len(line))
        self.head_end = None
        self.markdown_links = []
        self.feed(source)
        self.close()

    def source_offset(self):
        line, column = self.getpos()
        return self.line_offsets[line - 1] + column

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict(attrs))
        self.stack[-1].children.append(node)
        if tag == "link" and any(parent.tag == "head" for parent in self.stack):
            if "alternate" in node.attrs.get("rel", "").lower().split() and node.attrs.get("type", "").lower() == "text/markdown":
                self.markdown_links.append((self.source_offset(), len(self.get_starttag_text())))
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag == "head":
            self.head_end = self.source_offset()
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index].tag == tag:
                del self.stack[index:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def nodes(node):
    if isinstance(node, Node):
        yield node
        for child in node.children:
            yield from nodes(child)


def hidden(node, *, tag_exclusion=True):
    attrs = node.attrs
    styles = re.sub(r"\s+", "", attrs.get("style", "")).lower()
    return ((tag_exclusion and node.tag in EXCLUDED) or "hidden" in attrs or attrs.get("aria-hidden", "").lower() == "true"
            or attrs.get("id") == "request" or "lead-section" in attrs.get("class", "").split()
            or bool({"hidden", "sr-only", "visually-hidden"} & set(attrs.get("class", "").split()))
            or "display:none" in styles or "visibility:hidden" in styles)


def safe_url(value, canonical, *, image=False):
    if not value or any(ord(char) < 32 for char in value):
        return None
    absolute = urljoin(canonical, value.strip())
    parts = urlsplit(absolute)
    if parts.scheme.lower() not in ({"http", "https"} if image else {"http", "https", "tel", "mailto"}):
        return None
    if parts.hostname and parts.hostname.lower() in {"pamyatniki34.ru", "www.pamyatniki34.ru"}:
        path = normpath(unquote(parts.path))
        if path in PRIVATE_PATHS or path == "/api" or path.startswith(("/api/", "/admin/")) or parts.fragment == "request":
            return None
    return absolute


def text_escape(value):
    return re.sub(r"([\\`*\[\]<>_])", r"\\\1", re.sub(r"\s+", " ", value))


def inline(value):
    return re.sub(r"\s+", " ", value).strip()


def render(node, canonical):
    if isinstance(node, str):
        return text_escape(node)
    if hidden(node):
        return ""
    tag = node.tag
    def content():
        parts = []
        previous = None
        for child in node.children:
            if isinstance(previous, Node) and isinstance(child, Node) and previous.tag == child.tag == "a":
                parts.append(" ")
            parts.append(render(child, canonical))
            previous = child
        return "".join(parts)
    if tag == "br":
        return "\n"
    if tag == "img":
        source = safe_url(node.attrs.get("src"), canonical, image=True)
        return f"![{text_escape(node.attrs.get('alt', ''))}](<{source}>)" if source else ""
    if tag == "a":
        label = inline(content())
        href = safe_url(node.attrs.get("href"), canonical)
        return f"[{label}](<{href}>)" if label and href else label
    if tag in {"strong", "b", "em", "i"}:
        marker = "**" if tag in {"strong", "b"} else "*"
        body = inline(content())
        return f"{marker}{body}{marker}" if body else ""
    if re.fullmatch(r"h[1-6]", tag):
        return f"\n\n{'#' * int(tag[1])} {inline(content())}\n\n"
    if tag in {"ul", "ol"}:
        try:
            start = int(node.attrs.get("start", 1))
        except ValueError:
            start = 1
        items = []
        for child in node.children:
            if not isinstance(child, Node) or child.tag != "li" or hidden(child):
                continue
            body = render(child, canonical).strip()
            if not body:
                continue
            prefix = f"{start}. " if tag == "ol" else "- "
            lines = body.splitlines()
            items.append(prefix + lines[0] + "".join("\n" + " " * len(prefix) + line for line in lines[1:]))
            start += 1
        return "\n\n" + "\n".join(items) + "\n\n" if items else ""
    if tag == "blockquote":
        return "\n\n" + "\n".join("> " + line for line in content().strip().splitlines()) + "\n\n"
    if tag == "hr":
        return "\n\n---\n\n"
    if tag in BLOCKS:
        body = content().strip()
        return "\n\n" + body + "\n\n" if body else ""
    if tag == "span":
        return " " + content() + " "
    return content()


def public_jsonld(node):
    if isinstance(node, str):
        return
    if hidden(node, tag_exclusion=False):
        return
    if node.tag == "script":
        if node.attrs.get("type", "").lower() == "application/ld+json":
            try:
                value = json.loads("".join(child for child in node.children if isinstance(child, str)))
            except json.JSONDecodeError:
                return
            if isinstance(value, (dict, list)):
                yield value
        return
    if hidden(node):
        return
    for child in node.children:
        yield from public_jsonld(child)


def markdown_from_html(source, canonical):
    document = Document(source)
    all_nodes = list(nodes(document.root))
    titles = [node for node in all_nodes if node.tag == "title"]
    descriptions = [node.attrs.get("content", "") for node in all_nodes if node.tag == "meta" and node.attrs.get("name", "").lower() == "description"]
    canonicals = [node.attrs.get("href") for node in all_nodes if node.tag == "link" and "canonical" in node.attrs.get("rel", "").lower().split()]
    mains = [node for node in all_nodes if node.tag == "main"]
    if len(titles) != 1 or len(descriptions) != 1 or canonicals != [canonical] or len(mains) != 1:
        raise ValueError(f"Expected one title, description, canonical and main for {canonical}")
    title = inline("".join(child for child in titles[0].children if isinstance(child, str)))
    body = re.sub(r"\n[ \t]*\n(?:[ \t]*\n)+", "\n\n", render(mains[0], canonical)).strip()
    if not body:
        raise ValueError(f"No public main content for {canonical}")
    metadata = {"title": title, "description": descriptions[0], "url": canonical, "content_signal": "search=yes, ai-input=yes, ai-train=yes"}
    images = [node.attrs.get("content") for node in all_nodes if node.tag == "meta" and node.attrs.get("property", "").lower() == "og:image"]
    if images and (image := safe_url(images[0], canonical, image=True)):
        metadata["image"] = image
    for value in public_jsonld(document.root):
        data = json.dumps(value, ensure_ascii=False, indent=2)
        fence = "`" * max(3, max((len(run) + 1 for run in re.findall(r"`+", data)), default=3))
        body += f"\n\n{fence}json\n{data}\n{fence}"
    frontmatter = "\n".join(f"{key}: {json.dumps(value, ensure_ascii=False)}" for key, value in metadata.items())
    return f"---\n{frontmatter}\n---\n\n{body}\n"


def with_markdown_alternate(source, canonical):
    document = Document(source)
    if document.head_end is None:
        raise ValueError("Missing closing head")
    prefix = source[:document.head_end]
    for offset, length in reversed(document.markdown_links):
        prefix = prefix[:offset] + prefix[offset + length:]
    target = html_module.escape(urljoin(canonical, "index.md"), quote=True)
    return prefix.rstrip() + f'\n<link rel="alternate" type="text/markdown" href="{target}"/>\n' + source[document.head_end:]


def published_paths(pages):
    paths = ["/"]
    for page in pages:
        if page.get("published") is not True:
            continue
        path = page.get("path", "")
        if not isinstance(path, str) or not PAGE_PATH.fullmatch(path):
            raise ValueError(f"Invalid published page path: {path!r}")
        if path in paths:
            raise ValueError(f"Duplicate published page path: {path}")
        paths.append(path)
    return tuple(paths)


def page_file(dist_root, path, filename):
    if path != "/" and not PAGE_PATH.fullmatch(path):
        raise ValueError(f"Invalid public path: {path!r}")
    if filename not in {"index.html", "index.md"}:
        raise ValueError("Unsupported representation")
    root = Path(dist_root).resolve()
    target = (root / path.lstrip("/") / filename).resolve()
    if not target.is_relative_to(root):
        raise ValueError("Page path escapes the build directory")
    return target


def build(dist_root=Path("dist"), pages=None):
    if pages is None:
        manifest = Path(__file__).resolve().parents[1] / "content" / "pages.json"
        pages = json.loads(manifest.read_text(encoding="utf-8"))
    plans = []
    for path in published_paths(pages):
        canonical = ORIGIN + path
        html_file = page_file(dist_root, path, "index.html")
        md_file = page_file(dist_root, path, "index.md")
        source = html_file.read_text(encoding="utf-8")
        plans.append((html_file, with_markdown_alternate(source, canonical), md_file, markdown_from_html(source, canonical)))
    for html_file, html, md_file, markdown in plans:
        md_file.write_text(markdown, encoding="utf-8")
        html_file.write_text(html, encoding="utf-8")
    return [str(md_file.relative_to(Path(dist_root).resolve())) for _, _, md_file, _ in plans]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dist_root", nargs="?", type=Path, default=Path("dist"))
    args = parser.parse_args()
    files = build(args.dist_root)
    print(json.dumps({"markdown_pages": len(files), "files": files}, ensure_ascii=False))


if __name__ == "__main__":
    main()
