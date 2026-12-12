"""Recognize first-release markers in source and packaged Markdown."""
import re
from urllib.parse import parse_qs, unquote, urlsplit

from release_markdown import parse_document, rendered_prose


NOTICE = (
    "this project is currently under active development and has not yet been released",
    "the nuget package is not available at this time",
    "installation instructions are provided in anticipation of the first public release",
)


def unreleased_badge(image):
    # A linked or reference-style badge can have an unrelated or empty label.
    if any(re.search(r"\bunreleased\b", image.get(key) or "", re.I) for key in ("alt", "title")):
        return True
    src = urlsplit(image.get("src") or "")
    return (src.hostname == "img.shields.io" and
            (unquote(src.path).casefold().startswith("/badge/status-unreleased-")
             or any(value.casefold() == "unreleased" for value in parse_qs(src.query).get("message", []))))


def check_release_markers(prose, source):
    text = prose.text.casefold()
    if any(phrase in text for phrase in NOTICE):
        raise ValueError(f"{source} still contains the unreleased notice.")
    if re.search(r"\bstatus\s*:\s*unreleased\b", text) or any(map(unreleased_badge, prose.images)):
        raise ValueError(f"{source} still contains the unreleased badge.")
    if re.search(r"\binstallation\s*\(\s*coming soon\s*\)", text):
        raise ValueError(f"{source} still contains the coming-soon heading.")


def check_release_readme(markdown, source):
    blocks = parse_document(markdown).children
    check_release_markers(rendered_prose(blocks), source)
    return blocks
