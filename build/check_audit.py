"""Check NuGet's --vulnerable --include-transitive JSON report for the solution."""
import json
import sys
from pathlib import Path


def validate(report, expected_projects):
    expected = {Path(path).resolve() for path in expected_projects}
    if (not expected or report.get("version") != 1 or not report.get("sources")
            or not {"--vulnerable", "--include-transitive"} <= set(report.get("parameters", "").split())):
        raise ValueError("Incomplete vulnerability audit: missing scope, source or report version.")

    def check_problems(section):
        if section.get("problems"):
            raise ValueError(f"Incomplete vulnerability audit: {section['problems']}")

    check_problems(report)
    visited = set()
    for project in report.get("projects", []):
        check_problems(project)
        path = Path(project["path"]).resolve()
        if path in visited:
            raise ValueError(f"Incomplete vulnerability audit: duplicate project {path}")
        visited.add(path)
        # The SDK omits frameworks for clean projects in a filtered report.
        for framework in project.get("frameworks", []):
            check_problems(framework)
            for group in ("topLevelPackages", "transitivePackages"):
                for package in framework.get(group, []):
                    raise ValueError(f"Vulnerable dependency in {path}: {package['id']}")
    if visited != expected:
        raise ValueError("Incomplete vulnerability audit: reported projects differ from the solution.")


if __name__ == "__main__":
    validate(json.load(sys.stdin), sys.argv[1:])
