"""Tests unitarios para sync_wiki_cache.py y wiki-cache.md compacto (M5 / T3.2)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "arma3-sqf-review" / "scripts"
WIKI_CACHE_PATH = REPO_ROOT / "skills" / "arma3-sqf-review" / "references" / "wiki-cache.md"
SYNC_SCRIPT_PATH = SCRIPTS_DIR / "sync_wiki_cache.py"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import sqf_wiki_reader  # noqa: E402
import sync_wiki_cache  # noqa: E402


def _write_fake_wiki(wiki_dir: Path, command_names: list[str]) -> None:
    wiki_dir.mkdir(parents=True, exist_ok=True)
    items = [
        {
            "name": name,
            "locality": {"argument": "global", "effect": "local"},
            "url": f"https://community.bistudio.com/wiki/{name}",
            "syntaxes": [{"syntax": f"{name} arg"}],
        }
        for name in command_names
    ]
    (wiki_dir / "commands.json").write_text(json.dumps({"items": items}), encoding="utf-8")
    (wiki_dir / "functions.json").write_text(json.dumps({"items": []}), encoding="utf-8")


def _write_compact_cache(cache_path: Path, command_names: list[str]) -> None:
    header = [
        "# Caché compacta de referencia SQF (BIKI / a3ref)",
        "",
        "- **URL base BIKI:** `https://community.bistudio.com/wiki/<Slug>`",
        "",
        "| Comando / Slug | Arg (AL/AG) | Efecto (EL/EG) | Nota |",
        "|---|---|---|---|",
    ]
    rows = [f"| `{name}` | - | - | Nota para {name}. |" for name in command_names]
    cache_path.write_text("\n".join(header + rows) + "\n", encoding="utf-8")


def test_sync_script_has_no_hardcoded_gemini_home() -> None:
    """sync_wiki_cache.py no contiene rutas ~/.gemini/ hardcodeadas."""
    source = SYNC_SCRIPT_PATH.read_text(encoding="utf-8")
    assert "~/.gemini/" not in source
    assert '".gemini"' not in source
    assert "'.gemini'" not in source


def test_resolve_backup_dir_uses_cli_then_env_then_none(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """resolve_backup_dir prioriza --backup-dir, luego SQF_WIKI_BACKUP_DIR, y retorna None por defecto."""
    monkeypatch.delenv("SQF_WIKI_BACKUP_DIR", raising=False)
    assert sync_wiki_cache.resolve_backup_dir() is None

    env_dir = tmp_path / "env_backup"
    monkeypatch.setenv("SQF_WIKI_BACKUP_DIR", str(env_dir))
    assert sync_wiki_cache.resolve_backup_dir() == env_dir

    cli_dir = tmp_path / "cli_backup"
    assert sync_wiki_cache.resolve_backup_dir(cli_dir) == cli_dir


def test_sync_cache_accepts_31_or_more_rows(tmp_path: Path) -> None:
    """El invariante acepta tablas con >= 31 filas (p. ej. 35) y completa celdas vacías."""
    sqf_wiki_reader.clear_caches()
    cmds = [f"cmd_{i}" for i in range(35)]
    wiki_dir = tmp_path / "wiki_data"
    cache_file = tmp_path / "wiki-cache.md"
    backup_dir = tmp_path / "backups"

    _write_fake_wiki(wiki_dir, cmds)
    _write_compact_cache(cache_file, cmds)

    ok, msg = sync_wiki_cache.sync_cache(
        cache_file,
        dry_run=False,
        wiki_path=str(wiki_dir),
        backup_dir=backup_dir,
    )
    assert ok, msg
    assert "35 filas totales" in msg
    assert "35 verificadas" in msg
    assert (backup_dir / "wiki-cache.md.bak.latest").exists()

    updated = cache_file.read_text(encoding="utf-8")
    assert "| `cmd_0` | AG | EL | Nota para cmd_0. |" in updated
    assert "| `cmd_34` | AG | EL | Nota para cmd_34. |" in updated


def test_sync_cache_rejects_fewer_than_31_rows(tmp_path: Path) -> None:
    """El invariante rechaza tablas truncadas con menos de 31 filas."""
    sqf_wiki_reader.clear_caches()
    cmds = [f"cmd_{i}" for i in range(30)]
    wiki_dir = tmp_path / "wiki_data"
    cache_file = tmp_path / "wiki-cache.md"

    _write_fake_wiki(wiki_dir, cmds)
    _write_compact_cache(cache_file, cmds)

    ok, msg = sync_wiki_cache.sync_cache(cache_file, dry_run=True, wiki_path=str(wiki_dir))
    assert not ok
    assert "esperado >= 31" in msg


def test_sync_cache_without_backup_dir_writes_atomically(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Sin SQF_WIKI_BACKUP_DIR ni --backup-dir, actualiza el archivo sin requerir carpeta en home."""
    monkeypatch.delenv("SQF_WIKI_BACKUP_DIR", raising=False)
    sqf_wiki_reader.clear_caches()
    cmds = [f"cmd_{i}" for i in range(31)]
    wiki_dir = tmp_path / "wiki_data"
    cache_file = tmp_path / "wiki-cache.md"

    _write_fake_wiki(wiki_dir, cmds)
    _write_compact_cache(cache_file, cmds)

    ok, msg = sync_wiki_cache.sync_cache(cache_file, dry_run=False, wiki_path=str(wiki_dir))
    assert ok, msg
    assert "sin respaldo externo" in msg


def test_wiki_cache_compact_size_and_required_entries() -> None:
    """wiki-cache.md cumple reducción >= 35% (<= 6,090 B) y contiene los comandos críticos y localidad."""
    raw = WIKI_CACHE_PATH.read_bytes()
    assert len(raw) <= 6090, f"wiki-cache.md pesa {len(raw)} B (> 6090 B)"

    text = raw.decode("utf-8")
    assert "https://community.bistudio.com/wiki/" in text
    assert "grep_search" in text
    assert "sqf_wiki_reader.py" in text

    for cmd in ("setGroupOwner", "createHashMap", "isRemoteExecuted", "clientOwner"):
        assert f"| `{cmd}` |" in text, f"Falta comando crítico en wiki-cache.md: {cmd}"

    assert "| `addAction` | AG | EL |" in text
    assert "| `createUnit` | AL | EG |" in text


def test_sync_cache_aborts_without_modifying_on_missing_dataset(tmp_path: Path) -> None:
    """Si falta a3ref válido, sync_cache aborta con NO_VERIFICADO sin alterar wiki-cache.md."""
    import hashlib

    sqf_wiki_reader.clear_caches()
    empty_wiki = tmp_path / "empty_wiki"
    empty_wiki.mkdir()
    cache_file = tmp_path / "wiki-cache.md"
    _write_compact_cache(cache_file, [f"cmd_{i}" for i in range(31)])
    before_sha = hashlib.sha256(cache_file.read_bytes()).hexdigest()

    ok, msg = sync_wiki_cache.sync_cache(cache_file, dry_run=False, wiki_path=str(empty_wiki))
    after_sha = hashlib.sha256(cache_file.read_bytes()).hexdigest()
    assert not ok
    assert "NO_VERIFICADO" in msg
    assert after_sha == before_sha


def test_sync_cache_preserves_double_pipe_in_backticks(tmp_path: Path) -> None:
    """Celdas que contienen || dentro de backticks no rompen la división de columnas."""
    sqf_wiki_reader.clear_caches()
    cmds = [f"cmd_{i}" for i in range(31)]
    wiki_dir = tmp_path / "wiki_data"
    cache_file = tmp_path / "wiki-cache.md"
    _write_fake_wiki(wiki_dir, cmds)

    header = [
        "# Caché compacta",
        "",
        "| Comando / Slug | Arg (AL/AG) | Efecto (EL/EG) | Nota |",
        "|---|---|---|---|",
    ]
    rows = [f"| `{cmds[0]}` | - | - | Operador `a || b` seguro. |"] + [
        f"| `{name}` | - | - | Nota para {name}. |" for name in cmds[1:]
    ]
    cache_file.write_text("\n".join(header + rows) + "\n", encoding="utf-8")

    ok, msg = sync_wiki_cache.sync_cache(cache_file, dry_run=False, wiki_path=str(wiki_dir))
    assert ok, msg
    updated = cache_file.read_text(encoding="utf-8")
    assert "| `cmd_0` | AG | EL | Operador `a || b` seguro. |" in updated
