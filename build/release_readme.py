"""Recognize first-release markers in source and packaged Markdown."""
import re
from urllib.parse import parse_qs, unquote, urlsplit

from release_markdown import parse_document, rendered_prose, srcset_urls


NOTICE = (
    "this project is currently under active development and has not yet been released",
    "the nuget package is not available at this time",
    "installation instructions are provided in anticipation of the first public release",
)
STATUS = re.compile(r"\bstatus\s*:\s*unreleased\b", re.I)
# Static paths encode [label-]message-color. Doubled dashes stay inside a field.
FIELD = r"(?:[^-]|--)*"
SHIELD_PATH = re.compile(rf"/(?:badge/|:)(?:({FIELD})-)?({FIELD})-(?:[^-]|--)+", re.I)


def shield_field(value):
    escapes = {"--": "-", "__": "_", "_": " "}
    return re.sub(r"--|__|_", lambda m: escapes[m[0]], value or "")


def unreleased_shield(url):
    src = urlsplit(url)
    if src.hostname != "img.shields.io":
        return False

    query = parse_qs(src.query, keep_blank_values=True)
    path = unquote(src.path)
    if re.fullmatch(r"/(?:static/v1|badge)(?:\.\w+)?", path, re.I):
        label, message = "", query.get("message", [""])[0]
    else:
        # An encoded dash can be a separator or part of the overridden label.
        badge = SHIELD_PATH.fullmatch(path)
        if badge:
            fields = badge.groups()
        else:
            badge = SHIELD_PATH.fullmatch(src.path)
            if not badge:
                return False
            fields = (unquote(value or "") for value in badge.groups())
        label, message = map(shield_field, fields)
    label = query.get("label", [label])[0].strip()
    message = message.strip()
    return any(STATUS.fullmatch(text) for text in (label, message, f"{label}: {message}"))


def unreleased_badge(image):
    # A linked or reference-style badge can have an unrelated or empty label.
    if any(re.search(r"\bunreleased\b", image.get(key) or "", re.I) for key in ("alt", "title")):
        return True
    return (unreleased_shield(image.get("src") or "") or
            any(map(unreleased_shield, srcset_urls(image.get("srcset") or ""))))


def check_release_markers(prose, source):
    text = prose.text.casefold()
    if any(phrase in text for phrase in NOTICE):
        raise ValueError(f"{source} still contains the unreleased notice.")
    if STATUS.search(text) or any(map(unreleased_badge, prose.images)):
        raise ValueError(f"{source} still contains the unreleased badge.")
    if re.search(r"\binstallation\s*\(\s*coming soon\s*\)", text):
        raise ValueError(f"{source} still contains the coming-soon heading.")


def check_release_readme(markdown, source):
    blocks = parse_document(markdown).children
    check_release_markers(rendered_prose(blocks), source)
    return blocks
