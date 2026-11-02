"""Tests for manifest.json."""

from __future__ import annotations

import ast
import importlib
from importlib import metadata
import json
from pathlib import Path
import re
import sys

import homeassistant  # noqa: F401 - serves some modules itself (voluptuous via probatio)

PACKAGE = Path(__file__).parents[1] / "custom_components" / "zeromouse"


def _names(requirements: list[str]) -> set[str]:
    """Return the normalised package names of requirement strings."""
    return {
        re.split(r"[<>=!~\[; ]", req, maxsplit=1)[0].lower().replace("_", "-")
        for req in requirements
    }


def test_manifest_declares_imported_packages() -> None:
    """Test that every imported package is declared, not only pulled in by another one.

    Home Assistant's own direct dependencies (aiohttp, yarl, ...) need no entry.
    Since 2026.10 it serves `voluptuous` from probatio, so the check follows the
    module the import really resolves to inside Home Assistant.
    """
    manifest = json.loads((PACKAGE / "manifest.json").read_text())
    declared = _names(manifest["requirements"])
    core = _names(
        [req for req in metadata.requires("homeassistant") or [] if "extra ==" not in req]
    )

    modules: set[str] = set()
    for path in PACKAGE.rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                modules.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                modules.add(node.module.split(".")[0])

    distributions = metadata.packages_distributions()
    missing = {}
    for module in sorted(modules - set(sys.stdlib_module_names) - {"homeassistant"}):
        real = importlib.import_module(module).__name__.split(".")[0]
        packages = _names(distributions.get(real, [real]))
        if not packages & (declared | core):
            missing[module] = sorted(packages)
    assert not missing, f"Add to the requirements in manifest.json: {missing}"


def test_debug_logging_leaves_out_botocore() -> None:
    """Test that "Enable debug logging" does not reach botocore.

    Home Assistant sets the manifest's loggers to debug as well; botocore then
    logs the signed picture requests with their session token.
    """
    manifest = json.loads((PACKAGE / "manifest.json").read_text())
    assert not {"botocore", "boto3"} & set(manifest.get("loggers", []))
