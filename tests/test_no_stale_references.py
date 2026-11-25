"""Tests de integridad de referencias en documentación productiva (M7 - CI).

Verifica que toda ruta o archivo referenciado en `SKILL.md`, `agents/*.md`,
`references/*.md` y `rules/AGENTS.md` (tanto enlaces Markdown como menciones
inline `references/*.md`, `scripts/*.py` y `agents/*.md`) exista en disco.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "skills" / "arma3-sqf-review"
AGENTS_DIR = REPO_ROOT / "agents"
REFERENCES_DIR = SKILL_DIR / "references"
RULES_AGENTS_FILE = REPO_ROOT / "rules" / "AGENTS.md"

MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
INLINE_PATH_RE = re.compile(
    r"(?:skills/arma3-sqf-review/)?"
    r"(references/[A-Za-z0-9_.-]+\.md|scripts/[A-Za-z0-9_.-]+\.py|agents/[A-Za-z0-9_.-]+\.md)"
)


def _iter_target_markdown_files() -> list[Path]:
    files: list[Path] = []
    skill_md = SKILL_DIR / "SKILL.md"
    if skill_md.is_file():
        files.append(skill_md)
    if RULES_AGENTS_FILE.is_file():
        files.append(RULES_AGENTS_FILE)
    if AGENTS_DIR.is_dir():
        files.extend(sorted(AGENTS_DIR.glob("*.md")))
    if REFERENCES_DIR.is_dir():
        files.extend(sorted(REFERENCES_DIR.glob("*.md")))
    return files


def test_markdown_links_resolve_to_existing_files() -> None:
    """Todos los enlaces Markdown relativos en `SKILL.md`, `agents/*.md` y `references/*.md` resuelven a disco."""
    broken: list[str] = []

    for md_path in _iter_target_markdown_files():
        text = md_path.read_text(encoding="utf-8")
        rel_src = md_path.relative_to(REPO_ROOT).as_posix()
        for match in MARKDOWN_LINK_RE.finditer(text):
            target = match.group(2).strip()
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean_target = target.split("#", 1)[0].strip()
            if not clean_target:
                continue
            resolved = (md_path.parent / clean_target).resolve()
            if not resolved.exists():
                line_no = text[: match.start()].count("\n") + 1
                broken.append(f"{rel_src}:{line_no} -> {target!r}")

    assert not broken, "Enlaces Markdown rotos encontrados:\n" + "\n".join(broken)


def test_inline_path_mentions_exist() -> None:
    """Todas las menciones `references/*.md`, `scripts/*.py` y `agents/*.md` existen en disco."""
    missing: list[str] = []

    for md_path in _iter_target_markdown_files():
        text = md_path.read_text(encoding="utf-8")
        rel_src = md_path.relative_to(REPO_ROOT).as_posix()
        for match in INLINE_PATH_RE.finditer(text):
            full_ref = match.group(0)
            sub_ref = match.group(1)

            if full_ref.startswith("skills/arma3-sqf-review/"):
                exists = (REPO_ROOT / full_ref).exists()
            elif sub_ref.startswith(("references/", "scripts/")):
                exists = (SKILL_DIR / sub_ref).exists()
            else:
                exists = (REPO_ROOT / sub_ref).exists()

            if not exists:
                line_no = text[: match.start()].count("\n") + 1
                missing.append(f"{rel_src}:{line_no} -> {full_ref!r}")

    assert not missing, "Referencias a archivos inexistentes encontradas:\n" + "\n".join(missing)
