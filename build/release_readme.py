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
PREPOSITION = r"\b(?:for|of|before|to)\b"
FORWARD_REFERENCE = re.compile(rf"(?:{STATE.pattern}|\bapproval) {PREPOSITION}")
# Positive states also complete a notice, but never reject a release.
NOTICE_STATE = re.compile(rf"{STATE.pattern}|\b(?:approved|passing|available|published|released)\b")
CONTINUATION = re.compile(rf"{PREPOSITION}|{NUGET}\b")
SENTENCE = re.compile(r"(?<=[.!?;])\s+|\s+(?:but|and)\s+")
# Parenthesized frameworks qualify the target on either side of its version.
FRAMEWORK = re.compile(r"\(\s*(?:\.net\s+|net(?:standard|coreapp)?)\d+(?:\.\d+)*(?:-[\w.]+)?\s*\)")
# A hyphen inside a version belongs to its suffix. Other dashes separate fields.
SEPARATOR = re.compile(r"([:,()\u2010-\u2015\u2212]|(?<!\w)-|-(?!\w))")


def scope_words(text):
    """Strip only release qualifiers. An unknown subject keeps its own status."""
    words = SEPARATOR.sub(" ", VERSION.sub(" ", text)).strip(" .!:()[]")
    return set(re.split(r"[\s\[\]_-]+", words)) - QUALIFIERS - {""}


def named_notices(text):
    """A soft break can leave two named releases in the same field."""
    names = PACKAGE_NAME.finditer(text)
    previous = next(names, None)
    start = 0
    for package in names:
        boundary = package.start()
        # A forward reference such as "planned for" belongs to the next
        # package. A trailing state such as "build pending" stays behind.
        for reference in FORWARD_REFERENCE.finditer(text, previous.end(), package.start()):
            if scope_words(text[reference.end():package.start()]) <= SUBJECTS:
                boundary = reference.start()
                break
        yield text[start:boundary].strip()
        start = boundary
        previous = package
    yield text[start:].strip()


def notice_lines(text):
    """Bind trailing states before splitting punctuation inside a notice."""
    # Keep break offsets so we can also read a wrapped phrase on either side.
    prose = text.replace("\n", " ")
    start = 0
    state = NOTICE_STATE.search(prose)
    for boundary in re.finditer("\n", text):
        if not state:
            break
        end, following = boundary.span()
        # Test completeness on the left alone. Otherwise "build pending"
        # can consume "Release" or "Publication" from the following line.
        if state.start() >= end or not NOTICE_STATE.match(prose, state.start(), end):
            continue
        if CONTINUATION.match(prose, following):
            continue
        notice = prose[start:end]
        # A version before "planned for" can belong to a format description.
        # Only a version after the reference can complete that plan.
        if any(not VERSION.search(notice, ref.end()) for ref in FORWARD_REFERENCE.finditer(notice)):
            continue
        if not VERSION.search(notice) and not scope_words(STATE.sub(" ", notice)):
            continue
        yield notice
        start = following
        state = NOTICE_STATE.search(prose, start)
    yield prose[start:]


def clauses(text):
    """Keep a target with its status, starting a new clause for each new target."""
    for notice in notice_lines(text):
        for sentence in SENTENCE.split(notice):
            yield from sentence_clauses(sentence)


def sentence_clauses(sentence):
    fields = SEPARATOR.split(sentence)
    clause = fields[0]
    for index in range(2, len(fields), 2):
        field = fields[index]
        following = fields[index + 1:index + 3]
        if starts_notice(clause, field, following):
            yield from named_notices(clause)
            clause = field
        else:
            clause += fields[index - 1] + field
    yield from named_notices(clause)


def starts_notice(clause, field, following):
    versioned = bool(VERSION.search(clause))
    if not versioned and not PACKAGE_NAME.search(clause):
        return False
    new_version = VERSION.search(field)
    if PACKAGE_NAME.search(field) or (versioned and new_version):
        return True
    # Include a leading label or plan with the next target, even across a colon.
    if field.strip() and following and not new_version and VERSION.search(following[1]):
        if re.search(PREPOSITION, field) or (following[0] == ":" and not STATE.search(field)):
            return True
    return versioned and not STATE.search(field) and not scope_words(field) <= SUBJECTS


def notice_subject(before, versioned):
    """Consult the surrounding label only for an implicit subject."""
    if package := PACKAGE_NAME.search(before):
        # Drop preceding descriptions, retaining "approval for publication of ...".
        start = package.start()
        prefix = SEPARATOR.sub(" ", before[:start])
        for word in reversed(list(re.finditer(r"\S+", prefix))):
            if not scope_words(word[0]) <= SUBJECTS:
                break
            start = word.start()
        before = before[start:]

    subject = set()
    fields = SEPARATOR.split(before)
    for index in range(len(fields) - 1, -1, -2):
        field = fields[index]
        words = scope_words(STATE.sub(" ", field))
        if words <= SUBJECTS:
            subject.update(words)
            continue
        if VERSION.search(field) or index == len(fields) - 1:
            return None
        # A colon introduces a labeled field. Build, fixture and qualified
        # package names also own parenthetical plans, unlike a description.
        label = (fields[index + 1] == ":" or words & {"build", "builds", "fixture", "fixtures"}
                 or re.search(r"\b\w+\.\w+", field))
        if not subject and (label or not versioned):
            return None
        break
    return subject


def draft_state(text, state, versioned, section, badge):
    before = text[:state.start()]
    target = VERSION.search(text, state.end())
    after = text[state.end():target.start()] if target else text[state.end():]
    words = scope_words(after)
    if target and not words <= SUBJECTS:
        return False
    if PACKAGE_NAME.search(after) and not SEPARATOR.match(after.lstrip()) and words <= SUBJECTS:
        # A state introducing an explicit package has its own subject.
        subject = words
    else:
        subject = notice_subject(before, versioned)
    if subject is None:
        return False
    if state["required"] and "approval" not in subject:
        return False
    if not target and state["passive"]:
        tail = after.strip()
        if tail.startswith(("for ", "before ", "to ")) and not words <= SUBJECTS:
            return False
    elif not target and state["adjective"] and not re.search(r"\bis(?: still| currently)* $", before):
        # Keep the noun in "unreleased files" but stop at the next detail.
        boundary = SEPARATOR.search(text, state.end())
        tail = text[state.end():boundary.start() if boundary else None].strip()
        plan = state["adjective"] == "planned" and subject and tail.startswith("for ")
        if not plan and not scope_words(tail) <= SUBJECTS:
            return False
    # Unqualified availability in a README can describe an input or a stream.
    return bool(subject or versioned or badge or section == "dated"
                or not state["availability"] or re.search(NUGET, text))


def draft_statement(text, version, section, *, badge=False, label=""):
    """Check listings independently of draft wording. Any applicable state fails."""
    # A format version in descriptive prose does not select the version of
    # a later, explicitly named package in the same field.
    package = PACKAGE_NAME.search(text)
    listing = VERSION.search(text, package.end() if package else 0)
    # A bare status or version-only plan inherits the effective badge label.
    # A named package or explicit publication notice supplies its own subject.
    if label and not package:
        subjects = scope_words(STATE.sub(" ", text)) & SUBJECTS
        if "package" not in subjects and not (listing and subjects):
            if not scope_words(label) <= SUBJECTS:
                return False
            listing = listing or VERSION.search(label)
    if listing:
        if listing[1] != version or notice_subject(listing.string[:listing.start()], True) is None:
            return False
    if section == "unreleased":
        return listing is not None
    return any(draft_state(text, state, bool(listing), section, badge) for state in STATE.finditer(text))


# Static paths encode [label-]message-color. Doubled dashes stay inside a field.
FIELD = r"(?:[^-]|--)*"
SHIELD_PATH = re.compile(rf"/(?:badge/|:)(?:({FIELD})-)?({FIELD})-(?:[^-]|--)+", re.I)


def shield_field(value):
    escapes = {"--": "-", "__": "_", "_": " "}
    return re.sub(r"--|__|_", lambda m: escapes[m[0]], value or "")


def shield_fields(url):
    """Return the effective label and message as displayed by a static badge."""
    src = urlsplit(url)
    if src.hostname != "img.shields.io":
        return "", ""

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
                return "", ""
            fields = (unquote(value or "") for value in badge.groups())
        label, message = map(shield_field, fields)
    # A query label replaces the path label, including when explicitly empty.
    label = query.get("label", [label])[0]
    return label, message


def normalized(value):
    text = FRAMEWORK.sub(" ", (value or "").casefold())
    return "\n".join(" ".join(line.split()) for line in text.splitlines() if line.strip())


def statements(prose):
    for image in prose.images:
        for attr in ("alt", "title"):
            yield normalized(image.get(attr)), True, ""
        for url in (image.get("src") or "", *srcset_urls(image.get("srcset") or "")):
            label, message = map(normalized, shield_fields(url))
            if STATE.search(label):
                if PACKAGE_NAME.search(label) or VERSION.search(label):
                    # A complete notice in either field stands on its own.
                    yield label, True, ""
                elif not scope_words(STATE.sub(" ", label)) and not STATE.search(message):
                    # Reversed fields, e.g. Planned for | v0.1.0.
                    label, message = message, label
            yield message, True, label
    for paragraph in prose.paragraphs:
        yield normalized(paragraph), False, ""


def check_release_markers(prose, source, version, section="readme"):
    if section != "unreleased":
        text = prose.text.casefold()
        if any(phrase in text for phrase in NOTICE):
            raise ValueError(f"{source} still contains the unreleased notice.")
        if re.search(r"\binstallation\s*\(\s*coming soon\s*\)", text):
            raise ValueError(f"{source} still contains the coming-soon heading.")

    for value, badge, label in statements(prose):
        for line in clauses(value):
            if not draft_statement(line, version, section, badge=badge, label=label):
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
