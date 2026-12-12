"""Recognize first-release markers in source and packaged Markdown."""
import re
from urllib.parse import parse_qs, unquote, urlsplit

from release_markdown import parse_document, rendered_prose, srcset_urls


NOTICE = (
    "this project is currently under active development and has not yet been released",
    "the nuget package is not available at this time",
    "installation instructions are provided in anticipation of the first public release",
)
PRODUCT = r"(?:nuget(?:\.org)?(?: package)?|package|project|(?:keelmatrix\.)?savtozsav)"
RELEASE = rf"(?:{PRODUCT}(?: release| version)?|release|publication)"
LABEL = rf"(?:(?:{RELEASE}|version)(?: (?:status|state))?|status|state)"
RELEASE_LABEL = re.compile(rf"{LABEL}\s*:?", re.I)

# A state can stand alone on a badge. In prose, ambiguous words such as
# "pending" need release context outside the dated changelog entry.
DRAFT_WORD = r"(?:planned|pending|draft|unreleased|unpublished|tbd|coming soon)"
ENTRY_MARKER = re.compile(rf"\b{DRAFT_WORD}\b", re.I)
NEGATED = r"(?:(?:not|(?:is|has|have|are)n['’]t) (?:yet |currently )?(?:been )?|yet to be )"
NOT_PUBLISHED = rf"{NEGATED}(?:publicly )?(?:published|released)"
NOT_AVAILABLE = rf"(?:{NEGATED}(?:made )?(?:publicly )?available|unavailable)"
NUGET = r"(?:on|from|via|through) nuget(?:\.org)?"
NOT_ON_NUGET = rf"(?:(?:{NOT_AVAILABLE}|{NEGATED}listed)(?: yet)? |{NEGATED}){NUGET}"
WAITING = r"(?:awaiting|awaits|pending|waiting for) (?:release|publication|(?:final |release |publication )?approval)"
PENDING = r"approval (?:is )?(?:still )?pending"
STATE = rf"(?:{DRAFT_WORD}|{NOT_PUBLISHED}|{NOT_AVAILABLE}|{NOT_ON_NUGET}|{WAITING}|{PENDING}|{NEGATED}approved)"
STATUS = re.compile(rf"\b{LABEL}\s*:\s*{STATE}\b", re.I)
RELEASE_STATEMENT = re.compile(
    rf"\b(?:(?:{RELEASE}|conversion) (?:is |has )?(?:still )?{STATE}|"
    rf"approval for {RELEASE} (?:is )?(?:still )?pending|{WAITING} for {RELEASE})\b", re.I)
DRAFT_PROSE = re.compile(rf"\b(?:unreleased|unpublished|{NOT_PUBLISHED}|{NOT_ON_NUGET})\b", re.I)
STANDALONE = re.compile(rf"(?:^|[.!?] )(?:{WAITING}|{PENDING})(?=[.!?]|$)", re.I)

# Static paths encode [label-]message-color. Doubled dashes stay inside a field.
FIELD = r"(?:[^-]|--)*"
SHIELD_PATH = re.compile(rf"/(?:badge/|:)(?:({FIELD})-)?({FIELD})-(?:[^-]|--)+", re.I)


def shield_field(value):
    escapes = {"--": "-", "__": "_", "_": " "}
    return re.sub(r"--|__|_", lambda m: escapes[m[0]], value or "")


def draft_badge(label, message):
    """Interpret the visible fields after applying any label override."""
    label = " ".join(label.split())
    message = " ".join(message.split())
    if any(STATUS.fullmatch(field) or RELEASE_STATEMENT.fullmatch(field) for field in (label, message)):
        return True
    scope = re.sub(r"[-_ ]+", " ", label)
    if scope and not RELEASE_LABEL.fullmatch(scope):
        return False
    return bool(re.fullmatch(rf"{STATE}(?: yet)?[.!]?", message, re.I))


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
    # A query label replaces the path label, including when explicitly empty.
    return draft_badge(query.get("label", [label])[0], message)


def draft_text(text):
    return DRAFT_PROSE.search(text) or RELEASE_STATEMENT.search(text)


def unreleased_badge(image):
    # A linked or reference-style badge can have an unrelated or empty label.
    for key in ("alt", "title"):
        text = " ".join((image.get(key) or "").split())
        if STATUS.search(text) or draft_text(text) or STANDALONE.search(text):
            return True
    return (unreleased_shield(image.get("src") or "") or
            any(map(unreleased_shield, srcset_urls(image.get("srcset") or ""))))


def check_release_markers(prose, source, *, dated_entry=False):
    text = prose.text.casefold()
    if any(phrase in text for phrase in NOTICE):
        raise ValueError(f"{source} still contains the unreleased notice.")
    if STATUS.search(text) or any(map(unreleased_badge, prose.images)):
        raise ValueError(f"{source} still contains the unreleased badge.")
    if re.search(r"\binstallation\s*\(\s*coming soon\s*\)", text):
        raise ValueError(f"{source} still contains the coming-soon heading.")
    if (draft_text(text) or any(map(STANDALONE.search, prose.paragraphs))
            or (dated_entry and ENTRY_MARKER.search(text))):
        raise ValueError(f"{source} still contains draft release wording.")


def check_release_readme(markdown, source):
    blocks = parse_document(markdown).children
    check_release_markers(rendered_prose(blocks), source)
    return blocks
