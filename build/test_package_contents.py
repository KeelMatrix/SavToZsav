import unittest

from inspect_package import ID, check_contents


class PackageContentsTests(unittest.TestCase):
    def test_core_properties_and_product_assets(self):
        prefix = "package/services/metadata/core-properties/"
        deterministic = prefix + "nuget.psmdcp"
        legacy = prefix + "1234567890abcdef1234567890abcdef.psmdcp"
        lib = f"lib/net8.0/{ID}"
        for assets in ({lib + ".dll", lib + ".xml", "README.md", "LICENSE", "icon.png"}, {lib + ".pdb"}):
            entries = {"_rels/.rels", "[Content_Types].xml", ID + ".nuspec"} | assets
            for valid in (deterministic, legacy):
                with self.subTest(assets=assets, valid=valid):
                    check_contents(entries | {valid}, assets)
            for invalid in (set(), {legacy, deterministic}, {prefix + "other.psmdcp"},
                            {deterministic, "unexpected.txt"}, {deterministic, prefix + "extra.xml"}):
                with self.subTest(assets=assets, invalid=invalid), self.assertRaises(ValueError):
                    check_contents(entries | invalid, assets)
            for missing in assets:
                with self.subTest(missing=missing), self.assertRaises(ValueError):
                    check_contents((entries - {missing}) | {deterministic}, assets)
