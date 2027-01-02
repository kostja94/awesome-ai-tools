"""Locate the read-only Registry from a logical workspace address."""
from pathlib import Path
import runpy
import sys

REGISTRY = "@PROJECTS_ROOT/Citatlas/database"


def workspace():
    if sys.platform == "darwin":
        launcher = Path.home() / ".agent-execution" / "launcher.py"
        if launcher.resolve() != launcher or not launcher.is_file():
            raise ValueError("Missing trusted Mac launcher. Supply --registry explicitly.")
        agent = runpy.run_path(str(launcher))["root"]()
    elif sys.platform == "win32":
        agent = Path(__file__).resolve().parents[3] / "Agent执行"
    else:
        raise ValueError("Supply an absolute --registry path on this platform")
    resolver = agent / "agents/configuration/workspace.py"
    if resolver.resolve() != resolver or not resolver.is_file():
        raise ValueError("Missing workspace resolver. Supply --registry explicitly.")
    return runpy.run_path(str(resolver))


def registry_path(selection, override=None):
    if override:
        root = Path(override)
    else:
        if selection.get("registry_root", REGISTRY) != REGISTRY:
            raise ValueError("Unexpected Registry address in selection")
        root = Path(workspace()["argument"](REGISTRY))
    if not root.is_absolute() or root.resolve() != root:
        raise ValueError("Use an absolute Registry root without redirection")
    entities = root / "data/entities"
    if not entities.is_dir() or entities.resolve() != entities:
        raise FileNotFoundError("Missing Registry data/entities")
    return root
