"""Read release prose from the CommonMark blocks selected by each check."""
from html.parser import HTMLParser

from markdown_it import MarkdownIt
from markdown_it.common.html_blocks import block_names
from markdown_it.tree import SyntaxTreeNode


MARKDOWN = MarkdownIt("commonmark")


def parse_document(source):
    return SyntaxTreeNode(MARKDOWN.parse(source))


class ProseText(HTMLParser):
    """Collect what a reader sees across inline markup, ignoring link destinations."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.images = []

    @property
    def text(self):
        return " ".join("".join(self.parts).split())

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            image = dict(attrs)
            self.images.append(image)
            self.parts.extend((" ", image.get("alt") or "", " "))
        elif tag == "br" or tag in block_names:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in block_names:
            self.parts.append(" ")


def rendered_prose(blocks):
    """Keep inline formatting transparent and separate paragraphs and list items."""
    text = ProseText()
    for block in blocks:
        for node in block.walk():
            if node.type in ("inline", "html_block"):
                text.feed(MARKDOWN.renderer.render(node.to_tokens(), MARKDOWN.options, {}))
                text.parts.append(" ")
    text.close()
    return text
