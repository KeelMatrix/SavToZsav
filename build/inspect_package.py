"""Check the actual NuGet archives without extracting them."""
import argparse
import hashlib
import json
import re
import struct
import subprocess
import xml.etree.ElementTree as et
import zipfile
from pathlib import Path

from release_readme import INITIAL_VERSION, check_release_readme

ROOT = Path(__file__).resolve().parents[1]
ID = "KeelMatrix.SavToZsav"
URL = "https://github.com/KeelMatrix/SavToZsav"
TAGS = "spss sav zsav compression data-conversion dotnet keelmatrix-public-product keelmatrix-primary"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_contents(names, expected_assets):
    core = {name for name in names if re.fullmatch(
        r"package/services/metadata/core-properties/(?:nuget|[0-9a-f]{32})\.psmdcp", name)}
    require(len(core) == 1, f"Expected one NuGet core properties part, found {sorted(core)}")
    expected = core | {"[Content_Types].xml", "_rels/.rels", ID + ".nuspec"} | expected_assets
    actual = set(names)
    require(actual == expected, f"Archive contents differ: missing {sorted(expected - actual)}, "
                                f"unexpected {sorted(actual - expected)}")


def package_identity(archive, version, symbols):
    name = ID + ".nuspec"
    require(archive.namelist().count(name) == 1, "Expected a single package manifest")
    root = et.fromstring(archive.read(name))
    ns, _, local = root.tag.rpartition("}")
    ns = ns + "}" if ns else ""
    require(local == "package", "Invalid manifest root")
    md = root.find(ns + "metadata")
    require(md is not None and md.findtext(ns + "id") == ID and md.findtext(ns + "version") == version,
            "Package manifest identity differs")
    if symbols:
        types = md.findall(ns + "packageTypes/" + ns + "packageType")
        require([t.get("name") for t in types] == ["SymbolsPackage"], "Invalid symbol package type")
    return md, ns


def check_package_readme(archive, source_path, release, version=INITIAL_VERSION):
    readme = archive.read("README.md")
    if release:
        check_release_readme(readme.decode("utf-8-sig"), "Packaged README", version)
    require(readme == source_path.read_bytes(), "Package README differs from its source")


def inspect(folder, version, sha, release=False):
    require(re.fullmatch(r"[0-9a-f]{40}", sha), "Expected a complete Git revision")
    expected = {f"{ID}.{version}.{ext}" for ext in ("nupkg", "snupkg")}
    require({p.name for p in folder.iterdir()} == expected, "Unexpected release artifact set")
    manifest = json.loads((ROOT / "keelmatrix.website.json").read_text())
    require(manifest == {"schemaVersion": 1, "packages": {ID: {"visibility": "public-product", "role": "primary"}}},
            "Unexpected website classification")
    project = ROOT / "src" / ID
    properties = ["PackageId", "PackageVersion", "TargetFramework", "PackageTags", "PackageProjectUrl",
                  "RepositoryUrl", "Authors", "Description", "PackageLicenseExpression", "PackageIcon", "PackageReadmeFile"]
    command = ["dotnet", "msbuild", str(project / (ID + ".csproj")), "-nologo", "-getProperty:" + ",".join(properties)]
    props = json.loads(subprocess.check_output(command, cwd=ROOT, text=True))["Properties"]
    require(props["TargetFramework"] == "net8.0" and props["PackageTags"].split(";") == TAGS.split(),
            "Evaluated target or classification differs")
    lib = f"lib/net8.0/{ID}"
    for ext in ("nupkg", "snupkg"):
        with zipfile.ZipFile(folder / f"{ID}.{version}.{ext}") as z:
            names = z.namelist()
            require(len(names) == len(set(names)) and z.testzip() is None, "Invalid ZIP")
            md, ns = package_identity(z, version, ext == "snupkg")
            if ext == "snupkg":
                check_contents(names, {lib + ".pdb"})
                pdb = z.read(lib + ".pdb")
                require(pdb.startswith(b"BSJB") and sha.encode() in pdb and
                        re.search(rb'(?i)raw\.githubusercontent\.com/keelmatrix/savtozsav/', pdb), "Missing PDB source mapping")
                continue
            check_contents(names, {lib + ".dll", lib + ".xml", "README.md", "LICENSE", "icon.png"})
            require(et.fromstring(z.read(lib + ".xml")).findtext("assembly/name") == ID, "Invalid XML documentation")
            expected_fields = {"id": ("PackageId", ID), "version": ("PackageVersion", version),
                               "authors": ("Authors", "KeelMatrix"), "projectUrl": ("PackageProjectUrl", URL),
                               "license": ("PackageLicenseExpression", "MIT"), "icon": ("PackageIcon", "icon.png"),
                               "readme": ("PackageReadmeFile", "README.md"), "description": ("Description", props["Description"])}
            for field, (prop, value) in expected_fields.items():
                require(md.findtext(ns + field) == props[prop] == value, field)
            require(md.find(ns + "license").get("type") == "expression", "License type")
            require(md.findtext(ns + "tags").split() == TAGS.split(), "Package tags")
            repo = md.find(ns + "repository")
            require(repo.get("commit") == sha and repo.get("url") == props["RepositoryUrl"] == URL and
                    repo.get("type") == "git", "Source provenance")
            groups = md.findall(ns + "dependencies/" + ns + "group")
            require(len(groups) == 1 and groups[0].get("targetFramework") == "net8.0" and not list(groups[0]),
                    "Consumer dependency graph")
            check_package_readme(z, project / "README.md", release, version)
            require(z.read("LICENSE") == (ROOT / "LICENSE").read_bytes(), "License bytes")
            icon = z.read("icon.png")
            require(icon == (ROOT / "icon.png").read_bytes() and len(icon) <= 200_000 and
                    icon[:8] == b"\x89PNG\r\n\x1a\n" and icon[12:16] == b"IHDR" and
                    struct.unpack_from(">II", icon, 16) == (512, 512), "Package icon")

    subprocess.run(["pwsh", "-NoProfile", "-File", str(ROOT / "build/check_symbols.ps1"),
                    str(folder.resolve() / f"{ID}.{version}.nupkg"), str(folder.resolve() / f"{ID}.{version}.snupkg"),
                    lib], check=True)
    for name in sorted(expected):
        print(name, hashlib.sha256((folder / name).read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("version")
    parser.add_argument("commit")
    parser.add_argument("--release", action="store_true",
                        help="reject draft notices and badges for this package version in the archived README, "
                             "including outstanding approvals and TBD release dates. A status before or after "
                             "its package and whole version stays with that target across line breaks. Each "
                             "adjacent notice is checked separately. Badge labels supply a subject only when "
                             "the message leaves it implicit.")
    args = parser.parse_args()
    inspect(args.directory, args.version, args.commit, args.release)
