import unittest

from check_audit import validate


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.paths = ["src/lib.csproj", "tests/tests.csproj"]
        self.report = {"version": 1, "parameters": "--vulnerable --include-transitive", "sources": ["local"],
                       "projects": [{"path": p} for p in self.paths]}

    def test_complete_clean_report(self):
        validate(self.report, self.paths)

    def test_no_advisory_data(self):
        self.report["problems"] = [{"level": "Warning", "text": "Audit source did not provide any vulnerability data."}]
        with self.assertRaisesRegex(ValueError, "Incomplete vulnerability audit"):
            validate(self.report, self.paths)

    def test_missing_project(self):
        self.report["projects"].pop()
        with self.assertRaisesRegex(ValueError, "Incomplete vulnerability audit"):
            validate(self.report, self.paths)

    def test_dependency_groups(self):
        for group in ("topLevelPackages", "transitivePackages"):
            with self.subTest(group=group):
                self.report["projects"][0]["frameworks"] = [{"framework": "net8.0", group: [{"id": "example"}]}]
                with self.assertRaisesRegex(ValueError, "Vulnerable dependency.*example"):
                    validate(self.report, self.paths)
