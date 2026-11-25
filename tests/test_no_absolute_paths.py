"""Tests estructurales contra rutas absolutas hardcodeadas (M7 - CI).

Falla ante rutas absolutas de máquina local (`C:\\`, `C:/`, `file:///`,
`/Users/`, `/home/`, `EDEN EDITOR`) en código o documentación productiva,
así como rutas `~/.gemini/` hardcodeadas en `skills/`, `agents/` o `rules/`.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
THIS_FILE = Path(__file__).resolve()

EXCLUDED_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "build",
    "dist",
    "tests",
}

BINARY_EXTS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".ico",
    ".gif",
    ".pyc",
    ".pyo",
    ".db",
    ".sqlite",
    ".zip",
    ".tar",
    ".gz",
    ".whl",
}

PRODUCTIVE_GEMINI_DIRS = (
    REPO_ROOT / "skills",
    REPO_ROOT / "agents",
    REPO_ROOT / "rules",
)

# Patrones de rutas absolutas de máquina local prohibidos en cualquier archivo productivo.
MACHINE_LOCAL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("windows_drive", re.compile(r"(?<![A-Za-z0-9_])[A-Za-z]:(?:\\(?![nrt0\"'\\])|/(?!/))")),
    ("file_uri", re.compile(r"file:///")),
    ("macos_users", re.compile(r"/Users/")),
    ("linux_home", re.compile(r"/home/")),
    ("local_workspace", re.compile(r"[\\/]EDEN EDITOR[\\/]")),
]

# Patrones de rutas ~/.gemini/ hardcodeadas en código y documentación interna del plugin.
GEMINI_HOME_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("tilde_gemini", re.compile(r"~/\.gemini/")),
    ("path_home_gemini", re.compile(r"Path\.home\(\)\s*/\s*[\"']\.gemini[\"']")),
]

# Candidato estándar de descubrimiento de wiki offline (solo lectura, tras A3REF_WIKI_PATH y rutas relativas).
STANDARD_USER_DISCOVERY_ALLOWLIST = {
    "skills/arma3-sqf-review/scripts/sqf_wiki_reader.py",
}

# TODO(T3.2): eliminar esta allowlist temporal al migrar BACKUP_DIR de sync_wiki_cache.py en Fase 3.
TEMP_T32_ALLOWLIST = {
    "skills/arma3-sqf-review/scripts/sync_wiki_cache.py",
}


def _iter_productive_files(base_dirs: tuple[Path, ...] | None = None) -> list[Path]:
    roots = base_dirs if base_dirs is not None else (REPO_ROOT,)
    files: list[Path] = []
    for root in roots:
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.resolve() == THIS_FILE:
                continue
            rel_parts = path.relative_to(REPO_ROOT).parts
            if any(part in EXCLUDED_DIRS for part in rel_parts):
                continue
            if path.suffix.lower() in BINARY_EXTS:
                continue
            files.append(path)
    return sorted(set(files))


def test_no_machine_local_absolute_paths() -> None:
    """Ningún archivo productivo contiene rutas absolutas locales (`C:\\`, `C:/`, `file:///`, `/Users/`, `/home/`)."""
    offenders: list[str] = []

    for path in _iter_productive_files():
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        rel = path.relative_to(REPO_ROOT).as_posix()
        lines = text.splitlines()
        for label, pattern in MACHINE_LOCAL_PATTERNS:
            for match in pattern.finditer(text):
                line_no = text[: match.start()].count("\n") + 1
                snippet = lines[line_no - 1].strip() if line_no <= len(lines) else match.group(0)
                offenders.append(f"{rel}:{line_no} [{label}]: {snippet}")

    assert not offenders, "Rutas absolutas de máquina local encontradas:\n" + "\n".join(offenders)


def test_no_hardcoded_gemini_home_in_productive_files() -> None:
    """El código y la documentación interna (`skills/`, `agents/`, `rules/`) no hardcodean `~/.gemini/`."""
    allowed = STANDARD_USER_DISCOVERY_ALLOWLIST | TEMP_T32_ALLOWLIST
    offenders: list[str] = []

    for path in _iter_productive_files(PRODUCTIVE_GEMINI_DIRS):
        rel = path.relative_to(REPO_ROOT).as_posix()
        if rel in allowed:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue

        lines = text.splitlines()
        for label, pattern in GEMINI_HOME_PATTERNS:
            for match in pattern.finditer(text):
                line_no = text[: match.start()].count("\n") + 1
                snippet = lines[line_no - 1].strip() if line_no <= len(lines) else match.group(0)
                offenders.append(f"{rel}:{line_no} [{label}]: {snippet}")

    assert not offenders, "Rutas ~/.gemini/ hardcodeadas en archivos productivos:\n" + "\n".join(offenders)
