"""Tests de paridad de versión y limpieza de artefactos compilados en el plugin."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_version_parity_across_manifests_and_docs() -> None:
    """plugin.json, pyproject.toml, README.md y CHANGELOG.md comparten exactamente la misma versión."""
    plugin_data = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
    plugin_version = plugin_data["version"]

    pyproject_data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pyproject_version = pyproject_data["project"]["version"]

    readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    badge_match = re.search(r"img\.shields\.io/badge/Version-([0-9]+\.[0-9]+\.[0-9]+)-", readme_text)
    assert badge_match is not None, "No se encontró el badge de versión en README.md"
    readme_version = badge_match.group(1)

    changelog_text = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    changelog_match = re.search(r"^## \[([0-9]+\.[0-9]+\.[0-9]+)\]", changelog_text, re.MULTILINE)
    assert changelog_match is not None, "No se encontró entrada de versión en CHANGELOG.md"
    changelog_version = changelog_match.group(1)

    assert plugin_version == pyproject_version == readme_version == changelog_version


def test_no_pyc_or_pycache_under_plugin_content() -> None:
    """No existen *.pyc ni __pycache__ residuales bajo skills/, agents/, rules/ o evals/."""
    offenders: list[str] = []
    for folder in ("skills", "agents", "rules", "evals"):
        root = REPO_ROOT / folder
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if path.name == "__pycache__" or path.suffix == ".pyc":
                offenders.append(path.relative_to(REPO_ROOT).as_posix())
    assert not offenders, "Artefactos de bytecode residuales encontrados:\n" + "\n".join(offenders)
