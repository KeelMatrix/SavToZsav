"""Check release tag, evaluated package version, and finalized changelog entry."""
import argparse
import re
from datetime import date, datetime, timezone
from pathlib import Path


def validate(version, tag, changelog):
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", version) or tag != "v" + version:
        raise ValueError("Tag does not match the stable package version.")
    sections = re.split(r"^## ([^\r\n]+)\r?$", changelog, flags=re.MULTILINE)
    headings = sections[1::2]
    bodies = sections[2::2]
    if len(headings) < 2 or headings[0] != "[Unreleased]":
        raise ValueError("A separate finalized release entry is required.")
    pattern = re.escape(f"[{version}]") + r" - (\d{4}-\d{2}-\d{2})"
    match = re.fullmatch(pattern, headings[1])
    if not match or sum(h.startswith(f"[{version}]") for h in headings) != 1:
        raise ValueError("The first release entry must identify the tag version and its date.")
    if date.fromisoformat(match[1]) > datetime.now(timezone.utc).date():
        raise ValueError("Release date is in the future.")
    if re.search(r"\b(?:planned|unreleased|not yet published|TBD)\b", bodies[1], re.I):
        raise ValueError("The target entry still contains draft release wording.")
    if not re.search(r"^- \S", bodies[1], re.M):
        raise ValueError("The release entry has no changes.")
    if version == "0.1.0":
        body = bodies[1].strip()
        categories = [line.strip() for line in body.splitlines() if re.match(r"^ {0,3}#{1,6}(?:\s|$)", line)]
        if (categories != ["### Added"] or body.splitlines()[0] != "### Added"
                or any(not re.fullmatch(r"\[\d+\.\d+\.\d+\] - \d{4}-\d{2}-\d{2}", h) for h in headings[2:])):
            raise ValueError("The first public release must contain only an Added section.")
    if re.search(r"(?<![\w.])" + re.escape(version) + r"(?![\w.])", bodies[0]):
        raise ValueError("The tagged version is still listed under Unreleased.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("version")
    parser.add_argument("tag")
    parser.add_argument("changelog", type=Path)
    args = parser.parse_args()
    validate(args.version, args.tag, args.changelog.read_text(encoding="utf-8"))
