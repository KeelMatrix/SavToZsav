import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from inspect_package import check_package_readme


class ReleaseReadmeTests(unittest.TestCase):
    finalized = ("# SavToZsav\n\n> [!IMPORTANT]\n> Use a new output file.\n\n"
                 "## Install\n\n```shell\ndotnet add package KeelMatrix.SavToZsav --version 0.1.0\n```\n")
    markers = (
        ("unreleased badge", "![Status: Unreleased](https://img.shields.io/badge/Status-Unreleased-yellow)"),
        ("unreleased notice", "> [!IMPORTANT]\n> This project is currently under active development and has not yet\n"
         "> been released. The NuGet package is not available at this time.\n"
         "> Installation instructions are provided in anticipation of the first\n> public release."),
        ("coming-soon heading", "## Installation (Coming Soon)"),
    )

    def test_pre_tag_command_reads_the_root_readme(self):
        command = Path(__file__).with_name("release_version.py")
        with tempfile.TemporaryDirectory() as folder:
            changelog = Path(folder) / "CHANGELOG.md"
            changelog.write_text("# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-01-01\n"
                                 "\n### Added\n\n- Convert survey files.\n", encoding="utf-8")
            cases = [(None, self.finalized), ("Install section", "# SavToZsav\n\n```md\n## Install\n```")]
            cases.extend((label, self.finalized + marker) for label, marker in self.markers)
            for error, readme in cases:
                with self.subTest(error=error):
                    changelog.with_name("README.md").write_text(readme, encoding="utf-8-sig")
                    result = subprocess.run([sys.executable, command, "0.1.0", "v0.1.0", changelog],
                                            capture_output=True, text=True)
                    self.assertEqual(result.returncode, 1 if error else 0, result.stderr)
                    if error:
                        self.assertIn(error, result.stderr)

    def test_package_readme_in_development_and_release_modes(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "README.md"
            for label, marker in (("", ""), *self.markers):
                with self.subTest(marker=label):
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
