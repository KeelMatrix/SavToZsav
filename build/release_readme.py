"""Recognize first-release markers in source and packaged Markdown."""
import re
from urllib.parse import parse_qs, unquote, urlsplit

from release_markdown import parse_document, rendered_prose, srcset_urls


NOTICE = (
    "this project is currently under active development and has not yet been released",
    "the nuget package is not available at this time",
    "installation instructions are provided in anticipation of the first public release",
)

INITIAL_VERSION = "0.1.0"
# Read a whole version, including any extra components or suffix, before comparing.
VERSION = re.compile(r"(?<![\w.])v?(\d+(?:\.\d+){2,}(?:[-+]\w+(?:[.-]\w+)*)?)(?!\w|\.\d)", re.I)
PACKAGE_NAME = re.compile(r"(?<![\w.-])(?:keelmatrix\.)?savtozsav(?![\w-]|\.\w)")
SUBJECTS = {
    "nuget", "nuget.org", "package", "project", "savtozsav", "keelmatrix.savtozsav",
    "conversion", "release", "publication", "version", "tag", "approval", "state", "status", "date",
}
QUALIFIERS = {
    "a", "the", "this", "it", "for", "of", "on", "to", "first", "initial", "next", "public",
    "final", "is", "has", "been", "still", "currently", "yet", "publicly", "important", "before", "publish",
}
NEGATED = r"(?:(?:not|(?:is|has|have|are)n['’]t) (?:yet |currently |been |publicly |made )*|yet to be )"
NUGET = r"(?:on|from|via|through) nuget(?:\.org)?"
APPROVAL_QUALIFIERS = r"(?:nuget(?:\.org)? |final |public |release |publication )*"
WAITING = rf"(?:awaiting|awaits|pending|waiting for) {APPROVAL_QUALIFIERS}(?:approval|release|publication)"
REQUIRES = rf"(?:requires?|needs?) {APPROVAL_QUALIFIERS}approval"
STATE = re.compile(
    rf"\b(?:{WAITING}|{REQUIRES}|(?P<passive>approval (?:(?:is|still|currently) )*(?:required|needed))|"
    rf"(?P<required>required|needed)|tbd|coming soon|"
    rf"(?P<adjective>planned|pending|draft|unreleased|unpublished)|"
    rf"{NEGATED}(?:published|released|approved|{NUGET})|"
    rf"(?P<availability>unavailable|{NEGATED}(?:available|listed)))\b")
SENTENCE = re.compile(r"(?<=[.!?;])\s+|\s+(?:but|and)\s+")
# A hyphen inside a version belongs to its suffix. Other dashes separate fields.
SEPARATOR = re.compile(r"([:,()\u2010-\u2015\u2212]|(?<!\w)-|-(?!\w))")


def scope_words(text):
    """Strip only release qualifiers. An unknown subject keeps its own status."""
    words = SEPARATOR.sub(" ", VERSION.sub(" ", text)).strip(" .!:()[]")
    return set(re.split(r"[\s\[\]_-]+", words)) - QUALIFIERS - {""}


def clauses(text):
    """Keep a trailing status with its target, but separate successive notices."""
    for sentence in SENTENCE.split(text):
        fields = SEPARATOR.split(sentence)
        clause = fields[0]
        for index in range(2, len(fields), 2):
            field = fields[index]
            following = fields[index + 1:index + 3]
            if starts_notice(clause, field, following):
                yield clause.strip()
                clause = field
            else:
                clause += fields[index - 1] + field
        yield clause.strip()


def starts_notice(clause, field, following):
    if VERSION.search(clause):
        # A second target starts afresh. Include a leading label or plan with
        # that target, even when a colon separates it from the version.
        if VERSION.search(field):
            return True
        if (following and VERSION.search(following[1])
                and (following[0] == ":" or re.search(r"\b(?:for|of|before|to)\b", field))):
            return True
        return not STATE.search(field) and not scope_words(field) <= SUBJECTS
    if STATE.search(clause):
        # "Pending records" is a description. "Pending approval" can qualify
        # the next field. Do not turn a second state into a standalone notice.
        previous = SEPARATOR.split(clause)[-1]
        return bool((VERSION.search(field) or STATE.search(field))
                    and not scope_words(STATE.sub(" ", previous)) <= SUBJECTS)
    return False


def local_notice(text):
    """Start at the package or a state that directly introduces it."""
    package = PACKAGE_NAME.search(text)
    if not package:
        return text
    start = package.start()
    for state in STATE.finditer(text, 0, start):
        if scope_words(text[state.end():package.start()]) <= SUBJECTS:
            start = state.start()
            break
    # Retain qualifiers such as "Approval for publication of" around the name.
    prefix = SEPARATOR.sub(" ", text[:start])
    for word in reversed(list(re.finditer(r"\S+", prefix))):
        if not scope_words(word[0]) <= SUBJECTS:
            break
        start = word.start()
    return text[start:]


def notice_subject(before, versioned, badge):
    """Consult the surrounding label only for an implicit subject."""
    subject = set()
    fields = SEPARATOR.split(before)
    for index in range(len(fields) - 1, -1, -2):
        field = fields[index]
        words = scope_words(field)
        if words <= SUBJECTS:
            subject.update(words)
            continue
        # A versioned subject owns a trailing status. A label can also qualify
        # an implicit plan ("Fixtures: planned for v1.2.3").
        if VERSION.search(field) or index == len(fields) - 1:
            return None
        label = len(field.split()) == 1 or (badge and fields[index + 1] == ":")
        if not subject and (label or not versioned):
            return None
        break
    return subject


def draft_statement(text, version, section, *, badge=False):
    """Interpret a rendered statement or a badge's visible fields as one unit."""
    text = local_notice(text)
    versions = VERSION.findall(text)
    if versions and version not in versions:
        return False
    state = STATE.search(text)
    if state:
        before = text[:state.start()]
    elif section == "unreleased" and (listing := VERSION.search(text)):
        # A bare listing can introduce arbitrary release details.
        before = text[:listing.start()]
    else:
        return False
    target = state and VERSION.search(text, state.end())
    after = scope_words(text[state.end():target.start()]) if target else set()
    if not after <= SUBJECTS:
        return False
    subject = notice_subject(before, bool(versions), badge)
    if subject is None:
        return False
    if state and state["required"] and "approval" not in subject:
        return False
    if state and not target and state["passive"]:
        tail = text[state.end():].strip()
        if tail.startswith(("for ", "before ", "to ")) and not scope_words(tail) <= SUBJECTS:
            return False
    elif state and not target and state["adjective"] and not re.search(r"\bis(?: still| currently)* $", before):
        # Keep the noun in "unreleased files" but stop at the next detail.
        boundary = SEPARATOR.search(text, state.end())
        tail = text[state.end():boundary.start() if boundary else None].strip()
        plan = state["adjective"] == "planned" and subject and tail.startswith("for ")
        if not plan and not scope_words(tail) <= SUBJECTS:
            return False
    if section == "unreleased":
        # The section already supplies the draft state, even for a bare listing.
        return version in versions
    # Unqualified availability in a README can describe an input or a stream.
    return bool(subject or versions or badge or section == "dated"
                or not state["availability"] or re.search(NUGET, text))


# Static paths encode [label-]message-color. Doubled dashes stay inside a field.
FIELD = r"(?:[^-]|--)*"
SHIELD_PATH = re.compile(rf"/(?:badge/|:)(?:({FIELD})-)?({FIELD})-(?:[^-]|--)+", re.I)


def shield_field(value):
    escapes = {"--": "-", "__": "_", "_": " "}
    return re.sub(r"--|__|_", lambda m: escapes[m[0]], value or "")


def shield_text(url):
    """Return the effective label and message as displayed by a static badge."""
    src = urlsplit(url)
    if src.hostname != "img.shields.io":
        return ""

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
                return ""
            fields = (unquote(value or "") for value in badge.groups())
        label, message = map(shield_field, fields)
    # A query label replaces the path label, including when explicitly empty.
    label = query.get("label", [label])[0]
    return f"{label}: {message}" if label else message


def image_text(image):
    yield image.get("alt") or ""
    yield image.get("title") or ""
    yield shield_text(image.get("src") or "")
    for url in srcset_urls(image.get("srcset") or ""):
        yield shield_text(url)


def statements(prose):
    for image in prose.images:
        for value in image_text(image):
            yield " ".join(value.split()), True
    for paragraph in prose.paragraphs:
        yield paragraph, False


def check_release_markers(prose, source, version, section="readme"):
    if section != "unreleased":
        text = prose.text.casefold()
        if any(phrase in text for phrase in NOTICE):
            raise ValueError(f"{source} still contains the unreleased notice.")
        if re.search(r"\binstallation\s*\(\s*coming soon\s*\)", text):
            raise ValueError(f"{source} still contains the coming-soon heading.")

    for value, badge in statements(prose):
        for line in clauses(value.casefold()):
            if not draft_statement(line, version, section, badge=badge):
                continue
            if section == "unreleased":
                raise ValueError("The tagged version is still listed under Unreleased.")
            if badge or line.startswith("status:"):
                raise ValueError(f"{source} still contains the unreleased badge.")
            raise ValueError(f"{source} still contains draft release wording.")


def check_release_readme(markdown, source, version):
    blocks = parse_document(markdown).children
    check_release_markers(rendered_prose(blocks), source, version)
    return blocks
