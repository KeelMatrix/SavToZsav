import io
import subprocess
import sys
import tempfile
import unittest
from itertools import product
from pathlib import Path
from zipfile import ZipFile

from inspect_package import check_package_readme
from release_markdown import parse_document, rendered_prose
from release_readme import check_release_markers, check_release_readme
from release_version import validate


def picture(dark="dark.svg", light="light.svg", fallback="build.svg"):
    return (f'<picture>\n<source media="(prefers-color-scheme: dark)" srcset="{dark}">\n'
            f'<source media="(prefers-color-scheme: light)" srcset="{light}">\n'
            f'<img alt="Build" src="{fallback}">\n</picture>')


class ReleaseReadmeTests(unittest.TestCase):
    changelog = ("# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-01-01\n"
                 "\n### Added\n\n- Convert survey files.\n\n")
    finalized = ("# SavToZsav\n\n![Build](https://img.shields.io/badge/Build-passing-green)\n\n"
                 "> [!IMPORTANT]\n> Use a new output file.\n\n"
                 "## Install\n\n```shell\ndotnet add package KeelMatrix.SavToZsav --version 0.1.0\n```\n")
    status = "https://img.shields.io/badge/Status-Unreleased-yellow"
    override = "https://img.shields.io/badge/Build-Unreleased-yellow?label=Status"
    badges = (
        ("unreleased badge", "![](https://img.shields.io/badge/Release_v0.1.0-Approval_required-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/static/v1?label=Release&message=v0.1.0+%E2%80%94+Unreleased)"),
        (None, "![](https://img.shields.io/badge/Other.Tool_0.1.0-Approval_required-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Package_release_status-Unreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Public_release_status-Unreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Build-Unreleased-yellow?label=Package%20publication%20status)"),
        ("unreleased badge", "![](https://img.shields.io/static/v1?label=Release+v0.1.0&message=Unreleased&color=yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/NuGet_publication_status-Unreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Package_publication-Unreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Release_0.1.0-Unreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/KeelMatrix.SavToZsav_0.1.0-Unreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/v0.1.0-Unreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Release-v0.1.0_Unreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Release-Unreleased_0.1.0-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Build%2DPlanned_for_v0.1.0%2Dyellow?label=)"),
        ("unreleased badge", picture(light="https://img.shields.io/static/v1?%6Cabel=Public+release"
                                   "&amp;%6Dessage=%76%30%2E1%2E0+Unreleased&amp;color=yellow 2x")),
        ("unreleased badge", "![](https://img.shields.io/static/v1?message=Publication+of+0.1.0+is+awaiting+approval)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Build-Publication_of_0.1.0_is_pending-yellow)"),
        ("unreleased badge", "![Publication of **v0.1.0** is awaiting approval.](info.svg)"),
        ("unreleased badge", '<img src="info.svg" title="Publication of 0.1.0 is awaiting approval.">'),
        ("unreleased badge", "![Public release status: Unreleased](info.svg)"),
        (None, "![Fixtures: Unreleased](https://img.shields.io/badge/Fixtures-Unreleased-yellow)"),
        (None, '![](https://img.shields.io/badge/Fixtures-Unreleased-yellow "Fixtures: Unreleased")'),
        (None, '<img src="https://img.shields.io/badge/Release-Unreleased-yellow?label=Fixtures" '
               'alt="Fixtures: Unreleased" title="Fixtures: Unreleased">'),
        (None, "![](https://img.shields.io/badge/Release_v0.1.1-Unreleased-yellow)"),
        (None, "![](https://img.shields.io/badge/Release-Planned_for_v0.1.1-yellow)"),
        (None, "![](https://img.shields.io/badge/Build-Unreleased-yellow?label=Other.Tool+0.1.0)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Unreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/static/v1?message=Unreleased&color=yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Status-Unreleased-yellow?label=)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Status-Unreleased-yellow?label=Release%20status)"),
        ("unreleased badge", "![](https://img.shields.io/badge/%55nreleased%2Dyellow.svg?style=flat)"),
        ("unreleased badge", "![](https://img.shields.io/:Package_status-Unreleased-orange)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Release--state-UNRELEASED-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Release%3A_Unreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Build-Unreleased-yellow?%6Cabel=NuGet+package)"),
        ("unreleased badge", "![Info][badge]\n\n[badge]: https://img.shields.io/badge/Build-Unreleased-blue?label=%20"),
        ("unreleased badge", picture(light="ok.svg 1x, https://img.shields.io/static/v1.svg?"
                                   "color=yellow&amp;%6Dessage=%55nreleased&amp;label=Package%20release+status 2x")),
        ("unreleased badge", '<img src="https://img.shields.io/badge?label=&amp;message=Unreleased&amp;color=red">'),
        ("unreleased badge", "![](https://img.shields.io/badge/NuGet.org-Not_yet_published-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/static/v1?label=Release&message=Awaiting+approval)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Package-Pending-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Package_version-Unreleased-red)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Not_available_on_NuGet_yet-red)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Release-Unreleased-yellow?label=NuGet.org)"),
        ("unreleased badge", "![](https://img.shields.io/static/v1?message=Release+is+awaiting+approval)"),
        ("unreleased badge", '<img title="Package: Not yet published" src="info.svg">'),
        ("unreleased badge", "![](https://img.shields.io/badge/Unpublished-blue)"),
        ("unreleased badge", "![](https://img.shields.io/badge/SavToZsav-Not_yet_available-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Unreleased-yellow?label=Status)"),
        ("unreleased badge", "![Build](https://img.shields.io/badge/Build-Unreleased-yellow?label=Status)"),
        ("unreleased badge", "[![Info][state]](https://example.org)\n\n"
         "[state]: https://img.shields.io/badge/Build--CI-%55nreleased-yellow.svg?style=flat&%6Cabel=%53tatus"),
        ("unreleased badge", '<img alt="" src="https://img.shields.io/badge/Unreleased-yellow?logo=x&amp;label=Status">'),
        ("unreleased badge", "![](https://img.shields.io/badge/%53tatus-%55nreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Status%2DUnreleased%2Dyellow)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Build%2Djob-%55nreleased-yellow?label=Status)"),
        ("unreleased badge", "![](https://img.shields.io/badge/Status%3A_Unreleased-yellow)"),
        ("unreleased badge", "![](https://img.shields.io/static/v1?message=Status%3A+Unreleased&color=yellow)"),
        ("unreleased badge", "![](https://img.shields.io/static/v1?color=yellow&message=%55nreleased&label=%53tatus)"),
        ("unreleased badge", "![](https://img.shields.io/badge?label=Status&message=Unreleased&color=yellow)"),
        ("unreleased badge", picture(dark=status)),
        ("unreleased badge", picture(light=f"ok.svg 1x, {override} 2x")),
        ("unreleased badge", picture(dark=f"{override} 400w, ok.svg 800w", light=status)),
        ("unreleased badge", picture(fallback=override)),
        ("unreleased badge", f'<img src="ok.svg" srcset="small.svg 320w,{status} 640w">'),
        ("unreleased badge", f'<img srcset="{override}, ok.svg 2x" alt="">'),
        ("unreleased badge", '<img srcset="ok.svg 1x,\n'
         ' https://img.shields.io/badge/Unreleased-yellow?color=rgb(255,255,0)&amp;label=Status 2x">'),
        (None, picture(light="a.svg 1x, b.svg 2x", dark="https://img.shields.io/badge/Build-passing-green")),
        (None, '<img src="ok.svg" srcset="a.svg 320w, b.svg 640w">'),
        (None, "[Badge source](https://img.shields.io/badge/Unreleased-yellow?label=Status)"),
        (None, "![Build](https://img.shields.io/badge/Status-Unreleased-yellow?label=Fixtures)"),
        (None, "![](https://img.shields.io/badge/Fixtures-Unreleased-yellow)"),
        (None, "![](https://img.shields.io/static/v1?message=Unreleased&label=Test+fixtures)"),
        (None, "![](https://img.shields.io/badge/Build-pending-yellow)"),
        (None, "![](https://img.shields.io/badge/Review-Awaiting_approval-yellow)"),
        (None, "![](https://img.shields.io/badge/Package-released-green?label=Release+status)"),
        (None, "![](https://img.shields.io/badge/Package-Unreleased_files-yellow)"),
        (None, "![](https://img.shields.io/badge/Release-green?logo=Unreleased)"),
        (None, "![Fixtures](https://example.org/Unreleased-yellow)"),
        (None, "![](https://img.shields.io/badge/Build-passing-green?label=Status)"),
        (None, "![](https://img.shields.io/static/v1?label=Build&message=passing&color=green)"),
        (None, "![](https://img.shields.io/badge/Status-Unreleased--files-yellow)"),
        (None, "![](https://example.org/badge/Status-Unreleased-yellow)"),
    )
    drafts = (
        ("draft release", "**Release v0.1.0** &ndash; <em>Unreleased</em>"),
        ("draft release", "Publication of v0.1.0 still requires approval."),
        ("draft release", "Release date for v0.1.0: TBD"),
        ("draft release", "Preserves dictionary bytes (planned for KeelMatrix.SavToZsav v0.1.0)."),
        (None, "Release v0.1.1, pending approval."),
        (None, "Other.Tool 0.1.0, pending approval."),
        ("draft release", "Conversion is not yet publicly released."),
        ("draft release", "Publication is awaiting approval."),
        ("draft release", "Publication of **v0.1.0** is awaiting approval."),
        ("draft release", "Publication of 0.1.0 is awaiting approval."),
        ("draft release", "Publication of [0.1.0](https://example.org) is\nawaiting <em>NuGet</em> approval."),
        ("draft release", "Publication is awaiting NuGet approval."),
        ("draft release", "Publication of 0.1.0 is awaiting NuGet.org approval."),
        ("draft release", "The next release is planned for 0.1.0."),
        ("draft release", "Publication of 0.1.0 has not yet been approved."),
        ("draft release", "Publication of 0.1.0 is pending."),
        ("draft release", "KeelMatrix.SavToZsav 0.1.0 is unavailable."),
        ("draft release", "KeelMatrix.SavToZsav **v0.1.0** is still awaiting final approval."),
        ("draft release", "Version 0.1.0 is not yet available."),
        ("draft release", "The package is currently not available."),
        ("draft release", "Release 0.1.0 is planned."),
        ("draft release", "Planned release: v0.1.0."),
        ("draft release", "Preserves labels (Planned release:\nKeelMatrix.SavToZsav v0.1.0)."),
        ("draft release", "**KeelMatrix.SavToZsav v0.1.0** &mdash; <em>Unreleased</em><br>"
         "Preserves labels (Planned release:\nKeelMatrix.SavToZsav v0.1.1)."),
        (None, "Other.Tool v0.1.1 — Unreleased<br>Fixtures: planned for v0.1.0."),
        ("draft release", "Preserves dictionary bytes<br>Publication is awaiting approval."),
        (None, "Other.Tool: release date TBD"),
        (None, "Other.Tool: publication pending"),
        (None, "KeelMatrix.SavToZsav v0.1.0 — Approved<br>Planned release:\nKeelMatrix.SavToZsav v0.1.1."),
        ("draft release", "Planned for v0.1.0: conversion of supported SAV files."),
        ("draft release", "Release v0.1.0 is currently planned for next month."),
        ("draft release", "Version v0.1.0 is planned for publication."),
        ("draft release", "Release v0.1.0 is planned for next month."),
        ("draft release", "![Build](build.svg) Publication is awaiting approval."),
        ("draft release", "Release status: Unreleased (pending approval)."),
        ("draft release", "> [!IMPORTANT]\n> Publication of 0.1.0 is pending."),
        ("draft release", "Publication of v<em>0.1</em>&#46;0 is&nbsp;currently pending."),
        ("draft release", "The NuGet package is currently unavailable."),
        ("draft release", "Planned for 0.1.0."),
        (None, "Publication of **v0.1.1** is awaiting approval."),
        (None, "Survey data is not published by the converter."),
        (None, "Other.Tool 0.1.0 is pending."),
        (None, "Planned for Other.Tool 0.1.0."),
        (None, "Pending records stay in the input."),
        (None, "Release 0.1.0: Unreleased files remain private."),
        (None, "The file version is unavailable."),
        (None, "Version 0.1.0 is available. Publication of 0.1.0 was approved."),
        (None, "Planned for v0.1.1."),
        (None, "Release 0.1.0-rc.1 is unpublished."),
        (None, "Release 0.1.0.1 is pending."),
        (None, "[Usage](https://example.org/v0.1.0/Unreleased)"),
        ("draft release", "The package is not available on NuGet yet."),
        ("draft release", "Conversion has **not** yet\nbeen publicly [published](https://example.org)."),
        ("draft release", "The release hasn't yet been approved for publication."),
        ("draft release", "Package release is <em>awaiting</em> final&nbsp;approval."),
        ("draft release", "NuGet publication awaits approval."),
        ("draft release", "Approval for **publication** is pending."),
        ("draft release", "Release approval is pending."),
        ("draft release", "Awaiting approval."),
        ("draft release", "Approval is pending."),
        ("draft release", "The package awaits publication."),
        ("draft release", "Conversion is awaiting release."),
        ("draft release", "Publication is pending final approval."),
        ("draft release", "The package is pending approval."),
        ("draft release", "Publication is still waiting for approval."),
        ("draft release", "Not yet <em>released</em>."),
        ("draft release", "SavToZsav has yet to be published."),
        ("draft release", "Conversion is not yet publicly available on [NuGet.org](https://nuget.org)."),
        ("draft release", "It isn’t available yet on NuGet."),
        ("draft release", "It is unavailable from NuGet.org."),
        ("draft release", "This package is **not** yet available."),
        ("draft release", "Not on NuGet yet."),
        ("draft release", "The package is still unpublished."),
        ("draft release", "Release is planned."),
        ("draft release", "Un**released**"),
        (None, "Conversion is available on NuGet. Publication was approved."),
        (None, "The converter is used to read fixed-size blocks."),
        (None, "The input length is not available on forward-only streams."),
        (None, "Rejects data awaiting approval. No network access is required."),
        (None, "Reads data when the file version is not available in metadata."),
        (None, "Use [NuGet](https://example.org/unreleased) to install the package."),
        (None, "Release the stream after conversion. Package approval is complete."),
        (None, "<!-- Publication is awaiting approval. -->\n\n```md\nNot yet published.\n```"),
    )
    markers = (
        ("unreleased badge", "![Status: Unreleased](https://img.shields.io/badge/Status-Unreleased-yellow)"),
        ("unreleased badge", "[![**Status:** Unreleased][status]](https://example.org)\n\n[status]: badge.svg"),
        ("unreleased badge", '<img alt="Status&#58;&nbsp;Unreleased" src="badge.svg">'),
        ("unreleased badge", '![Build][status]\n\n[status]: https://img.shields.io/badge/Status-%55nreleased-yellow.svg'),
        ("unreleased badge", '<img src="https://img.shields.io/badge/Status-Unreleased-yellow?style=flat">'),
        ("unreleased badge", "![](https://img.shields.io/static/v1?label=Status&message=Unreleased&color=yellow)"),
        ("unreleased badge", "<span>Status:</span> **Unreleased**"),
        ("unreleased notice", "> [!IMPORTANT]\n> This project is currently under active development and has not yet\n"
         "> been released. The NuGet package is not available at this time.\n"
         "> Installation instructions are provided in anticipation of the first\n> public release."),
        ("unreleased notice", "> [!IMPORTANT]\n> This project is currently under active development and has not yet\n"
         "> **been released**. The NuGet package is **not available** at this time.\n"
         "> Installation instructions are provided in anticipation of the **first public release**."),
        ("unreleased notice", "> This project is currently under active development and has not\n"
         "> yet <strong>been released</strong>."),
        ("unreleased notice", "<blockquote>The NuGet package is <em>not</em><br>available at this time.</blockquote>"),
        ("unreleased notice", "> Installation instructions are provided in anticipation of the\n"
         "> [first public release](https://example.org)."),
        ("coming-soon heading", "## Installation (Coming Soon)"),
        ("coming-soon heading", "## Installation (**Coming Soon**)"),
        ("coming-soon heading", "Installation (Coming\nSoon)\n-------"),
        ("coming-soon heading", "<h2>Installation (Coming <em>Soon</em>)</h2>"),
        ("coming-soon heading", "## [Installation](#install) (Coming&nbsp;Soon)"),
    )

    def check_notice(self, marker, draft, listed):
        pending = self.changelog.replace("[Unreleased]", "[Unreleased]\n\n- " + marker)

        def check_archive():
            with tempfile.TemporaryDirectory() as folder, ZipFile(io.BytesIO(), "w") as archive:
                source = Path(folder) / "README.md"
                source.write_text(self.finalized + marker, encoding="utf-8")
                archive.writestr("README.md", source.read_bytes())
                check_package_readme(archive, source, release=True)

        for check, reject in (
            (lambda: check_release_readme(self.finalized + marker, "Root README", "0.1.0"), draft),
            (lambda: validate("0.1.0", "v0.1.0", self.changelog + marker), draft),
            (lambda: validate("0.1.0", "v0.1.0", pending), listed),
            (check_archive, draft),
        ):
            if reject:
                with self.assertRaisesRegex(ValueError, "draft release|unreleased badge|listed under Unreleased"):
                    check()
            else:
                check()

    def test_release_clauses(self):
        for subject, applies in (("Release v0.1.0", True), ("v0.1.0", True),
                                 ("NuGet publication v0.1.0", True), ("Release v0.1.1", False),
                                 ("Other.Tool 0.1.0", False)):
            for form in ("{} - {}", "{} – {}", "{}—{}", "**{}** &ndash; <em>{}</em>",
                         "{} &#x2014; {}", "{}, {}", "{}: {}", "{} ({})"):
                for state in ("Unreleased", "Pending approval", "Not yet available on NuGet", "Planned", "TBD"):
                    marker = form.format(subject, state)
                    with self.subTest(marker=marker):
                        self.check_notice(marker, applies, applies)

    def test_approval_and_release_date(self):
        for subject, applies in (("v0.1.0", True), ("KeelMatrix.SavToZsav 0.1.0", True),
                                 ("v0.1.1", False), ("Other.Tool 0.1.0", False)):
            for phrase in ("Publication of {} still requires approval.", "Release {} needs final NuGet approval.",
                           "Approval for publication of {} is still required.", "Approval required for {}.",
                           "Approval required before publication of {}.", "Approval required to publish {}.",
                           "NuGet approval is required for the release of {}.", "Release date for {}: TBD",
                           "{} publication date — TBD", "TBD: release date for {}"):
                with self.subTest(phrase=phrase, subject=subject):
                    self.check_notice(phrase.format(subject), applies, applies)
        for marker in ("Release date: TBD.", "Publication still requires approval.", "Approval is required.",
                       "Preserves bytes, publication is awaiting approval."):
            with self.subTest(marker=marker):
                self.check_notice(marker, True, False)
        for marker in ("Publication approved.", "Release date: 2026-01-01.", "Approval is not required.",
                       "The package does not require approval.", "Data access requires approval.",
                       "The input date is TBD.", "Preserves dictionary bytes.", "Approval required for Other.Tool.",
                       "Approval is required for access to survey data."):
            with self.subTest(marker=marker):
                self.check_notice(marker, False, False)

    def test_local_plans_and_separate_notices(self):
        for subject, applies in (("v0.1.0", True), ("KeelMatrix.SavToZsav v0.1.0", True),
                                 ("v0.1.1", False), ("Other.Tool v0.1.0", False),
                                 ("v0.1.0-rc.1", False), ("v0.1.0.1", False)):
            for phrase in ("Preserves dictionary bytes (planned for {}).", "SAV conversion (planned for {}).",
                           "Preserves dictionary bytes, planned for {}.", "Converts files — planned for {}.",
                           "Preserves labels (release {} — pending approval).",
                           "Release v0.1.1 approved, release {} pending approval."):
                with self.subTest(phrase=phrase, subject=subject):
                    self.check_notice(phrase.format(subject), applies, applies)
        for marker in ("Publication of v0.1.0 was approved.", "Release date for v0.1.0: 2026-01-01.",
                       "Release v0.1.0 approved, v0.1.1 pending approval.",
                       "Release v0.1.1, pending approval, v0.1.0 approved.",
                       "Release v0.1.0, approved, Other.Tool 0.1.0, pending approval.",
                       "Release v0.1.0 — approved, release v0.1.1 — TBD."):
            with self.subTest(marker=marker):
                self.check_notice(marker, False, True)
        for marker in ("Release v0.1.0 — Unreleased — preserves dictionary bytes.",
                       "Release v0.1.0 (Unreleased) preserves labels.", "Release v0.1.0, planned for next month."):
            with self.subTest(marker=marker):
                self.check_notice(marker, True, True)
        for marker in ("Other.Tool (planned for v0.1.0).", "Fixtures: Planned for 0.1.0.",
                       "Fixtures (planned for v0.1.0).",
                       "Other.Tool 0.1.0 (approval required).", "Other.Tool 0.1.0, still requires approval.",
                       "Other.Tool v0.1.0: release date TBD.", "Other.Tool v0.1.0: publication pending.",
                       "The survey data is private (approval required)."):
            with self.subTest(marker=marker):
                self.check_notice(marker, False, False)

    def test_explicit_notice_owns_its_target(self):
        for target, applies in (("KeelMatrix.SavToZsav v0.1.0", True), ("KeelMatrix.SavToZsav v0.1.1", False),
                                ("Other.Tool v0.1.0", False), ("SavToZsav 0.1.0", True),
                                ("KeelMatrix.SavToZsav v0.1.0-rc.1", False), ("Other.SavToZsav 0.1.0", False)):
            for description in ("Converts sav files", "Converts .sav files", "Preserves dictionary bytes",
                                "Reads `.sav`", "Pending records", "Uses format 0.1.0", "Build pending"):
                for form in ("{} (planned for {}).", "{}: planned for {}.", "{}, publication of {} is awaiting approval.",
                             "{} &mdash; publication of {} still requires approval.", "{} (release date for {}: TBD).",
                             "{} ({} — Unreleased).", "{} &#58; **planned** for\n<em>{}</em>.",
                             "{} (planned for release: {}).", "{} — {} is not available on NuGet yet.",
                             "{} (planned for release &ndash; {}).", "{} with {} — Unreleased.",
                             "{} (approval for publication of {} is required)."):
                    marker = form.format(description, target)
                    with self.subTest(marker=marker):
                        self.check_notice(marker, applies, applies)

    def test_framework_stays_with_the_release(self):
        for package, version, applies in (("KeelMatrix.SavToZsav", "v0.1.0", True),
                                          ("SavToZsav", "0.1.0", True),
                                          ("Other.Tool", "v0.1.0", False),
                                          ("SavToZsav", "v0.1.1", False)):
            for target in (f"{package} {version} (net8.0)", f"{package} (net8.0): {version}",
                           f"{package} {version} (.NET 8)",
                           f"**{package}** {version} (`net8.0`)"):
                for form in ("{} — Unreleased.", "{} &mdash;\n<em>pending approval</em>.",
                             "{} is not available on NuGet yet.", "Approval required for {}.",
                             "Planned for {}.", "![{}: draft](info.svg)"):
                    with self.subTest(target=target, form=form):
                        self.check_notice(form.format(target), applies, applies)

    def test_each_notice_keeps_its_state_and_listing(self):
        for target, applies in (("KeelMatrix.SavToZsav v0.1.0", True), ("SavToZsav (net8.0) v0.1.0", True),
                                ("Other.Tool v0.1.0", False), ("SavToZsav v0.1.1", False),
                                ("SavToZsav v0.1.0.1", False), ("SavToZsav v0.1.0-rc.1", False),
                                ("SavToZsav v0.1.0+meta", False)):
            for notice, draft in (("{} — Unreleased", True), ("planned for {}", True),
                                  ("publication of {} still requires approval", True),
                                  ("release date for {}: TBD", True), ("{} approved", False)):
                for form in ("SavToZsav (build pending): {}", "SavToZsav (build passing), {}", "Build pending: {}",
                             "SavToZsav build pending &mdash;\n{}", "{}, SavToZsav (build pending)"):
                    marker = form.format(notice.format(target))
                    with self.subTest(marker=marker):
                        self.check_notice(marker, applies and draft, applies)

    def test_repeated_package_names_across_soft_breaks(self):
        for prefix in ("SavToZsav build pending", "SavToZsav v0.1.1 approved"):
            for description, draft in (("{} — Unreleased", True), ("planned for {}", True),
                                       ("approval required for {}", True), ("{} approved", False)):
                marker = prefix + "\n" + description.format("**KeelMatrix.SavToZsav** v0.1.0 (net8.0)")
                with self.subTest(marker=marker):
                    self.check_notice(marker, draft, True)

    def test_neighboring_releases_have_independent_verdicts(self):
        current = "KeelMatrix.SavToZsav v0.1.0"
        future = "KeelMatrix.SavToZsav v0.1.1"
        for draft, approved in ((current, future), (future, current)):
            for separator in (" — ", ": ", ", ", " - ", " &ndash; "):
                for state in ("Unreleased", "Pending approval", "Not yet available on NuGet", "TBD"):
                    first = (f"{draft} (net8.0){separator}**{state}**", draft == current, draft == current)
                    second = (f"{approved} — Approved", False, approved == current)
                    self.check_pair(first, second)

    def check_pair(self, first, second):
        for text, draft, listed in (first, second):
            with self.subTest(isolated=text):
                self.check_notice(text, draft, listed)
        for left, right in ((first, second), (second, first)):
            for boundary in ("<br>", "  \n", "\n", "\n\n"):
                marker = left[0] + boundary + right[0] + "."
                with self.subTest(marker=marker):
                    self.check_notice(marker, left[1] or right[1], left[2] or right[2])

    def test_neighboring_products_cannot_supply_a_version_or_take_a_plan(self):
        self.check_pair(("KeelMatrix.SavToZsav is not yet publicly released", True, False),
                        ("Other.Tool v0.1.1 — Unreleased", False, False))
        self.check_pair(("Approval required for KeelMatrix.SavToZsav", True, False),
                        ("Other.Tool v0.1.1 — Approved", False, False))
        self.check_pair(("Planned release: Other.Tool v0.1.0", False, False),
                        ("Approved: KeelMatrix.SavToZsav v0.1.1", False, False))

    def test_complete_notices_beside_descriptions_and_fixture_plans(self):
        # The two decisions are independent. An approval can still list the
        # current version, and an unversioned draft does not list a version.
        notices = []
        for name, applies, listed in (
            ("KeelMatrix.SavToZsav v0.1.0", True, True),
            ("KeelMatrix.SavToZsav", True, False),
            ("KeelMatrix.SavToZsav v0.1.1", False, False),
            ("Other.Tool v0.1.1", False, False),
        ):
            for state in ("Unreleased", "Draft", "Pending", "Pending approval", "Approved"):
                notices.append((f"{name} — {state}", applies and state != "Approved", listed))
        neighbors = [
            ("Preserves labels (Planned release:\nKeelMatrix.SavToZsav v0.1.1).", False, False),
            ("Converts .sav files (planned for Other.Tool v0.1.0).", False, False),
            ("Fixtures: planned for v0.1.0.", False, False),
            ("Fixtures: planned for v0.1.1.", False, False),
            ("Planned release: Other.Tool v0.1.0", False, False),
            ("Preserves labels (Planned release:\nKeelMatrix.SavToZsav v0.1.0).", True, True),
        ]
        for case in notices + neighbors:
            with self.subTest(single=case[0]):
                self.check_notice(*case)
        for first, second in product(notices, neighbors):
            for left, right in ((first, second), (second, first)):
                for boundary in ("\n", "  \n", "<br>", "\n\n", ", ", ": ", " &mdash; "):
                    text = left[0] + boundary + right[0]
                    with self.subTest(pair=text):
                        self.check_notice(text, left[1] or right[1], left[2] or right[2])

    def test_release_fields_keep_their_owner(self):
        for owner, draft, listed in (
            ("Other.Tool", False, False), ("Other.Tool v0.1.0", False, False),
            ("SavToZsav", True, False), ("SavToZsav v0.1.0", True, True),
            ("SavToZsav v0.1.1", False, False), ("Fixtures", False, False),
        ):
            for field in ("release date TBD", "publication pending", "publication is awaiting approval"):
                for join in (": ", ":<br>", " — ", "\n", "  \n"):
                    text = owner + join + field
                    with self.subTest(text=text):
                        self.check_notice(text, draft, listed)

    def test_publication_after_a_description(self):
        description = ("Preserves dictionary bytes", False, False)
        publication = ("Publication is awaiting approval", True, False)
        self.check_pair(description, publication)
        self.check_notice(description[0] + ". " + publication[0] + ".", True, False)

    def test_adjective_with_and_without_a_release_subject(self):
        for wrap in ("\n", "  \n", "<br>"):
            with self.subTest(wrap=wrap):
                self.check_notice("Unreleased" + wrap + "files remain private.", False, False)
                self.check_notice("Other.Tool — Unreleased" + wrap + "Fixtures: planned for v0.1.0.", False, False)
                self.check_notice("KeelMatrix.SavToZsav v0.1.0 — Unreleased" + wrap +
                                  "Preserves labels (Planned release:" + wrap +
                                  "KeelMatrix.SavToZsav v0.1.0-rc.1).", True, True)

    def test_independent_draft_and_listing_decisions(self):
        # Expected outcomes are properties of each notice in isolation.
        cases = [
            ("The package is not available on NuGet yet", True, False),
            ("Publication is awaiting approval", True, False),
            ("SavToZsav build pending", False, False),
            ("SavToZsav (build passing)", False, False),
        ]
        for target, applies, listed in (
            ("KeelMatrix.SavToZsav", True, False), ("The package", True, False),
            ("SavToZsav (net8.0) v0.1.0", True, True), ("v0.1.0", True, True),
            ("KeelMatrix.SavToZsav v0.1.1", False, False), ("v0.1.1", False, False),
            ("Other.Tool", False, False), ("Other.Tool v0.1.0", False, False),
            ("Other.Tool v0.1.1", False, False),
        ):
            cases.extend([
                (f"Planned release:\n{target}", applies, listed),
                (f"Approval required for {target}", applies, listed),
                (f"{target} — Unreleased", applies, listed),
                (f"{target} is not yet publicly released", applies, listed),
                (f"Approved: {target}", False, listed),
                (f"{target} approved", False, listed),
            ])

        def check(text, draft, listed):
            prose = rendered_prose(parse_document(text).children)
            for section, reject in (("readme", draft), ("dated", draft), ("unreleased", listed)):
                if reject:
                    with self.assertRaisesRegex(ValueError, "draft release|listed under Unreleased", msg=text):
                        check_release_markers(prose, section, "0.1.0", section)
                else:
                    check_release_markers(prose, section, "0.1.0", section)

        for case in cases:
            check(*case)
        for (left, draft, listed), (right, other_draft, other_listed) in product(cases, repeat=2):
            for boundary in (" ", "\n", "  \n", "<br>", ", ", ": ", " &mdash; "):
                check(left + boundary + right, draft or other_draft, listed or other_listed)

    def test_listings_without_a_status_remain_independent(self):
        for other in ("v0.1.1", "Other.Tool v0.1.0"):
            self.check_pair((other, False, False), ("Release v0.1.0", False, True))
            self.check_pair((other, False, False), ("Release v0.1.0 — Draft", True, True))

    def test_version_only_notice_and_standalone_status(self):
        for boundary in ("\n", "  \n", "<br>"):
            self.check_notice(f"Approved: Other.Tool{boundary}v0.1.1 — Unreleased", False, False)
            self.check_notice(f"Approved: Other.Tool v0.1.1{boundary}Unreleased", True, False)
            self.check_notice(f"Approval required before publication of Other.Tool{boundary}v0.1.0 approved",
                              False, True)

    def test_badge_and_title_preserve_independent_subjects(self):
        for message, draft, listed in (
            ("Approval required for KeelMatrix.SavToZsav, Other.Tool v0.1.1 approved", True, False),
            ("Planned release: Other.Tool v0.1.0, Approved: KeelMatrix.SavToZsav v0.1.1", False, False),
            ("The package is not available on NuGet yet, SavToZsav v0.1.0 approved", True, True),
        ):
            self.check_notice(f'![Info](info.svg "{message}")', draft, listed)
            url = "https://img.shields.io/static/v1?label=Release&message=" + message.replace(" ", "+")
            self.check_notice(f"![]({url}&color=yellow)", draft, listed)

    def test_wrapped_notices_keep_their_own_subject_and_version(self):
        current = "KeelMatrix.SavToZsav v0.1.0"
        for other in ("SavToZsav build pending", "SavToZsav build passing",
                      "Other.Tool v0.1.0 — Unreleased", "SavToZsav v0.1.0.1 — Unreleased",
                      "SavToZsav v0.1.0-rc.1 — Unreleased", "SavToZsav v0.1.0+meta — Unreleased",
                      "KeelMatrix.SavToZsav v0.1.1 — Unreleased"):
            for state in ("Unreleased", "Approved"):
                self.check_pair((f"{current} — {state}", state == "Unreleased", True),
                                (other, False, False))

        for version in ("v0.1.0", "v0.1.1"):
            applies = version == "v0.1.0"
            for wrap in ("<br/>", "  \n", "\n"):
                target = f"KeelMatrix.SavToZsav{wrap}(net8.0) {version}"
                for notice in (f"{target} —{wrap}Pending{wrap}approval",
                               f"{target} is not{wrap}available on NuGet yet",
                               f"Planned for{wrap}{target}", f"Approval required for{wrap}{target}"):
                    self.check_pair((notice, applies, applies), (current + " approved", False, True))

    def test_wrapped_release_after_pending_build(self):
        for wrap in ("<br>", "  \n", "\n"):
            build = ("SavToZsav build pending", False, False)
            self.check_pair(build, (f"Approval{wrap}required for KeelMatrix.SavToZsav v0.1.0", True, True))
            self.check_pair(build, (f"Release date for KeelMatrix.SavToZsav v0.1.1:{wrap}TBD", False, False))
            self.check_pair(build, (f"Publication of SavToZsav v0.1.1{wrap}requires approval", False, False))

    def test_planned_release_label_keeps_the_whole_target(self):
        for target, applies in (("v0.1.0", True), ("KeelMatrix.SavToZsav (net8.0) v0.1.0", True),
                                ("v0.1.1", False), ("Other.Tool v0.1.0", False),
                                ("SavToZsav v0.1.0-rc.1", False), ("SavToZsav v0.1.0.1", False),
                                ("SavToZsav v0.1.0+meta", False)):
            for wrap in (" ", "\n", "  \n", "<br>"):
                plan = f"**Planned** release&#58;{wrap}{target.replace(' ', wrap)}"
                for form in ("{}.", "Converts .sav files ({}).", "SavToZsav build pending, {}.",
                             "SavToZsav (build passing): {}.", "{}<br>SavToZsav build pending."):
                    marker = form.format(plan)
                    with self.subTest(marker=marker):
                        self.check_notice(marker, applies, applies)

    def test_wrap_at_each_word_beside_an_approved_release(self):
        for version, other in (("v0.1.0", "v0.1.1"), ("v0.1.1", "v0.1.0")):
            applies = version == "v0.1.0"
            approved = f"KeelMatrix.SavToZsav {other} — Approved"
            target = f"KeelMatrix.SavToZsav {version}"
            for notice in (f"Planned release: {target}", f"Approval required for {target}",
                           f"TBD: release date for {target}", f"{target} — Pending approval",
                           f"{target} is not yet available on NuGet"):
                words = notice.split()
                for index in range(1, len(words)):
                    for wrap in (" ", "\n", "  \n", "<br>"):
                        plan = " ".join(words[:index]) + wrap + " ".join(words[index:])
                        for marker, listed in ((plan, applies), (f"{plan}<br>{approved}", True),
                                               (f"{approved}, {plan}", True)):
                            with self.subTest(marker=marker):
                                self.check_notice(marker, applies, listed)

    def test_format_version_cannot_complete_a_wrapped_plan(self):
        for version, applies in (("v0.1.0", True), ("v0.1.1", False), ("v0.1.0-rc.1", False)):
            for wrap in ("<br>", "  \n", "\n"):
                target = f"KeelMatrix.SavToZsav{wrap}{version}"
                for plan in ("planned for", "planned release:", "approval required for", "TBD: release date for"):
                    marker = f"Uses format 0.1.0: {plan}{wrap}{target}."
                    with self.subTest(marker=marker):
                        self.check_notice(marker, applies, applies)

    def test_unversioned_notice_beside_an_approved_target(self):
        for notice in ("Publication is awaiting approval", "Conversion is not yet publicly released",
                       "The package is not available on NuGet yet", "It isn’t available yet on NuGet",
                       "The release hasn't yet been approved for publication", "Release date: TBD"):
            for approved, listed in (("KeelMatrix.SavToZsav v0.1.0 — Approved", True),
                                     ("Release v0.1.1 — Approved", False)):
                self.check_pair((notice, True, False), (approved, False, listed))

    def test_completed_notice_does_not_take_the_next_approval_or_date(self):
        for version in ("v0.1.0", "v0.1.1"):
            applies = version == "v0.1.0"
            target = f"KeelMatrix.SavToZsav {version}"
            for notice in (f"Approval required for {target}", f"Approval for publication of {target} is required",
                           f"NuGet approval is required for the release of {target}",
                           f"Preserves labels: TBD: release date for {target}", f"Pending records ({target} — Draft)"):
                self.check_pair((notice, applies, applies), ("Release v0.1.1 — Pending", False, False))
                self.check_pair((notice, applies, applies), ("SavToZsav v0.1.0 — Approved", False, True))

    def test_adjacent_targets_keep_their_own_status(self):
        for target, draft in (("SavToZsav v0.1.0 — Unreleased", True),
                              ("SavToZsav v0.1.1 — Unreleased", False),
                              ("Planned for SavToZsav (net8.0): v0.1.1", False),
                              ("Other.Tool (net8.0): v0.1.0 publication is awaiting approval", False)):
            for form in ("{}: SavToZsav v0.1.0 approved", "SavToZsav v0.1.0 approved: {}"):
                with self.subTest(target=target, form=form):
                    self.check_notice(form.format(target), draft, True)
        for marker in ("SAV conversion (planned for release: v0.1.0).",
                       "Release v0.1.1 approved, planned for release: KeelMatrix.SavToZsav v0.1.0.",
                       "Other.Tool v0.1.0 is pending, KeelMatrix.SavToZsav v0.1.0 — Unreleased.",
                       "Draft files (KeelMatrix.SavToZsav v0.1.0 — approval required)."):
            with self.subTest(marker=marker):
                self.check_notice(marker, True, True)
        for marker in ("Release v0.1.1 — Unreleased (pending approval).",
                       "Other.Tool v0.1.0 — Unreleased (pending approval).",
                       "Other.Tool v0.1.0 is pending, Fixtures: Unreleased.",
                       "Release v0.1.1 approved, Other.Tool (planned for 0.1.0)."):
            with self.subTest(marker=marker):
                self.check_notice(marker, False, False)
        for marker in ("Release v0.1.0 approved, planned for release: KeelMatrix.SavToZsav v0.1.1.",
                       "Release v0.1.0 approved, Other.Tool (planned for 0.1.0).",
                       "KeelMatrix.SavToZsav v0.1.0 is approved, Fixtures: Unreleased."):
            with self.subTest(marker=marker):
                self.check_notice(marker, False, True)

    def test_implicit_plan_keeps_its_subject(self):
        for label in ("Fixtures", "Test fixtures", "SavToZsav build", "Other.Tool"):
            for form in ("{}: Planned for v0.1.0.", "{} (planned for v0.1.0).",
                         "![{}: Planned for v0.1.0](info.svg)",
                         '<img src="info.svg" title="{}: Planned for v0.1.0">'):
                with self.subTest(label=label, form=form):
                    self.check_notice(form.format(label), False, False)

    def test_image_message_can_supply_its_own_target(self):
        for target, applies in (("KeelMatrix.SavToZsav v0.1.0", True), ("KeelMatrix.SavToZsav v0.1.1", False),
                                ("Other.Tool v0.1.0", False), ("KeelMatrix.SavToZsav v0.1.0.1", False)):
            query = target.replace(" ", "+")
            path = target.replace(" ", "_")
            for marker in (
                f"![Converts .sav files ({target} — Unreleased).](info.svg)",
                f'![Build](info.svg "Converts .sav files: {target} is not available on NuGet yet.")',
                f'<img src="info.svg" title="Converts .sav files &mdash; planned for {target}">',
                f"![](https://img.shields.io/static/v1?label=Build&message=Planned+for+{query}&color=yellow)",
                f"![](https://img.shields.io/badge/Build-Approval_required_for_{path}-yellow)",
                f"![](https://img.shields.io/badge/Release-Planned_for_{path}-yellow?label=Build)",
                f"![](https://img.shields.io/static/v1?%6Cabel=Fixtures&message={query}+%E2%80%94+Unreleased)",
            ):
                with self.subTest(marker=marker):
                    self.check_notice(marker, applies, applies)
        for marker in ("Converts .sav files (planned for KeelMatrix.SavToZsav).",
                       "![](https://img.shields.io/badge/Build-Approval_required_for_SavToZsav-yellow)"):
            with self.subTest(marker=marker):
                self.check_notice(marker, True, False)

    def test_effective_label_cannot_hide_an_explicit_message(self):
        for target, applies in (("KeelMatrix.SavToZsav v0.1.0", True), ("SavToZsav v0.1.0 (net8.0)", True),
                                ("Other.Tool v0.1.0", False), ("SavToZsav v0.1.1", False),
                                ("SavToZsav v0.1.0.1", False), ("SavToZsav v0.1.0-rc.1", False)):
            query = target.replace(" ", "+").replace("(", "%28").replace(")", "%29")
            path = query.replace("+", "_").replace("-", "--")
            for marker in (
                f"![](https://img.shields.io/static/v1?label=SavToZsav+build&message=Planned+for+{query})",
                f"![](https://img.shields.io/badge/SavToZsav_build-Approval_required_for_{path}-yellow)",
                f"![](https://img.shields.io/badge/Release-Planned_for_{path}-yellow?%6Cabel=SavToZsav%20build)",
                f"![](https://img.shields.io/static/v1?label=Test+fixtures&message={query}+%E2%80%94+Draft)",
                f"![](https://img.shields.io/static/v1?label={query}&message=Unreleased)",
                f"![](https://img.shields.io/static/v1?label=Planned+for&message={query})",
                f"![](https://img.shields.io/static/v1?label={query}+Unreleased&message=Build+passing)",
                f'<img src="info.svg" title="SavToZsav (build pending) &mdash; {target} is not yet published">',
            ):
                with self.subTest(marker=marker):
                    self.check_notice(marker, applies, applies)
        for label in ("Build+pending", "SavToZsav+build", "Test+fixtures"):
            url = f"https://img.shields.io/static/v1?label={label}&message="
            with self.subTest(label=label):
                self.check_notice(f"![]({url}SavToZsav+v0.1.0+approved)", False, True)
                self.check_notice(f"![]({url}Planned+for+v0.1.0)", False, False)

    def test_badge_label_only_supplies_an_implicit_subject(self):
        for label, release in (("Release", True), ("", True), ("SavToZsav+build", False),
                               ("Test+fixtures", False), ("Other.Tool", False)):
            for message, draft, listed in (("The package is not available on NuGet yet.", True, False),
                                           ("The NuGet package is not available at this time.", True, False),
                                           ("The package is available.", False, False),
                                           ("The package v0.1.1 is pending.", False, False),
                                           ("Unreleased", release, False),
                                           ("Planned for v0.1.0", release, release)):
                for url in (f"static/v1?label={label}&message={message.replace(' ', '+')}&color=yellow",
                            f"badge/Release-{message.replace(' ', '_')}-yellow?%6Cabel={label}"):
                    with self.subTest(url=url):
                        self.check_notice(f"![](https://img.shields.io/{url})", draft, listed)

    def test_image_release_clauses(self):
        for subject, applies in (("v0.1.0", True), ("v0.1.1", False), ("Other.Tool 0.1.0", False)):
            for image in (
                "![Release {} &mdash; Unreleased](info.svg)",
                '<img src="info.svg" title="Release {} &mdash; Not yet available on NuGet">',
                "![Approval is required for {}](info.svg)",
                "![Preserves labels (planned for {})](info.svg)",
                '<img src="info.svg" title="Release date for {}: TBD">',
                "![](https://img.shields.io/static/v1?label=Release&message={}+%E2%80%94+Unreleased&color=yellow)",
                "![](https://img.shields.io/badge/Release_{}-Approval_required-yellow)",
                "![](https://img.shields.io/badge/Approval_required-{}-yellow)",
                "![](https://img.shields.io/badge/Release_date_for_{}-TBD-yellow)",
                "![](https://img.shields.io/badge/Release-{}_%E2%80%93_Unreleased-yellow)",
                "![](https://img.shields.io/static/v1?label=Release+{}%2C&message=pending+approval)",
                "![](https://img.shields.io/static/v1?message=Approval+required&label=Publication+of+{})",
                "![](https://img.shields.io/static/v1?label=Release+date&message={}%3A+TBD)",
                "![](https://img.shields.io/badge/Build-Approval_required-yellow?label=Release+{})",
                "![](https://img.shields.io/badge/Release-Planned_for_{}-yellow)",
                "![](https://img.shields.io/static/v1?message=Planned+for+{}&label=Release)",
            ):
                target = subject.replace(" ", "%20") if "img.shields.io" in image else subject
                with self.subTest(image=image, subject=subject):
                    self.check_notice(image.format(target), applies, applies)
        for image in ("![](https://img.shields.io/badge/Release_v0.1.0-Approval_required-yellow?label=Review)",
                      "![](https://img.shields.io/badge/Test_fixtures-Planned_for_v0.1.0-blue)",
                      "![](https://img.shields.io/badge/Other.Tool_v0.1.0-Release_date_TBD-yellow)",
                      "![Other.Tool 0.1.0: Approval required](info.svg)"):
            with self.subTest(image=image):
                self.check_notice(image, False, False)

    def check_pre_tag(self, readme, changelog, error):
        command = Path(__file__).with_name("release_version.py")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "CHANGELOG.md"
            path.write_text(changelog, encoding="utf-8")
            path.with_name("README.md").write_text(readme, encoding="utf-8-sig")
            result = subprocess.run([sys.executable, command, "0.1.0", "v0.1.0", path],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 1 if error else 0, result.stderr)
        if error:
            self.assertIn(error, result.stderr)

    def test_pre_tag_command_reads_the_root_readme(self):
        cases = [(None, self.finalized), ("Install section", "# SavToZsav\n\n```md\n## Install\n```")]
        cases.append(("Install section", "## Ins<br>tall"))
        cases.extend((label, self.finalized + marker) for label, marker in self.markers)
        for error, readme in cases:
            with self.subTest(error=error, readme=readme):
                self.check_pre_tag(readme, self.changelog, error)

    def test_release_status_in_readme_and_dated_entry(self):
        for error, marker in (*self.badges, *self.drafts):
            with self.subTest(root=marker):
                self.check_pre_tag(self.finalized + marker, self.changelog, error)
            with self.subTest(dated=marker):
                self.check_pre_tag(self.finalized, self.changelog + marker, error)

    def test_package_readme_in_development_and_release_modes(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "README.md"
            for label, marker in (("", ""), *self.markers, *self.badges, *self.drafts):
                with self.subTest(marker=marker):
                    readme = (self.finalized + marker).encode()
                    source.write_bytes(readme)
                    buffer = io.BytesIO()
                    with ZipFile(buffer, "w") as archive:
                        archive.writestr("README.md", readme)
                    with ZipFile(buffer) as archive:
                        check_package_readme(archive, source, release=False)
                        if label:
                            with self.assertRaisesRegex(ValueError, label):
                                check_package_readme(archive, source, release=True)
                        else:
                            check_package_readme(archive, source, release=True)
                        source.write_bytes(b"A different source README")
                        with self.assertRaisesRegex(ValueError, "differs"):
                            check_package_readme(archive, source, release=False)
                        if label:
                            with self.assertRaisesRegex(ValueError, label):
                                check_package_readme(archive, source, release=True)
                        else:
                            with self.assertRaisesRegex(ValueError, "differs"):
                                check_package_readme(archive, source, release=True)

    def test_packaged_release_uses_the_inspected_version(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "README.md"
            source.write_bytes(b"![](https://img.shields.io/badge/v0.1.1-Planned-yellow)")
            with ZipFile(io.BytesIO(), "w") as archive:
                archive.writestr("README.md", source.read_bytes())
                check_package_readme(archive, source, release=True, version="0.1.0")
                with self.assertRaisesRegex(ValueError, "unreleased badge"):
                    check_package_readme(archive, source, release=True, version="0.1.1")
