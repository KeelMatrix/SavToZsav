from io import BytesIO
import unittest
from zipfile import ZipFile

from inspect_package import ID, package_identity


class SymbolManifestTests(unittest.TestCase):
    def test_symbol_identity_and_type(self):
        for name, version, kind, manifest in [
            (ID, "0.1.0", "SymbolsPackage", True),
            ("Other", "0.1.0", "SymbolsPackage", True),
            (ID, "1.0.0", "SymbolsPackage", True),
            (ID, "0.1.0", "Dependency", True),
            (ID, "0.1.0", "SymbolsPackage", False),
        ]:
            with self.subTest(name=name, version=version, kind=kind, manifest=manifest), ZipFile(BytesIO(), "w") as archive:
                if manifest:
                    archive.writestr(ID + ".nuspec", f'<package><metadata><id>{name}</id><version>{version}</version>'
                                     f'<packageTypes><packageType name="{kind}"/></packageTypes></metadata></package>')
                if manifest and (name, version, kind) == (ID, "0.1.0", "SymbolsPackage"):
                    package_identity(archive, "0.1.0", True)
                else:
                    with self.assertRaises(ValueError):
                        package_identity(archive, "0.1.0", True)
