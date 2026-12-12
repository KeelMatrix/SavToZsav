import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from inspect_package import check_package_readme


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
        (None, "![](https://img.shields.io/badge/Build-passing-green?label=Status)"),
        (None, "![](https://img.shields.io/static/v1?label=Build&message=passing&color=green)"),
        (None, "![](https://img.shields.io/badge/Status-Unreleased--files-yellow)"),
        (None, "![](https://example.org/badge/Status-Unreleased-yellow)"),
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

    def test_pre_tag_badges_in_readme_and_dated_entry(self):
        for error, image in self.badges:
            with self.subTest(root=image):
                self.check_pre_tag(self.finalized + image, self.changelog, error)
            with self.subTest(dated=image):
                self.check_pre_tag(self.finalized, self.changelog + image, error)

    def test_package_readme_in_development_and_release_modes(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "README.md"
            for label, marker in (("", ""), *self.markers, *self.badges):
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
