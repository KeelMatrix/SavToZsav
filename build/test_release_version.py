import unittest

from release_version import validate


class VersionTests(unittest.TestCase):
    final = "# Changelog\n\n## [Unreleased]\n\n## [0.1.0] - 2026-01-01\n\n### Added\n\n- Convert survey files.\n"

    def test_finalized(self):
        validate("0.1.0", "v0.1.0", self.final)

    def test_later_release_can_describe_changes(self):
        validate("0.1.1", "v0.1.1", self.final.replace("0.1.0", "0.1.1").replace("Added", "Fixed"))

    def test_first_release_categories(self):
        for section in ("", "### Fixed", "### Added\n- First.\n### Changed", "- Unsorted.\n### Added",
                        "### Added\n- First.\n### Added", "### Added\n- First.\n  ### Fixed",
                        "### Added\n- First.\n## Fixed"):
            with self.subTest(section=section), self.assertRaises(ValueError):
                validate("0.1.0", "v0.1.0", self.final.replace("### Added", section))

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
