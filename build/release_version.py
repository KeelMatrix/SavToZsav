"""Check the tag, version and changelog structure. Reject listings for the tagged version under
Unreleased and draft notices for this release in the dated entry or root README, including
badges, outstanding approvals and TBD release dates. A status before or after its
package and whole version stays with that target across line breaks. Each adjacent
notice is checked separately. Badge labels supply a subject only when the message
leaves it implicit."""
import argparse
import re
from datetime import date, datetime, timezone
from pathlib import Path

from release_markdown import parse_document, rendered_prose
from release_readme import INITIAL_VERSION, check_release_markers, check_release_readme


STABLE_VERSION = r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}"
DATED_RELEASE = re.compile(rf"\[({STABLE_VERSION})\] - ([0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}})")
# Keep technical compounds ("fixed-size") and present-tense uses ("is used to read").
INITIAL_TRANSITION = re.compile(
    r"\b(?:now|no longer|previously|formerly|(?<!\bis )(?<!\bare )(?<!\bbe )used to|"
    r"fixed(?![-\u2010\u2011]\w)|fixes|corrected|resolved|addressed|this removes|this fixes|changed from)\b", re.I)


def heading_title(block):
    inline = block.children[0]
    # Keep the bracketed label in Keep a Changelog reference links.
    if inline.content.startswith("["):
        return inline.content
    return rendered_prose([block]).text


def heading(block, tag, title):
    return block.type == "heading" and block.tag == tag and heading_title(block) == title


def validate(version, tag, changelog):
    if not re.fullmatch(STABLE_VERSION, version) or tag != "v" + version:
        raise ValueError("Tag does not match the stable package version.")

    document = parse_document(changelog)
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
    pending = rendered_prose(blocks[boundaries[0] + 1:start])
    check_release_markers(pending, "Unreleased", version, "unreleased")

    body = blocks[start + 1:end]
    target = rendered_prose(body)
    check_release_markers(target, "Target changelog entry", version, "dated")
    if version == INITIAL_VERSION:
        if (len(versions) != 1 or not body or not heading(body[0], "h3", "Added")
                or any(block.type == "heading" for block in body[1:])):
            raise ValueError("The initial release must be the only version and contain one Added section.")
        match = INITIAL_TRANSITION.search(target.text)
        if match:
            raise ValueError(f"Describe the initial capability without transition wording: {match[0]}")
    if not any(rendered_prose([block]).text for block in body if block.type == "bullet_list"):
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
        blocks = check_release_readme(readme, "Root README", args.version)
        if args.version == INITIAL_VERSION and not any(heading(block, "h2", "Install") for block in blocks):
            raise ValueError("Restore the Install section in the root README.")
    except ValueError as error:
        parser.exit(1, f"{error}\n")
