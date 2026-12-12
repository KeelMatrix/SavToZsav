import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from release_version import validate


class VersionTests(unittest.TestCase):
    final = "# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-01-01\n\n### Added\n\n- Convert survey files.\n"

    def check_command(self, version, doc, success, diagnostic=None):
        script = Path(__file__).with_name("release_version.py")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "CHANGELOG.md"
            path.write_text(doc, encoding="utf-8")
            path.with_name("README.md").write_text("# SavToZsav\n\n## Install\n", encoding="utf-8")
            result = subprocess.run([sys.executable, script, version, "v" + version, path],
                                    capture_output=True, text=True)
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr or doc)
        if diagnostic:
            self.assertIn(diagnostic, result.stderr)

    def test_first_release_outline_at_pre_tag_entry_point(self):
        release = "## [0.1.0] - 2026-01-01"
        pending = "## [Unreleased]"
        valid = [
            self.final,
            self.final.replace("# Changelog", "Changelog\n=========")
                      .replace(pending, "[Unreleased]\n------------")
                      .replace(release, "[0.1.0] - 2026-01-01\n--------------------")
                      .replace("### Added", "  ###\tAdded ###"),
            self.final.replace(pending, pending + "\n\n### Changed\n\n- Future work."),
            self.final.replace("### Added", "### **Added**"),
            self.final + "\n```md\nFixed\n-----\n## [9.9.9] - 2000-01-01\n```\n",
        ]
        invalid = [
            self.final + "\n" + extra for extra in (
                "Fixed\n-----", "Changed\n======", "  #### Fixed ###", "### Added",
                "## [0.2.0] - 2026-01-02", "[0.0.1] - 2025-01-01\n--------------------",
                release, pending, "<h3>Fixed</h3>")
        ] + [
            self.final.replace(pending, ""), self.final.replace(release, ""),
            self.final.replace(pending, release).replace(release + "\n\n### Added", pending + "\n\n### Added"),
            self.final.replace(release, "### [0.1.0] - 2026-01-01"),
            self.final.replace(pending, "> " + pending), self.final.replace("# Changelog", "### Added"),
            self.final.replace(pending, "### Added\n\n" + pending),
            self.final.replace(pending, pending + "\n\n- Planned for 0.1.0."),
            self.final.replace(pending, pending + "\n\n### [0.2.0] - 2026-01-02"),
            self.final.replace(pending, pending + "\n\n#### [Unreleased]"),
            self.final.replace("### Added", "### Fixed"), self.final.replace("### Added", ""),
            self.final.replace("### Added", "- Misplaced.\n\n### Added"),
            self.final.replace("### Added", "Added\n-----"), self.final.replace("### Added", "> ### Added"),
            self.final.replace("- Convert survey files.", "```\n- Example only.\n```"),
            self.final.replace("- Convert survey files.", "- "),
            self.final.replace("- Convert survey files.", "- <em></em>"),
            self.final.replace("- Convert survey files.", "- [ ](https://example.org)"),
            self.final.replace("### Added", "### Ad<br>ded"),
            self.final.split(release)[0] + "### Added\n\n- Planned for 0.1.0.",
        ]
        for success, docs in [(True, valid), (False, invalid)]:
            for doc in docs:
                with self.subTest(doc=doc):
                    self.check_command("0.1.0", doc, success)

    def test_first_release_wording_at_pre_tag_entry_point(self):
        transitions = (
            "The converter now preserves labels.",
            "The converter no longer drops labels.",
            "Previously, output had invalid offsets.",
            "Formerly, an empty stream was accepted.",
            "The converter used to lose the final block.",
            "Fixed incorrect output offsets.",
            "Fixes the final block length.",
            "Corrected a count mismatch.",
            "Unexpected truncation has been resolved.",
            "Addressed an error when flushing.",
            "This removes an unintended limit.",
            "This fixes incorrect output sizes.",
            "Output changed from incorrect offsets to correct ones.",
        )
        for entry in transitions:
            with self.subTest(entry=entry):
                self.check_command("0.1.0", self.final + "- " + entry, False)

        for entry in (
            "- Preserves labels. It no\n  **LONGER** drops them.",
            "- Preserves labels.\n\n  This  \n  [removes](https://example.org) a limit.",
            "  - Cor**rect**ed a count mismatch.",
            "- <div>Fi&#120;ed incorrect offsets.</div>",
            "- <section>Output</section><section>formerly lost labels.</section>",
            "- ![Fixed incorrect offsets.](offsets.png)",
        ):
            with self.subTest(entry=entry):
                self.check_command("0.1.0", self.final + entry, False)

        capabilities = self.final + (
            "- Uses fixed-size blocks to bound memory.\n"
            "- A buffer is used to hold each block.\n"
            "- Reads [prefixed fields](https://example.org/previously) in the input.\n"
        )
        self.check_command("0.1.0", capabilities.replace("## [Unreleased]", "## [Unreleased]\n\n- Fixed a typo."), True)

    def test_draft_status_in_rendered_target_entry(self):
        for status in (
            "not yet\n  published", "not **yet** published", "not <em>yet</em> published",
            "not&nbsp;yet<br>published", "not [yet](https://example.org) published",
            "not yet been **released**", "Pl**ann**ed", "Un<em>rel</em>eased", "T&#66;D", "**Pending**",
        ):
            with self.subTest(status=status):
                self.check_command("0.1.0", self.final + "- Conversion is " + status + ".", False, "draft release")
        self.check_command("0.1.0", self.final + "- ![](https://img.shields.io/badge/Status-Unreleased-yellow)",
                           False, "unreleased badge")

    def test_pending_release_matches_the_whole_package_version_or_tag(self):
        pending = "## [Unreleased]"
        plan = self.final.replace(pending, pending + "\n\n- Planned for {}.")
        for version in ("0.1.0", "v0.1.0"):
            for form in ("{}", "[{}]", "**{}**", "[{}](https://example.org)", "<strong>{}</strong>"):
                with self.subTest(version=version, form=form):
                    self.check_command("0.1.0", plan.format(form.format(version)), False, "listed under Unreleased")
        self.check_command("0.1.0", plan.format("v<em>0.1</em>&#46;0"), False, "listed under Unreleased")
        for entry in ("0.1.0: Convert files.", "v0.1.0 — Convert files.", "Planned for 0.1.0: Convert files."):
            self.check_command("0.1.0", self.final.replace(pending, pending + "\n\n- " + entry),
                               False, "listed under Unreleased")
        self.check_command("0.1.0", plan.format(
            "0.1.1, v0.1.1, 10.1.0, v10.1.0, 0.11.0, 0.1.01, v0.1.00, 0.1.0.1, v0.1.0.10, 1.0.1.0, "
            "dev0.1.0, 0.1.0beta or [later](https://example.org/v0.1.0)"), True)

    def test_pending_release_in_badge_fields_and_image_text(self):
        for image in (
            "![](https://img.shields.io/static/v1?label=Release&message=Planned+for+{}&color=yellow)",
            "![](https://img.shields.io/badge/Planned-{}-yellow)",
            "![](https://img.shields.io/badge/v{}-Planned-yellow)",
            "![](https://img.shields.io/badge/{}-Unreleased-yellow)",
            "![](https://img.shields.io/badge/Build-Pending-blue?%6Cabel=Release+v{})",
            "![Publication of **{}** is pending.](info.svg)",
            '<img src="info.svg" title="Planned release: v{}">',
        ):
            for target, success in (("0.1.0", False), ("0.1.1", True)):
                with self.subTest(image=image, target=target):
                    entry = "## [Unreleased]\n\n- " + image.format(target)
                    self.check_command("0.1.0", self.final.replace("## [Unreleased]", entry), success,
                                       None if success else "listed under Unreleased")

    def test_only_the_tagged_version_must_be_finalized(self):
        pending = "## [Unreleased]"
        for entry in (
            "Other.Tool 0.1.0 is planned.", "Planned for Other.Tool 0.1.0.",
            "Fixtures: Planned for v0.1.0.", "Planned for 0.1.0-rc.1.",
            "![](https://img.shields.io/badge/Fixtures-Planned_for_0.1.0-blue)",
            "![](https://img.shields.io/badge/v0.1.0-Unreleased-blue?label=Fixtures)",
            "![](https://img.shields.io/badge/Release_0.1.0.1-Unreleased-blue)",
            "![Fixtures: Unreleased](info.svg \"Fixtures: v0.1.0 Unreleased\")",
            "[Next](https://example.org/v0.1.0)",
        ):
            with self.subTest(entry=entry):
                self.check_command("0.1.0", self.final.replace(pending, pending + "\n\n- " + entry), True)
        future = self.final.replace(pending, pending + "\n\n- **Planned** for 0.1.1.")
        self.check_command("0.1.0", future + "- Reads [labels](https://example.org/planned).", True)
        self.check_command("0.1.0", future.replace("0.1.1", "**0.1**.0"), False, "listed under Unreleased")
        later = self.final.replace("## [0.1.0]", "## [0.1.1] - 2026-01-02\n\n### Fixed\n\n"
                                   "- Fixed output offsets.\n\n## [0.1.0]")
        self.check_command("0.1.1", later + "- A feature was **planned**.", True)
        self.check_command("0.1.1", later + "- Publication is awaiting approval.", True)
        self.check_command("0.1.1", later.replace(pending, pending +
                           "\n\n- ![](https://img.shields.io/badge/v0.1.1-Planned-red)"), False)
        self.check_command("0.1.1", later.replace(pending, pending +
                           "\n\n- ![](https://img.shields.io/badge/v0.1.2-Planned-red)"), True)
        self.check_command("0.1.1", later.replace(pending, pending + "\n\n- Publication of 0.1.2 is pending.\n"
                           "  ![](https://img.shields.io/badge/Unreleased-yellow)"), True)
        self.check_command("0.1.1", later.replace("Fixed output offsets.", "Not yet\n  published."), False)

    def test_later_release_can_describe_changes(self):
        doc = self.final.replace("## [0.1.0]", "## [0.1.1] - 2026-01-02\n\n### Fixed\n\n- Fixed incorrect output offsets.\n\n## [0.1.0]")
        self.check_command("0.1.1", doc, True)
        self.check_command("0.1.1", doc.replace("[0.1.0]", "[0.2.0]"), False)

    def test_invalid_release_inputs(self):
        for tag, doc in [
            ("v0.2.0", self.final),
            ("v0.1.0", self.final.replace("[0.1.0]", "[0.2.0]")),
            ("v0.1.0", self.final.replace("2026-01-01", "2026-02-31")),
            ("v0.1.0", self.final.replace("2026-01-01", "2999-01-01")),
            ("v0.1.0", self.final.replace("Convert", "TBD")),
            ("v0.1.0", self.final.replace("## [0.1.0]", "Planned for 0.1.0\n\n## [0.1.0]")),
            ("v0.1.0", self.final.split("## [0.1.0]")[0]),
            ("v0.1.0", self.final.replace("- Convert survey files.", "")),
        ]:
            with self.subTest(tag=tag, doc=doc), self.assertRaises(ValueError):
                validate("0.1.0", tag, doc)


if __name__ == "__main__":
    unittest.main()
