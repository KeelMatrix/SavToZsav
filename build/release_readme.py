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


def starts_notice(clause, separator, field):
    """A trailing status inherits the previous target. A new target starts its own clause."""
    version = VERSION.search(field)
    if VERSION.search(clause):
        return bool(version)

    # A label, a package ID or a leading state still qualifies the next field.
    # A description can introduce a local plan ("Converts files (planned for v1.2.3)").
    state = STATE.search(field)
    if not version and not (state and scope_words(field[:state.start()])):
        return False
    return (separator != ":" and len(clause.split()) > 1 and "." not in clause
            and not STATE.search(clause) and not scope_words(clause) <= SUBJECTS)


def clauses(text):
    for sentence in SENTENCE.split(text):
        fields = SEPARATOR.split(sentence)
        clause = fields[0]
        for separator, field in zip(fields[1::2], fields[2::2]):
            if starts_notice(clause, separator, field):
                yield clause.strip()
                clause = field
            else:
                clause += separator + field
        yield clause.strip()


def draft_statement(text, version, section, *, badge=False):
    """Interpret a rendered statement or a badge's visible fields as one unit."""
    versions = VERSION.findall(text)
    if versions and version not in versions:
        return False
    state = STATE.search(text)
    if state:
        before = text[:state.start()]
    elif section == "unreleased" and versions:
        # A bare listing can introduce arbitrary release details.
        before = text[:VERSION.search(text).start()]
    else:
        return False
    subject = scope_words(before)
    if not subject <= SUBJECTS:
        # An unrelated label scopes a bare state, but cannot hide a message
        # that names the release itself.
        label, _, message = before.partition(":")
        subject = scope_words(message)
        if VERSION.search(label) or not subject or not subject <= SUBJECTS:
            return False
    if state and state["required"] and "approval" not in subject:
        return False
    if state and (target := VERSION.search(text, state.end())):
        # A trailing version can name its own product ("Approval required for X").
        if not scope_words(text[state.end():target.start()]) <= SUBJECTS:
            return False
    elif state and state["passive"]:
        tail = text[state.end():].strip()
        if tail.startswith(("for ", "before ", "to ")) and not scope_words(tail) <= SUBJECTS:
            return False
    elif state and state["adjective"] and not re.search(r"\bis(?: still| currently)* $", before):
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
