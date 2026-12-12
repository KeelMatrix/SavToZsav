"""Read release prose from the CommonMark blocks selected by each check."""
import re
from html.parser import HTMLParser

from markdown_it import MarkdownIt
from markdown_it.common.html_blocks import block_names
from markdown_it.tree import SyntaxTreeNode


MARKDOWN = MarkdownIt("commonmark")


def parse_document(source):
    return SyntaxTreeNode(MARKDOWN.parse(source))


def srcset_urls(srcset):
    """Read each URL before its optional width or pixel density descriptor."""
    token = re.compile(r"[^,\s]\S*")
    start = 0
    while match := token.search(srcset, start):
        # A URL can contain commas. Only trailing commas end a descriptorless candidate.
        yield match[0].rstrip(",")
        start = match.end()
        if not match[0].endswith(","):
            separator = srcset.find(",", start)
            if separator == -1:
                break
            start = separator + 1


class ProseText(HTMLParser):
    """Collect what a reader sees across inline markup, ignoring link destinations."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.paragraphs = []
        self.with_alt = []
        self.images = []
        self.in_picture = False

    @property
    def text(self):
        return " ".join(self.with_alt)

    def end_paragraph(self):
        paragraph = "".join(self.parts).strip()
        if paragraph:
            self.paragraphs.append(paragraph)
            self.with_alt.append(" ".join(paragraph.split()))
        self.parts.clear()

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag == "picture":
            self.in_picture = True
        elif tag == "source" and self.in_picture:
            self.images.append(dict(attrs))
        if tag == "img":
            image = dict(attrs)
            self.images.append(image)
            # Check image scope separately from neighboring prose. Keep its
            # alternative text in the full reading order for headings and history.
            self.end_paragraph()
            if alt := image.get("alt"):
                self.with_alt.append(" ".join(alt.split()))
        elif tag == "br":
            self.parts.append("\n")
        elif tag in block_names:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag == "picture":
            self.in_picture = False
        if tag in block_names:
            self.parts.append(" ")


def rendered_prose(blocks):
    """Keep inline formatting transparent and separate paragraphs and list items."""
    text = ProseText()
    for block in blocks:
        for node in block.walk():
            if node.type in ("inline", "html_block"):
                text.feed(MARKDOWN.renderer.render(node.to_tokens(), MARKDOWN.options, {}))
                text.end_paragraph()
    text.close()
    text.end_paragraph()
    return text
