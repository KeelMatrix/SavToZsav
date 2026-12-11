"""Check the tag, package version, changelog and repository README before release."""
import argparse
import re
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path

from markdown_it import MarkdownIt
from markdown_it.common.html_blocks import block_names
from markdown_it.tree import SyntaxTreeNode

from release_readme import check_release_readme


STABLE_VERSION = r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}"
DATED_RELEASE = re.compile(rf"\[({STABLE_VERSION})\] - ([0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})")
INITIAL_VERSION = "0.1.0"
# Keep technical compounds ("fixed-size") and present-tense uses ("is used to read").
INITIAL_TRANSITION = re.compile(
    r"\b(?:now|no longer|previously|formerly|(?<!\bis )(?<!\bare )(?<!\bbe )used to|"
    r"fixed(?![-\u2010\u2011]\w)|fixes|corrected|resolved|addressed|this removes|this fixes|changed from)\b", re.I)


class ProseText(HTMLParser):
    """Collect what a reader sees across inline markup, ignoring link destinations."""

    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag == "img":
            self.parts.append(dict(attrs).get("alt") or "")
        elif tag == "br" or tag in block_names:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in block_names:
            self.parts.append(" ")


def check_initial_wording(markdown, blocks):
    for block in blocks:
        for node in block.walk():
            if node.type not in ("inline", "html_block"):
                continue
            text = ProseText()
            text.feed(markdown.renderer.render(node.to_tokens(), markdown.options, {}))
            text.close()
            match = INITIAL_TRANSITION.search(" ".join("".join(text.parts).split()))
            if match:
                raise ValueError(f"Describe the initial capability without transition wording: {match[0]}")


def heading_title(block):
    inline = block.children[0]
    # Keep the bracketed label in Keep a Changelog reference links.
    if inline.content.startswith("["):
        return inline.content
    return "".join(node.content for node in inline.walk() if node.type in ("text", "code_inline"))


def heading(block, tag, title):
    return block.type == "heading" and block.tag == tag and heading_title(block) == title


def validate(version, tag, changelog):
    if not re.fullmatch(STABLE_VERSION, version) or tag != "v" + version:
        raise ValueError("Tag does not match the stable package version.")

    markdown = MarkdownIt("commonmark")
    document = SyntaxTreeNode(markdown.parse(changelog))
    blocks = document.children
    headings = [node for node in document.walk() if node.type == "heading"]
    if (not blocks or not heading(blocks[0], "h1", "Changelog") or len(headings) < 3
            or not heading(headings[1], "h2", "[Unreleased]")):
        raise ValueError("Expected a Changelog title followed by a separate Unreleased section.")
    for node in document.walk():
        if node.type == "heading":
            if node.parent is not document or (node.tag == "h1" and node is not blocks[0]):
                raise ValueError("Unexpected nested heading or second document title.")
            if node.tag != "h2" and re.match(rf"^\[(?:Unreleased|{STABLE_VERSION})\]", heading_title(node)):
                raise ValueError("Unreleased and dated versions must be second-level headings.")
        if node.type in ("html_block", "html_inline") and re.search(r"<h[1-6](?=[\s/>])", node.content, re.I):
            raise ValueError("Use Markdown headings for changelog sections.")

    boundaries = [i for i, block in enumerate(blocks) if block.type == "heading" and block.tag == "h2"]
    if len(boundaries) < 2 or not heading(blocks[boundaries[0]], "h2", "[Unreleased]"):
        raise ValueError("A separate finalized release entry is required.")
    versions = []
    for index in boundaries[1:]:
        title = heading_title(blocks[index])
        match = DATED_RELEASE.fullmatch(title)
        if not match or date.fromisoformat(match[2]) > datetime.now(timezone.utc).date():
            raise ValueError(f"Expected a dated release heading: {title}")
        versions.append(tuple(map(int, match[1].split("."))))
    if versions[0] != tuple(map(int, version.split("."))) or any(a <= b for a, b in zip(versions, versions[1:])):
        raise ValueError("Released versions must start with the tag and appear once in descending order.")

    start = boundaries[1]
    end = boundaries[2] if len(boundaries) > 2 else len(blocks)
    lines = changelog.splitlines()
    pending_text = "\n".join(lines[blocks[boundaries[0]].map[1]:blocks[start].map[0]])
    if re.search(r"(?<![\w.])" + re.escape(version) + r"(?!\w|\.\d)", pending_text):
        raise ValueError("The tagged version is still listed under Unreleased.")
    target_text = "\n".join(lines[blocks[start].map[1]:blocks[end].map[0] if end < len(blocks) else None])
    if re.search(r"\b(?:planned|unreleased|not yet published|TBD)\b", target_text, re.I):
        raise ValueError("The target entry still contains draft release wording.")

    body = blocks[start + 1:end]
    if version == INITIAL_VERSION:
        if (len(versions) != 1 or not body or not heading(body[0], "h3", "Added")
                or any(block.type == "heading" for block in body[1:])):
            raise ValueError("The initial release must be the only version and contain one Added section.")
        check_initial_wording(markdown, body[1:])
    if not any(node.type == "inline" and node.content.strip()
               for block in body if block.type == "bullet_list" for node in block.walk()):
        raise ValueError("The release entry has no changes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    parser.add_argument("tag")
    parser.add_argument("changelog", type=Path)
    args = parser.parse_args()
    try:
        validate(args.version, args.tag, args.changelog.read_text(encoding="utf-8"))
        readme = args.changelog.with_name("README.md").read_text(encoding="utf-8-sig")
        check_release_readme(readme, "Root README")
        if args.version == INITIAL_VERSION:
            blocks = SyntaxTreeNode(MarkdownIt("commonmark").parse(readme)).children
            if not any(heading(block, "h2", "Install") for block in blocks):
                raise ValueError("Restore the Install section in the root README.")
    except ValueError as error:
        parser.exit(1, f"{error}\n")
