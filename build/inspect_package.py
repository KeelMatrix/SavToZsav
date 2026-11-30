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

ROOT = Path(__file__).resolve().parents[1]
ID = "KeelMatrix.SavToZsav"
URL = "https://github.com/KeelMatrix/SavToZsav"
TAGS = "spss sav zsav compression data-conversion dotnet keelmatrix-public-product keelmatrix-primary"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def inspect(folder, version, sha):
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
    for ext in ("nupkg", "snupkg"):
        with zipfile.ZipFile(folder / f"{ID}.{version}.{ext}") as z:
            names = z.namelist()
            require(len(names) == len(set(names)) and z.testzip() is None, "Invalid ZIP")
            assets = {n for n in names if n not in {"[Content_Types].xml", "_rels/.rels", ID + ".nuspec"}
                      and not re.fullmatch(r"package/services/metadata/core-properties/[0-9a-f]+\.psmdcp", n)}
            lib = f"lib/net8.0/{ID}"
            if ext == "snupkg":
                require(assets == {lib + ".pdb"}, "Unexpected symbol assets")
                pdb = z.read(lib + ".pdb")
                require(pdb.startswith(b"BSJB") and sha.encode() in pdb and
                        re.search(rb'(?i)raw\.githubusercontent\.com/keelmatrix/savtozsav/', pdb), "Missing PDB source mapping")
                continue
            require(assets == {lib + ".dll", lib + ".xml", "README.md", "LICENSE", "icon.png"}, "Unexpected package contents")
            require(et.fromstring(z.read(lib + ".xml")).findtext("assembly/name") == ID, "Invalid XML documentation")
            root = et.fromstring(z.read(ID + ".nuspec"))
            ns = root.tag.split("}")[0] + "}"
            md = root.find(ns + "metadata")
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
            require(z.read("README.md") == (project / "README.md").read_bytes(), "Package README")
            require(z.read("LICENSE") == (ROOT / "LICENSE").read_bytes(), "License bytes")
            icon = z.read("icon.png")
            require(icon == (ROOT / "icon.png").read_bytes() and len(icon) <= 200_000 and
                    icon[:8] == b"\x89PNG\r\n\x1a\n" and icon[12:16] == b"IHDR" and
                    struct.unpack_from(">II", icon, 16) == (512, 512), "Package icon")
        print(ext, hashlib.sha256((folder / f"{ID}.{version}.{ext}").read_bytes()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("version")
    parser.add_argument("commit")
    args = parser.parse_args()
    inspect(args.directory, args.version, args.commit)
