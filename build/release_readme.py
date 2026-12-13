"""Recognize first-release markers in source and packaged Markdown."""
import re
from urllib.parse import parse_qs, unquote, urlsplit

from release_markdown import parse_document, rendered_prose, srcset_urls


NOTICE = (
    "this project is currently under active development and has not yet been released",
    "the nuget package is not available at this time",
    "installation instructions are provided in anticipation of the first public release",
)

NOTICE_HELP = (
    "Each notice keeps its own subject and optional whole version, whether the status comes first or last. "
    "A line break can wrap a notice. Once the subject and status are complete, a description or fixture "
    "label on the next line stands apart. A neighboring approval or version cannot clear an unversioned draft. "
    "Badge labels supply a subject only when the message leaves it implicit."
)

INITIAL_VERSION = "0.1.0"
# Read a whole version, including any extra components or suffix, before comparing.
VERSION = re.compile(r"(?<![\w.])v?(\d+(?:\.\d+){2,}(?:[-+]\w+(?:[.-]\w+)*)?)(?!\w|\.\d)", re.I)
PACKAGE_NAME = re.compile(r"(?<![\w.-])(?:keelmatrix\.)?savtozsav(?![\w-]|\.\w)")
QUALIFIED_NAME = re.compile(r"\b\w+\.\w+")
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
# A complete build result has its own subject, even when it names this package.
BUILD_RESULT = re.compile(rf"(?:{PACKAGE_NAME.pattern}\s*)?\(?\bbuild\s+(?:passing|pending)\b\)?")
# Positive states also complete a notice, but never reject a release.
NOTICE_STATE = re.compile(rf"(?:{STATE.pattern}|\b(?P<positive>approved|passing|available|published|released)\b)"
                          rf"(?: yet\b)?(?: {NUGET}\b)?(?: yet\b)?")
LINK = r"\b(?:for|of|before|to)\b"
NEXT_STATE = re.compile(rf"{APPROVAL_QUALIFIERS}(?:{STATE.pattern}|\w+ {LINK})")
SENTENCE = re.compile(r"(?<=[.!?;])\s+|\s+(?:but|and)\s+")
# Parenthesized frameworks qualify the target on either side of its version.
FRAMEWORK = re.compile(r"\(\s*(?:\.net\s+|net(?:standard|coreapp)?)\d+(?:\.\d+)*(?:-[\w.]+)?\s*\)")
# A hyphen inside a version belongs to its suffix. Other dashes separate fields.
SEPARATOR = re.compile(r"([:,()\n\u2010-\u2015\u2212]|(?<!\w)-|-(?!\w))")

# Both our package and other products can own a status. Match one name
# and its optional whole version, or a version with no product name.
GAP = rf"(?:[\s\[\]]|{SEPARATOR.pattern})*"
PRODUCT = re.compile(rf"{PACKAGE_NAME.pattern}|\b[a-z_][\w-]*(?:\.[a-z_][\w-]*)+\b")
FORWARD_TARGET = re.compile(
    rf"{GAP}(?P<link>{LINK} )?(?:(?:publish|the|this|public|initial|first) )*"
    rf"(?:(?P<label>release date|release|publication|version|tag)\b(?P<join>{GAP})(?P<relation>of |for )?)?"
    rf"(?:(?P<name>{PRODUCT.pattern}|(?:the |this )?\b(?:package|release|publication|version|tag|project|conversion)\b)"
    rf"(?:(?P<gap>{GAP}){VERSION.pattern})?|{VERSION.pattern})")
TRAILING_STATE = re.compile(
    rf"(?P<gap>{GAP})(?:(?:is|still|currently|has|been|was) )*{NOTICE_STATE.pattern}[.!)\]]*$")
DETAIL = re.compile(rf" \({NOTICE_STATE.pattern}\)")
NOUN = re.compile(r"[ -](\w+)")
APPROVAL_OBJECT = re.compile(r" (?:for|before|to) \w+")


def scope_words(text):
    """Strip only release qualifiers. An unknown subject keeps its own status."""
    words = SEPARATOR.sub(" ", VERSION.sub(" ", text)).strip(" .!:()[]")
    return set(re.split(r"[\s\[\]_-]+", words)) - QUALIFIERS - {""}


def separated(original, match, group="gap"):
    gap = original[slice(*match.span(group))]
    return "\n" in gap or bool(SEPARATOR.search(gap))


def forward_end(text, before, state, end, original):
    """A status can introduce a target or complete the one on its left."""
    target = FORWARD_TARGET.match(text, end)
    if not target:
        return None
    linked = target["link"] and (state["passive"] or state["adjective"] == "planned")
    if not linked and SEPARATOR.sub(" ", before).strip():
        if PRODUCT.search(before) or notice_subject(before, False) is not None:
            return None

    # Leave a second complete notice intact. In "Approval required for
    # SavToZsav" followed by "v0.1.1 approved", the second status already
    # has its own version. The first notice needs no version.
    if trailing := TRAILING_STATE.match(text, target.end()):
        # Only a separate line can make an otherwise ambiguous final
        # status stand alone instead of qualifying the preceding version.
        standalone = "\n" in original[slice(*trailing.span("gap"))]
        directed = target["link"] or state["positive"] or state[0] in ("planned", "tbd")
        if not directed and not (target["gap"] and separated(original, target)):
            return None
        if target["label"] and not target["relation"] and (state[0] != "planned" or target["link"]):
            if separated(original, target, "join") or not standalone:
                return target.end("label")
        if target["name"] and target["gap"] is not None:
            # A break can disambiguate two complete readings. Keep a
            # version with the name when the final status stands alone.
            if not separated(original, target) and standalone:
                return target.end()
            return target.end("name")
    return target.end()


def trailing_end(text, state):
    """Stop at a complete state if the next notice starts inside it."""
    for space in re.finditer(" ", state[0]):
        end = state.start() + space.start()
        if not NOTICE_STATE.fullmatch(text, state.start(), end):
            continue
        # For example, "Pending" then "Approval required for ..." can
        # otherwise consume the first word of the second notice.
        if NEXT_STATE.match(text, end + 1):
            return end
    return state.end()


def notices(original):
    """Consume a complete status with its own subject, versioned or not."""
    # Match grammatical continuations across wraps (e.g. "Planned release:"
    # and its target). Keep the same offsets in the rendered lines so that
    # optional prose cannot extend a completed notice across a break.
    text = original.replace("\n", " ")
    start = 0
    while state := NOTICE_STATE.search(text, start):
        end = trailing_end(text, state)
        before = original[start:state.start()]
        # With a subject on the left, a trailing adjective completes the
        # notice at the break. A leading adjective can still wrap to its noun.
        modifiers = original if before.strip() else text
        if stop := forward_end(text, before, state, end, original):
            end = stop
        elif state["passive"] and (obj := APPROVAL_OBJECT.match(text, end)):
            end = obj.end()
        elif state["adjective"] and (noun := NOUN.match(modifiers, end)):
            # Preserve "unreleased files" without taking the next subject.
            word = noun.start(1)
            if (noun[1] not in SUBJECTS | QUALIFIERS and not PRODUCT.match(text, word)
                    and not VERSION.match(text, word) and not NOTICE_STATE.match(text, word)):
                end = noun.end()

        # A parenthetical status can qualify the same target.
        if detail := DETAIL.match(text, end):
            end = detail.end()
        yield (before + text[state.start():end]).strip()
        start = end
    yield original[start:].strip()


def clauses(text):
    """Keep standalone listings even when they have no status of their own."""
    for sentence in SENTENCE.split(text):
        for part in BUILD_RESULT.split(sentence):
            for notice in notices(part):
                # Once a status has its target, earlier numbers in its prefix
                # are separate listings or descriptive text such as a format.
                start = 0
                for version in list(VERSION.finditer(notice))[:-1]:
                    yield notice[start:version.end()].strip()
                    start = version.end()
                if notice[start:]:
                    yield notice[start:].strip()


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
        words = scope_words(NOTICE_STATE.sub(" ", field))
        if words <= SUBJECTS:
            subject.update(words)
            continue
        if VERSION.search(field) or index == len(fields) - 1:
            return None
        # Release fields ("publication", "release date") can start a new
        # notice after a description. They never replace an explicit owner.
        owner = words & {"build", "builds", "fixture", "fixtures"} or QUALIFIED_NAME.search(field)
        if owner or (not subject and (fields[index + 1] == ":" or not versioned)):
            return None
        break
    return subject


def draft_state(text, state, versioned, section, badge):
    before = text[:state.start()]
    target = VERSION.search(text, state.end())
    after = text[state.end():target.start()] if target else text[state.end():]
    words = scope_words(after)
    if (target or FORWARD_TARGET.match(after)) and not words <= SUBJECTS:
        return False
    if PACKAGE_NAME.search(after) and words <= SUBJECTS:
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
    return re.sub(r"\s+", lambda m: "\n" if "\n" in m[0] else " ", text.strip())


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
