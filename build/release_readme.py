"""Recognize first-release markers in source and packaged Markdown."""
import re


def check_release_readme(markdown, source):
    # Ignore blockquote prefixes and line wrapping within the notice.
    text = " ".join(re.sub(r"(?m)^[ \t]*>[ \t]?", "", markdown).casefold().split())
    markers = {
        "unreleased notice": (
            "this project is currently under active development and has not yet been released",
            "the nuget package is not available at this time",
            "installation instructions are provided in anticipation of the first public release",
        ),
        "unreleased badge": ("img.shields.io/badge/status-unreleased-yellow", "![status: unreleased]"),
        "coming-soon heading": ("installation (coming soon)",),
    }
    for name, phrases in markers.items():
        if any(phrase in text for phrase in phrases):
            raise ValueError(f"{source} still contains the {name}.")
