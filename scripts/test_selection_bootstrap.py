import argparse
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import catalog
import bootstrap_zh


class SelectionBootstrap(unittest.TestCase):
    @unittest.skipUnless(catalog.os.name == "nt", "Windows render manager")
    def test_render_manager_uses_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve() / "temp_run.py"
            path.write_text("execute = 'official'", encoding="utf8")
            def resolve(key, relative):
                self.assertEqual((key, relative), ("AGENT_ROOT", "agents/infrastructure/temp-run/temp_run.py"))
                return path
            with patch.object(catalog, "workspace", return_value={"resolve": resolve}), patch.object(
                    catalog.os, "environ", dict(catalog.os.environ, AGENT_TEMP_RUN_MANAGER="stale")):
                self.assertEqual(catalog.run_manager(), "official")
                path.unlink()
                with self.assertRaises(RuntimeError):
                    catalog.run_manager()

    def test_registry_workspace_and_override(self):
        import registry_path as paths
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "data/entities").mkdir(parents=True)
            with patch.object(paths, "workspace", return_value={"argument": lambda key: str(root) if key == paths.REGISTRY else None}):
                self.assertEqual(paths.registry_path({"registry_root": paths.REGISTRY}), root)
                with self.assertRaises(ValueError):
                    paths.registry_path({"registry_root": "@CLIENTS_ROOT/wrong"})
            self.assertEqual(paths.registry_path({}, str(root)), root)
            with self.assertRaises(ValueError):
                paths.registry_path({}, "relative")
            with self.assertRaises(FileNotFoundError):
                paths.registry_path({}, str(root / "missing"))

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
