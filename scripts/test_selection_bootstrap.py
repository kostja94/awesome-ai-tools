import argparse
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import catalog
import bootstrap_zh


class SelectionBootstrap(unittest.TestCase):
    def test_no_overwrite_or_readme_dependency(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "selection.yaml"
            args = argparse.Namespace(registry=tmp, force=False)
            with patch.object(catalog, "CATALOG", target):
                self.assertEqual(catalog.command_bootstrap(args), 0)
                self.assertFalse(catalog.load_yaml(target)["publish_ready"])
                self.assertEqual(catalog.command_bootstrap(args), 0)
                target.write_bytes(b"editorial data")
                args.force = True
                self.assertEqual(catalog.command_bootstrap(args), 1)
                self.assertEqual(target.read_bytes(), b"editorial data")

    def test_locale_uses_unique_ids(self):
        selection = {"sections": [{"items": [{"registry_id": k} for k in ("x", "y", "x")]}]}
        self.assertEqual(bootstrap_zh.missing(selection, {"descriptions": {"y": {}}}), ["x"])

    def test_no_locale_rewrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            y, z = Path(tmp) / "selection.yaml", Path(tmp) / "zh.yaml"
            y.write_text("sections: []", encoding="utf8")
            with patch.object(bootstrap_zh, "CATALOG", y), patch.object(bootstrap_zh, "LOCALE", z):
                self.assertEqual(bootstrap_zh.main(), 0)
                original = z.read_bytes() + b"# preserved"
                z.write_bytes(original)
                self.assertEqual(bootstrap_zh.main(), 0)
                self.assertEqual(z.read_bytes(), original)
