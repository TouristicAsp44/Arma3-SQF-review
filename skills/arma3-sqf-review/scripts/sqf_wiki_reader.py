"""Conector autónomo de consulta offline a la base de conocimiento BIKI (a3ref).

Proporciona resolución determinista en dos pasos para comandos y funciones SQF,
consulta primaria sobre SQLite + FTS5, cadena de resolución agnóstica de 4 niveles
para base SQLite / caché offline, modo degradado explícito SIN_REPLICA con fallback
controlado a references/wiki-cache.md, caché en proceso de alta velocidad para
linters y subagentes, y utilidades CLI con formateo sintético (< 200 tokens) y
volcado exhaustivo (--full).
"""

from __future__ import annotations

import argparse
import copy
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

# ==============================================================================
# RESOLUCIÓN DE RUTA E IMPORTACIÓN DE MÓDULOS (D10):
# Este módulo reside en 'skills/arma3-sqf-review/scripts/'. Cuando es ejecutado
# como script o importado desde la raíz del plugin, subdirectorios o arnés de
# pruebas, asegura la inclusión de su directorio contenedor en 'sys.path' para
# permitir la resolución directa de sus módulos hermanos.
# ==============================================================================
_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

_PLUGIN_ROOT = _SCRIPT_DIR.parents[2] if len(_SCRIPT_DIR.parents) >= 3 else _SCRIPT_DIR.parent
_SKILL_DIR = _SCRIPT_DIR.parent
_WIKI_CACHE_FILE = _SKILL_DIR / "references" / "wiki-cache.md"
_DATA_ENV_VARS = ("SQF_WIKI_DATA_PATH", "A3REF_WIKI_PATH", "A3REF_DATA_DIR", "SQF_WIKI_DATA_DIR")


def _warn(msg: str) -> None:
    print(f"[WARN sqf_wiki_reader] {msg}", file=sys.stderr)


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def split_markdown_row(line: str) -> list[str]:
    """Divide una fila Markdown por '|' respetando escapes '\\|' y tramos entre backticks."""
    stripped = line.strip()
    if stripped.startswith("|"):
        stripped = stripped[1:]
    if stripped.endswith("|") and not stripped.endswith("\\|"):
        stripped = stripped[:-1]

    cells: list[str] = []
    current: list[str] = []
    in_backticks = False
    i = 0
    n = len(stripped)
    while i < n:
        ch = stripped[i]
        if ch == "\\" and i + 1 < n and stripped[i + 1] == "|":
            current.append("\\|")
            i += 2
            continue
        if ch == "`":
            in_backticks = not in_backticks
            current.append(ch)
        elif ch == "|" and not in_backticks:
            cells.append("".join(current).strip())
            current = []
        else:
            current.append(ch)
        i += 1
    cells.append("".join(current).strip())
    return cells


def _discover_default_wiki_path() -> Path:
    """Descubre dinámicamente la ubicación de los datos de la wiki por proximidad o estándar de usuario.

    Orden de precedencia:
      1) ``--wiki-path`` (argumento CLI, aplicado en :func:`resolve_wiki_root`).
      2) Variables de entorno unificadas (``SQF_WIKI_DATA_PATH``, ``A3REF_WIKI_PATH``,
         ``A3REF_DATA_DIR``, ``SQF_WIKI_DATA_DIR``).
      3) Candidatos por proximidad y estándar de usuario.
      4) Fallback empaquetado junto al paquete de la skill.
    """
    plugin_root = _PLUGIN_ROOT
    for env_name in _DATA_ENV_VARS:
        env_path = os.environ.get(env_name)
        if env_path:
            p_env = Path(env_path).expanduser()
            if p_env.is_dir() and ((p_env / "syntax.json").exists() or (p_env / "commands.json").exists()):
                return p_env
    candidates = [
        plugin_root.parent / "Wiki" / "data",
        plugin_root.parent / "wiki" / "data",
        plugin_root / "data",
        Path.home() / ".a3ref" / "data",
        Path.home() / ".gemini" / "wiki" / "data",
    ]
    for candidate in candidates:
        if candidate.is_dir() and (candidate / "syntax.json").exists():
            return candidate
    return plugin_root / "data"


def __getattr__(name: str) -> Any:
    # Diferir descubrimiento de ruta para evitar I/O en tiempo de importación
    if name == "DEFAULT_WIKI_PATH":
        return _discover_default_wiki_path()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# Cachés indexadas por ruta canónica resuelta (D3)
_syntax_caches: dict[str, dict[str, Any]] = {}
_index_caches: dict[str, dict[str, Any]] = {}
_index_by_lower_caches: dict[str, dict[str, list[dict[str, Any]]]] = {}
_commands_caches: dict[str, dict[str, dict[str, Any]]] = {}
_functions_caches: dict[str, dict[str, dict[str, Any]]] = {}
_db_connections: dict[str, sqlite3.Connection] = {}
_wiki_cache_data: dict[str, dict[str, Any]] | None = None


def clear_caches() -> None:
    """Limpia todas las cachés en memoria del conector y cierra conexiones SQLite."""
    global _wiki_cache_data
    _syntax_caches.clear()
    _index_caches.clear()
    _index_by_lower_caches.clear()
    _commands_caches.clear()
    _functions_caches.clear()
    _wiki_cache_data = None
    for key, conn in list(_db_connections.items()):
        try:
            conn.close()
        except sqlite3.Error as exc:
            _warn(f"Error al cerrar conexión SQLite '{key}': {exc}")
    _db_connections.clear()


def get_wiki_cache_path() -> Path:
    """Resuelve la ruta a references/wiki-cache.md de forma CWD-independiente."""
    candidates = [
        _WIKI_CACHE_FILE,
        _SKILL_DIR.parent / "references" / "wiki-cache.md",
    ]
    if len(_SCRIPT_DIR.parents) >= 3:
        candidates.append(_SCRIPT_DIR.parents[2] / "skills" / "arma3-sqf-review" / "references" / "wiki-cache.md")
    for c in candidates:
        if c.is_file():
            return c
    return _WIKI_CACHE_FILE


def load_wiki_cache_md(cache_path: Path | None = None) -> dict[str, dict[str, Any]]:
    """Carga y parsea la tabla de comandos clave de references/wiki-cache.md para el modo degradado SIN_REPLICA."""
    global _wiki_cache_data
    if _wiki_cache_data is not None and cache_path is None:
        return _wiki_cache_data

    target = cache_path or get_wiki_cache_path()
    entries: dict[str, dict[str, Any]] = {}
    if not target.is_file():
        if cache_path is None:
            _wiki_cache_data = entries
        return entries

    try:
        text = target.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        _warn(f"No se pudo leer wiki-cache.md en '{target}': {exc}")
        if cache_path is None:
            _wiki_cache_data = entries
        return entries

    for line in text.splitlines():
        stripped = line.strip()
        if (
            not stripped.startswith("|")
            or re.match(r"^\|[-:\s|]+\|?$", stripped)
            or stripped.startswith("| Comando")
        ):
            continue
        parts = split_markdown_row(stripped)
        if len(parts) >= 8:
            cmd = parts[0].replace("\x60", "").strip()
            syntax = parts[1].replace("\x60", "").strip()
            arg = parts[2]
            efe = parts[3]
            nota = parts[4]
            url = parts[5]
            estado = parts[6]
            consultado = parts[7]
            fuente = parts[8] if len(parts) > 8 else ""
        elif len(parts) >= 4:
            cmd = parts[0].replace("\x60", "").strip()
            arg = parts[1]
            efe = parts[2]
            nota = parts[3]
            syntax = ""
            if nota.startswith("\x60") and "\x60" in nota[1:]:
                end_bt = nota.find("\x60", 1)
                candidate_sig = nota[1:end_bt].strip()
                if cmd.lower() in candidate_sig.lower():
                    syntax = candidate_sig
            url = f"https://community.bistudio.com/wiki/{cmd}"
            estado = "SIN_REPLICA"
            consultado = ""
            fuente = "wiki-cache.md"
        else:
            continue

        if not cmd:
            continue

        arg_locality = "global" if "AG" in arg else ("local" if "AL" in arg else None)
        eff_locality = "global" if "EG" in efe else ("local" if "EL" in efe else None)
        server_exec = "Servidor" in arg or "Servidor" in efe

        entry = {
            "canonical_name": cmd,
            "name": cmd,
            "syntax": [
                {
                    "syntax": syntax,
                    "params": [],
                    "returns": {"type": "Nothing | Any", "description": ""},
                }
            ] if syntax else [],
            "signature": syntax,
            "locality": {
                "argument": arg_locality,
                "effect": eff_locality,
                "arg": arg,
                "effect_raw": efe,
                "server_exec": server_exec,
            },
            "arg": arg,
            "effect": efe,
            "summary": nota,
            "description": nota,
            "notes": nota,
            "url": url,
            "status": "ok",
            "verification_status": estado,
            "version": "versión no disponible en wiki-cache",
            "consulted": consultado,
            "source": fuente,
            "type": "command",
            "mode": "SIN_REPLICA",
        }
        entries[cmd.lower()] = entry

    if cache_path is None:
        _wiki_cache_data = entries
    return entries


def get_db_resolution_level(
    db_path: str | Path | None = None,
    data_dir: Path | None = None,
) -> tuple[int, str, Path | None]:
    """Determina el nivel de resolución agnóstica de 4 niveles para la base de datos SQLite."""
    if db_path:
        p = Path(db_path).expanduser()
        if p.is_file():
            return (0, "EXPLICIT_DB_PATH", p)

    if data_dir is not None:
        p_data = Path(data_dir)
        if p_data.is_file() and p_data.suffix.lower() == ".db":
            return (0, "DATA_DIR_IS_DB", p_data)
        if (p_data / "arma3_wiki.db").is_file():
            return (0, "DATA_DIR_CONTAINS_DB", p_data / "arma3_wiki.db")
        # Si data_dir se especificó explícitamente pero no contiene DB,
        # respetar contención estricta para pruebas de aislamiento
        return (0, "DATA_DIR_NO_DB", None)

    # Nivel 1: Variable de entorno SQF_WIKI_DB_PATH
    env_path = os.environ.get("SQF_WIKI_DB_PATH")
    if env_path:
        p = Path(env_path).expanduser()
        if p.is_file():
            return (1, "SQF_WIKI_DB_PATH", p)

    # Nivel 2: Ruta local ./arma3_wiki.db o estándar de usuario ~/.a3ref/arma3_wiki.db
    local_candidates = [
        Path.cwd() / "arma3_wiki.db",
        _SCRIPT_DIR / "arma3_wiki.db",
        _PLUGIN_ROOT / "arma3_wiki.db",
    ]
    for cand in local_candidates:
        if cand.is_file():
            return (2, "LOCAL_DB", cand)

    default_user_db = Path.home() / ".a3ref" / "arma3_wiki.db"
    if default_user_db.is_file():
        return (2, "USER_HOME_DB", default_user_db)

    # Nivel 3: Caché de contenedor (A3REF_CACHE_DIR / CLAUDE_A3REF_CACHE / ruta convencional)
    container_env = os.environ.get("A3REF_CACHE_DIR")
    claude_fallback_env = os.environ.get("CLAUDE_A3REF_CACHE")
    if claude_fallback_env:
        claude_db = Path(claude_fallback_env).expanduser()
    elif container_env:
        claude_db = Path(container_env).expanduser() / "arma3_wiki.db"
    else:
        claude_db = Path(os.sep + "home") / "claude" / "a3ref_cache" / "arma3_wiki.db"
    if claude_db.is_file():
        return (3, "CLAUDE_CONTAINER_DB", claude_db)

    # Nivel 4: Sin réplica SQLite local/contenedor (modo degradado SIN_REPLICA)
    return (4, "SIN_REPLICA", None)


def resolve_wiki_db(
    db_path: str | Path | None = None,
    data_dir: Path | None = None,
) -> Path | None:
    """Resuelve la ruta a la base de datos SQLite aplicando la cadena agnóstica de 4 niveles."""
    _tier, _label, resolved = get_db_resolution_level(db_path, data_dir)
    return resolved


def is_degraded_mode(data_dir: Path | None = None, db_path: Path | None = None) -> bool:
    """Indica si el conector está operando en Nivel 4 (modo degradado SIN_REPLICA)."""
    db = resolve_wiki_db(db_path, data_dir)
    if db:
        return False
    root = resolve_wiki_root(data_dir)
    if (root / "syntax.json").exists() or (root / "commands.json").exists():
        return False
    return True


def _get_db_connection(db_file: Path) -> sqlite3.Connection:
    resolved = db_file.resolve()
    key = str(resolved)
    conn = _db_connections.get(key)
    if conn is None:
        uri_base = resolved.as_uri()
        ro_uri = f"{uri_base}?mode=ro"
        try:
            conn = sqlite3.connect(ro_uri, uri=True)
        except sqlite3.OperationalError:
            conn = sqlite3.connect(f"{uri_base}?mode=ro&immutable=1", uri=True)
        conn.row_factory = sqlite3.Row
        _db_connections[key] = conn
    return conn


def resolve_wiki_root(override_path: str | Path | None = None) -> Path:
    """Resuelve la ruta a los datos de la wiki por jerarquía estricta (D6)."""
    if override_path:
        return Path(override_path).expanduser()
    for env_var in _DATA_ENV_VARS:
        env_val = os.environ.get(env_var)
        if env_val:
            p_env = Path(env_val).expanduser()
            if p_env.is_dir() and ((p_env / "syntax.json").exists() or (p_env / "commands.json").exists()):
                return p_env
    return _discover_default_wiki_path()


def get_data_git_sha(data_dir: Path | None = None, db_path: Path | None = None) -> str:
    """Obtiene en tiempo de ejecución el commit SHA de la réplica offline data o de la DB."""
    db = resolve_wiki_db(db_path, data_dir)
    if db:
        try:
            conn = _get_db_connection(db)
            row = conn.execute("SELECT value FROM meta WHERE key = 'dataset_git_sha'").fetchone()
            if row and row["value"]:
                return str(row["value"])
        except sqlite3.Error as exc:
            _warn(f"No se pudo leer dataset_git_sha desde '{db}': {exc}")

    target_dir = resolve_wiki_root(data_dir)
    if not target_dir.exists():
        if data_dir is None and is_degraded_mode(data_dir, db_path):
            return "NO_VERIFICADO (modo SIN_REPLICA)"
        return f"NO_VERIFICADO (directorio no existe: {target_dir})"
    try:
        res = subprocess.run(
            ["git", "-C", str(target_dir), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except (subprocess.SubprocessError, OSError) as exc:
        _warn(f"No se pudo obtener commit Git en '{target_dir}': {exc}")
    return "NO_VERIFICADO"


def get_dataset_updated_timestamp(data_dir: Path | None = None, db_path: Path | None = None) -> str:
    """Obtiene el valor de la clave 'updated' de syntax.json o de la DB."""
    db = resolve_wiki_db(db_path, data_dir)
    if db:
        try:
            conn = _get_db_connection(db)
            row = conn.execute("SELECT value FROM meta WHERE key = 'dataset_updated'").fetchone()
            if row and row["value"]:
                return str(row["value"])
        except sqlite3.Error as exc:
            _warn(f"No se pudo leer dataset_updated desde '{db}': {exc}")

    syn = load_syntax(data_dir)
    if syn and "updated" in syn:
        return str(syn["updated"])
    return "NO_VERIFICADO"


def get_dataset_sha(data_dir: Path | None = None, db_path: Path | None = None) -> str:
    """Obtiene el hash SHA256 del dataset desde meta en la DB o NO_VERIFICADO."""
    db = resolve_wiki_db(db_path, data_dir)
    if db:
        try:
            conn = _get_db_connection(db)
            row = conn.execute("SELECT value FROM meta WHERE key = 'dataset_sha'").fetchone()
            if row and row["value"]:
                return str(row["value"])
        except sqlite3.Error as exc:
            _warn(f"No se pudo leer dataset_sha desde '{db}': {exc}")
    return "NO_VERIFICADO"


def _cache_key(root: Path) -> str:
    return str(root)


def load_syntax(data_dir: Path | None = None) -> dict[str, Any]:
    """Carga syntax.json con caché en memoria indexada por ruta resuelta (D3)."""
    root = resolve_wiki_root(data_dir)
    key = _cache_key(root)
    if key in _syntax_caches:
        return _syntax_caches[key]

    target = root / "syntax.json"
    if not target.exists():
        _syntax_caches[key] = {}
        return {}
    with open(target, encoding="utf-8") as f:
        data = json.load(f)
    _syntax_caches[key] = data
    return data


def load_index(data_dir: Path | None = None) -> dict[str, Any]:
    """Carga index.json en memoria y construye el índice por nombre en minúsculas (D3)."""
    root = resolve_wiki_root(data_dir)
    key = _cache_key(root)
    if key in _index_caches:
        return _index_caches[key]

    target = root / "index.json"
    if not target.exists():
        _index_caches[key] = {}
        _index_by_lower_caches[key] = {}
        return {}
    with open(target, encoding="utf-8") as f:
        data = json.load(f)
    by_lower: dict[str, list[dict[str, Any]]] = {}
    items = data.get("items", []) if isinstance(data, dict) else data
    for item in items:
        name_lower = str(item.get("name", "")).lower()
        by_lower.setdefault(name_lower, []).append(item)
    _index_caches[key] = data
    _index_by_lower_caches[key] = by_lower
    return data


def _ensure_commands_loaded(data_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """Carga commands.json en caché por nombre en minúsculas (D3, D5)."""
    root = resolve_wiki_root(data_dir)
    key = _cache_key(root)
    if key in _commands_caches:
        return _commands_caches[key]

    target = root / "commands.json"
    cmd_map: dict[str, dict[str, Any]] = {}
    if not target.exists():
        _commands_caches[key] = cmd_map
        return cmd_map
    with open(target, encoding="utf-8") as f:
        raw = json.load(f)
    items = raw.get("items", []) if isinstance(raw, dict) else raw
    for it in items:
        name = it.get("name", "")
        name_lower = name.lower()
        status = it.get("status", "ok")
        version = it.get("arma3_since") or it.get("since") or "versión no disponible en el snapshot"
        url = it.get("url") or f"https://community.bistudio.com/wiki/{name} (NO_VERIFICADO: url ausente en snapshot)"
        locality = it.get("locality", {})
        enriched = dict(it)
        enriched["canonical_name"] = name
        enriched["status"] = status
        enriched["version"] = version
        enriched["url"] = url
        enriched["locality"] = locality
        cmd_map[name_lower] = enriched
    _commands_caches[key] = cmd_map
    return cmd_map


def _ensure_functions_loaded(data_dir: Path | None = None) -> dict[str, dict[str, Any]]:
    """Carga functions.json en caché por nombre en minúsculas (D3, D5)."""
    root = resolve_wiki_root(data_dir)
    key = _cache_key(root)
    if key in _functions_caches:
        return _functions_caches[key]

    target = root / "functions.json"
    fn_map: dict[str, dict[str, Any]] = {}
    if not target.exists():
        _functions_caches[key] = fn_map
        return fn_map
    with open(target, encoding="utf-8") as f:
        raw = json.load(f)
    items = raw.get("items", []) if isinstance(raw, dict) else raw
    for it in items:
        name = it.get("name", "")
        name_lower = name.lower()
        status = it.get("status", "ok")
        version = it.get("arma3_since") or it.get("since") or "versión no disponible en el snapshot"
        url = it.get("url") or f"https://community.bistudio.com/wiki/{name} (NO_VERIFICADO: url ausente en snapshot)"
        enriched = dict(it)
        enriched["canonical_name"] = name
        enriched["status"] = status
        enriched["version"] = version
        enriched["url"] = url
        fn_map[name_lower] = enriched
    _functions_caches[key] = fn_map
    return fn_map


def _db_lookup_syntax_symbol(db_path: Path, token: str) -> dict[str, Any] | None:
    """Resolución en dos pasos desde la base de datos SQLite."""
    if not token or not token.strip():
        return None
    t_lower = token.strip().lower()
    conn = _get_db_connection(db_path)
    cur = conn.cursor()

    sym_rows = cur.execute(
        "SELECT key, kind, name, forms_json, status, syntax_json, operator, replaced_by_json "
        "FROM symbols WHERE key = ? ORDER BY CASE kind WHEN 'command' THEN 0 WHEN 'function' THEN 1 ELSE 2 END",
        (t_lower,),
    ).fetchall()
    if not sym_rows:
        return None
    sym_row = sym_rows[0]

    syn_kind = sym_row["kind"]
    syn_name = sym_row["name"]
    syn_status = sym_row["status"]
    syn_replaced_by = json.loads(sym_row["replaced_by_json"]) if sym_row["replaced_by_json"] else None

    idx_rows = cur.execute(
        "SELECT name, type, summary, arma3_since, locality_json, status, aliases_json FROM index_items WHERE name_lower = ?",
        (t_lower,),
    ).fetchall()

    chosen = None
    if syn_kind == "command":
        for r in idx_rows:
            if r["type"] == "command":
                chosen = r
                break
    if not chosen and syn_kind == "function":
        for r in idx_rows:
            if r["type"] == "function":
                chosen = r
                break
    if not chosen:
        for r in idx_rows:
            if r["type"] in ("command", "function"):
                chosen = r
                break

    canonical_name = chosen["name"] if chosen else syn_name
    status = syn_status or (chosen["status"] if chosen else "ok")
    version = chosen["arma3_since"] if (chosen and chosen["arma3_since"]) else None
    version_str = version if version else "versión no disponible en el snapshot"
    item_type = chosen["type"] if chosen else syn_kind
    replaced_by = syn_replaced_by

    url = None
    if syn_kind == "command" or item_type == "command":
        c_row = cur.execute("SELECT url, doc_json FROM commands WHERE name_lower = ?", (canonical_name.lower(),)).fetchone()
        if c_row:
            if c_row["url"]:
                url = c_row["url"]
            if not replaced_by and c_row["doc_json"]:
                doc = json.loads(c_row["doc_json"])
                replaced_by = doc.get("replaced_by")
    if not url and (syn_kind == "function" or item_type == "function"):
        f_row = cur.execute("SELECT url, doc_json FROM functions WHERE name_lower = ?", (canonical_name.lower(),)).fetchone()
        if f_row:
            if f_row["url"]:
                url = f_row["url"]
            if not replaced_by and f_row["doc_json"]:
                doc = json.loads(f_row["doc_json"])
                replaced_by = doc.get("replaced_by")

    if not url:
        url = f"https://community.bistudio.com/wiki/{canonical_name} (NO_VERIFICADO: url ausente en snapshot)"

    return {
        "canonical_name": canonical_name,
        "status": status,
        "version": version_str,
        "replaced_by": replaced_by,
        "url": url,
        "type": item_type,
    }


def lookup_syntax_symbol(
    token: str,
    data_dir: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Resolución en dos pasos con desempate por tipo (command > topic, function > topic) y URL oficial (D5)."""
    if not token or not token.strip():
        return None

    db = resolve_wiki_db(db_path, data_dir)
    if db:
        try:
            # Si la DB se consultó con éxito y no existe el símbolo, devolver None sin contaminar desde wiki-cache.md
            return _db_lookup_syntax_symbol(db, token)
        except (sqlite3.Error, json.JSONDecodeError, KeyError, OSError) as exc:
            _warn(f"Fallo consultando símbolo '{token}' en SQLite '{db}': {exc}")

    t_lower = token.strip().lower()

    # Paso 1: Comprobar presencia en syntax.json
    try:
        syn = load_syntax(data_dir)
    except (OSError, json.JSONDecodeError) as exc:
        _warn(f"Fallo leyendo syntax.json: {exc}")
        syn = {}
    if not syn:
        if data_dir is not None:
            return None

        # Nivel 4: Modo degradado SIN_REPLICA consultando references/wiki-cache.md
        wcache = load_wiki_cache_md()
        hit = wcache.get(t_lower)
        if hit:
            return {
                "canonical_name": hit["canonical_name"],
                "status": hit["status"],
                "version": hit["version"],
                "replaced_by": None,
                "url": hit["url"],
                "type": "command",
                "mode": "SIN_REPLICA",
                "verification_status": hit.get("verification_status", "SIN_REPLICA"),
            }
        return None

    syn_cmd = syn.get("commands", {}).get(t_lower)
    syn_fn = syn.get("functions", {}).get(t_lower)
    if not syn_cmd and not syn_fn:
        return None

    syn_data = syn_cmd or syn_fn

    # Paso 2: Desempate y grafía canónica desde index.json
    root = resolve_wiki_root(data_dir)
    key = _cache_key(root)
    idx = load_index(data_dir)
    if not idx:
        return None
    candidates = _index_by_lower_caches.get(key, {}).get(t_lower, [])
    if not candidates:
        items = idx.get("items", []) if isinstance(idx, dict) else idx
        for it in items:
            if str(it.get("name", "")).lower() == t_lower:
                candidates.append(it)

    chosen = None
    if syn_cmd:
        for c in candidates:
            if c.get("type") == "command":
                chosen = c
                break
    if not chosen and syn_fn:
        for c in candidates:
            if c.get("type") == "function":
                chosen = c
                break
    if not chosen:
        for c in candidates:
            if c.get("type") in ("command", "function"):
                chosen = c
                break

    raw_canonical = chosen.get("name") if chosen else syn_data.get("name", token.strip())
    canonical_name = raw_canonical if isinstance(raw_canonical, str) and raw_canonical else token.strip()
    status = syn_data.get("status") or (chosen.get("status") if chosen else "ok")
    replaced_by = syn_data.get("replaced_by") or (chosen.get("replaced_by") if chosen else None)
    version = (chosen.get("arma3_since") or chosen.get("since")) if chosen else None
    version_str = version if version else "versión no disponible en el snapshot"
    item_type = chosen.get("type") if chosen else ("command" if syn_cmd else "function")

    # Tomar la URL oficial del registro oficial de commands o functions (D5)
    rec = get_command(canonical_name, data_dir) if syn_cmd else get_function(canonical_name, data_dir)
    if not rec:
        rec = get_command(canonical_name, data_dir) or get_function(canonical_name, data_dir)

    if rec and rec.get("url"):
        url = rec["url"]
    elif chosen and chosen.get("url"):
        url = chosen["url"]
    elif syn_data and syn_data.get("url"):
        url = syn_data["url"]
    else:
        url = f"https://community.bistudio.com/wiki/{canonical_name} (NO_VERIFICADO: url ausente en snapshot)"

    return {
        "canonical_name": canonical_name,
        "status": status,
        "version": version_str,
        "replaced_by": replaced_by,
        "url": url,
        "type": item_type,
    }


def get_command(
    name: str,
    data_dir: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Consulta detallada en base de datos SQLite, commands.json o caché wiki-cache.md (Nivel 4)."""
    if not name or not name.strip():
        return None

    db = resolve_wiki_db(db_path, data_dir)
    if db:
        try:
            conn = _get_db_connection(db)
            row = conn.execute(
                "SELECT doc_json FROM commands WHERE name_lower = ?",
                (name.strip().lower(),),
            ).fetchone()
            if row and row["doc_json"]:
                it = json.loads(row["doc_json"])
                cname = it.get("name", "")
                status = it.get("status", "ok")
                version = it.get("arma3_since") or it.get("since") or "versión no disponible en el snapshot"
                url = it.get("url") or f"https://community.bistudio.com/wiki/{cname} (NO_VERIFICADO: url ausente en snapshot)"
                locality = it.get("locality", {})
                enriched = dict(it)
                enriched["canonical_name"] = cname
                enriched["status"] = status
                enriched["version"] = version
                enriched["url"] = url
                enriched["locality"] = locality
                return enriched
            return None
        except (sqlite3.Error, json.JSONDecodeError, KeyError, OSError) as exc:
            _warn(f"Fallo consultando comando '{name}' en SQLite '{db}': {exc}")

    cache = _ensure_commands_loaded(data_dir)
    hit = cache.get(name.strip().lower())
    if hit:
        return copy.deepcopy(hit)

    if data_dir is not None:
        return None

    wcache = load_wiki_cache_md()
    fallback_hit = wcache.get(name.strip().lower())
    return copy.deepcopy(fallback_hit) if fallback_hit else None


def get_function(
    name: str,
    data_dir: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Consulta detallada en base de datos SQLite o functions.json."""
    if not name or not name.strip():
        return None

    db = resolve_wiki_db(db_path, data_dir)
    if db:
        try:
            conn = _get_db_connection(db)
            row = conn.execute(
                "SELECT doc_json FROM functions WHERE name_lower = ?",
                (name.strip().lower(),),
            ).fetchone()
            if row and row["doc_json"]:
                it = json.loads(row["doc_json"])
                cname = it.get("name", "")
                status = it.get("status", "ok")
                version = it.get("arma3_since") or it.get("since") or "versión no disponible en el snapshot"
                url = it.get("url") or f"https://community.bistudio.com/wiki/{cname} (NO_VERIFICADO: url ausente en snapshot)"
                enriched = dict(it)
                enriched["canonical_name"] = cname
                enriched["status"] = status
                enriched["version"] = version
                enriched["url"] = url
                return enriched
            return None
        except (sqlite3.Error, json.JSONDecodeError, KeyError, OSError) as exc:
            _warn(f"Fallo consultando función '{name}' en SQLite '{db}': {exc}")

    cache = _ensure_functions_loaded(data_dir)
    hit = cache.get(name.strip().lower())
    return copy.deepcopy(hit) if hit else None


def get_topic(
    title: str,
    data_dir: Path | None = None,
    db_path: Path | None = None,
) -> dict[str, Any] | None:
    """Lectura puntual bajo demanda en base de datos SQLite o topics.json."""
    if not title or not title.strip():
        return None

    db = resolve_wiki_db(db_path, data_dir)
    if db:
        try:
            conn = _get_db_connection(db)
            t_low = title.strip().lower()
            row = conn.execute(
                "SELECT doc_json FROM topics WHERE title_lower = ? OR LOWER(name) = ?",
                (t_low, t_low),
            ).fetchone()
            if row and row["doc_json"]:
                return json.loads(row["doc_json"])
            return None
        except (sqlite3.Error, json.JSONDecodeError, KeyError, OSError) as exc:
            _warn(f"Fallo consultando tópico '{title}' en SQLite '{db}': {exc}")

    root = resolve_wiki_root(data_dir)
    target = root / "topics.json"
    if not target.exists():
        return None
    target_low = title.strip().lower()
    with open(target, encoding="utf-8") as f:
        raw = json.load(f)
    items = raw.get("items", []) if isinstance(raw, dict) else raw
    match = None
    for it in items:
        t_name = str(it.get("title") or it.get("name") or "").lower()
        if t_name == target_low:
            match = copy.deepcopy(it)
            break
    return match


def search_wiki(
    query: str,
    data_dir: Path | None = None,
    db_path: Path | None = None,
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Búsqueda de texto completo sobre SQLite FTS5 (con fallback LIKE escapado y SIN_REPLICA)."""
    if not query or not query.strip():
        return []

    query_text = query.strip()
    db = resolve_wiki_db(db_path, data_dir)
    if db:
        try:
            conn = _get_db_connection(db)
            cur = conn.cursor()
            meta = dict(cur.execute("SELECT key, value FROM meta").fetchall())
            fts_enabled = meta.get("fts_enabled") == "1"
            results: list[dict[str, Any]] = []

            if fts_enabled:
                safe_query = " ".join(f'"{w}"' for w in query_text.replace('"', "").split() if w)
                if safe_query:
                    sql = """
                    SELECT kind, name, title, summary, description
                    FROM wiki_fts
                    WHERE wiki_fts MATCH ?
                    ORDER BY rank
                    LIMIT ?
                    """
                    try:
                        for r in cur.execute(sql, (safe_query, limit)).fetchall():
                            results.append({
                                "kind": r["kind"],
                                "name": r["name"],
                                "title": r["title"],
                                "summary": r["summary"],
                                "description": r["description"][:120] if r["description"] else "",
                            })
                    except sqlite3.OperationalError as exc:
                        _warn(f"Consulta FTS5 falló en '{db}', usando fallback LIKE: {exc}")
                        fts_enabled = False

            if not fts_enabled or not results:
                pattern = f"%{_escape_like(query_text)}%"
                cmd_limit = max(1, (limit * 3) // 5)
                fn_limit = max(1, limit - cmd_limit)
                for r in cur.execute(
                    "SELECT name, title, description FROM commands "
                    "WHERE name LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\' LIMIT ?",
                    (pattern, pattern, pattern, cmd_limit),
                ).fetchall():
                    results.append({
                        "kind": "command",
                        "name": r["name"],
                        "title": r["title"],
                        "summary": "",
                        "description": r["description"][:120] if r["description"] else "",
                    })
                for r in cur.execute(
                    "SELECT name, title, description FROM functions "
                    "WHERE name LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\' LIMIT ?",
                    (pattern, pattern, pattern, fn_limit),
                ).fetchall():
                    results.append({
                        "kind": "function",
                        "name": r["name"],
                        "title": r["title"],
                        "summary": "",
                        "description": r["description"][:120] if r["description"] else "",
                    })
            return results[:limit]
        except (sqlite3.Error, KeyError, OSError) as exc:
            _warn(f"Fallo ejecutando búsqueda '{query_text}' en SQLite '{db}': {exc}")

    if data_dir is not None:
        return []

    if is_degraded_mode(data_dir, db_path):
        q_low = query_text.lower()
        hits: list[dict[str, Any]] = []
        for entry in load_wiki_cache_md().values():
            haystack = f"{entry.get('name', '')} {entry.get('signature', '')} {entry.get('summary', '')}".lower()
            if q_low in haystack:
                hits.append({
                    "kind": "command",
                    "name": entry["canonical_name"],
                    "title": entry["canonical_name"],
                    "summary": entry.get("summary", ""),
                    "description": entry.get("description", "")[:120],
                    "mode": "SIN_REPLICA",
                })
        return hits[:limit]

    return []


def update_wiki(data_dir: Path | None = None, include_parent: bool = False) -> tuple[bool, str]:
    """Sincronización git pull con timeout de 30s, verificación de repositorio limpio y captura explícita.

    Por defecto sincroniza únicamente `root`; `include_parent=True` permite sincronizar también `root.parent`.
    """
    root = resolve_wiki_root(data_dir)
    if not root.exists():
        return False, f"NO_VERIFICADO: Directorio de datos no existe: {root}"

    repos_to_sync = [root, root.parent] if include_parent else [root]
    messages: list[str] = []
    for r in repos_to_sync:
        git_dir = r / ".git"
        if not git_dir.exists() and not (r.parent / ".git").exists():
            return False, f"Directorio {r.name} no contiene repositorio git (.git ausente)."

        try:
            res_stat = subprocess.run(
                ["git", "-C", str(r), "status", "--porcelain"],
                capture_output=True,
                text=True,
                check=False,
                timeout=30,
            )
            if res_stat.returncode != 0:
                return False, f"Error al verificar estado de git en {r.name}: {res_stat.stderr.strip()}"
            if res_stat.stdout.strip():
                return False, f"Repositorio sucio en {r.name}; contiene cambios no confirmados."

            res_pull = subprocess.run(
                ["git", "-C", str(r), "pull", "--ff-only"],
                capture_output=True,
                text=True,
                check=False,
                timeout=30,
            )
            if res_pull.returncode != 0:
                return False, f"Error en git pull en {r.name}: {res_pull.stderr.strip()}"
            messages.append(f"{r.name}: {res_pull.stdout.strip()}")
        except FileNotFoundError:
            return False, "Comando 'git' no encontrado en el sistema; control de versiones no disponible."
        except subprocess.TimeoutExpired:
            return False, f"Tiempo de espera agotado (30s) al sincronizar repositorio {r.name}."
        except (subprocess.SubprocessError, OSError) as e:
            return False, f"Excepción al ejecutar git en {r.name}: {e}"

    return True, " | ".join(messages)


def format_synthetic(info: dict[str, Any]) -> str:
    """Genera un formateo sintético de salida (< 200 tokens) para comandos, funciones o tópicos."""
    item_type = info.get("type", "command")
    name = info.get("canonical_name") or info.get("name") or info.get("title", "Desconocido")
    mode_str = f" [{info['mode']}]" if "mode" in info else ""

    # 1. Firma / Sintaxis
    sig = ""
    syntaxes = info.get("syntax") or info.get("syntaxes")
    syntax_item = None
    if isinstance(syntaxes, list) and syntaxes:
        syntax_item = syntaxes[0]
        if isinstance(syntax_item, dict):
            sig = syntax_item.get("syntax", "")
        else:
            sig = str(syntax_item)
    elif isinstance(syntaxes, str):
        sig = syntaxes
    elif info.get("signature"):
        sig = str(info["signature"])
    if not sig:
        sig = name

    # 2. Localidad AL / AG / EL / EG
    locality = info.get("locality", {})
    arg_val = None
    eff_val = None
    server_exec = False
    if isinstance(locality, dict):
        arg_val = locality.get("argument") or locality.get("arg")
        eff_val = locality.get("effect") or locality.get("effect_raw") or locality.get("eff")
        server_exec = bool(locality.get("server_exec"))
    else:
        arg_val = info.get("arg")
        eff_val = info.get("effect")

    arg_tag = "-"
    if arg_val:
        arg_upper = str(arg_val).strip().upper()
        if "GLOBAL" in arg_upper or arg_upper == "AG":
            arg_tag = "AG"
        elif "LOCAL" in arg_upper or arg_upper == "AL":
            arg_tag = "AL"
        else:
            arg_tag = str(arg_val).strip()

    eff_tag = "-"
    if eff_val:
        eff_upper = str(eff_val).strip().upper()
        if "GLOBAL" in eff_upper or "EG" in eff_upper:
            eff_tag = "EG"
        elif "LOCAL" in eff_upper or "EL" in eff_upper:
            eff_tag = "EL"
        else:
            eff_tag = str(eff_val).strip()
        if server_exec and "Servidor" not in eff_tag:
            eff_tag += " (Servidor)"

    # Fallback a wiki-cache.md si la localidad no está detallada en el snapshot
    if (arg_tag == "-" or eff_tag == "-") and name:
        wc_entry = load_wiki_cache_md().get(name.lower())
        if wc_entry:
            if arg_tag == "-" and wc_entry.get("arg"):
                arg_tag = wc_entry["arg"]
            if eff_tag == "-" and wc_entry.get("effect"):
                eff_tag = wc_entry["effect"]

    # 3. Retorno
    ret_str = "N/A"
    if syntax_item and isinstance(syntax_item, dict) and "returns" in syntax_item:
        returns = syntax_item["returns"]
        if isinstance(returns, dict):
            ret_str = returns.get("type_expr") or returns.get("type") or returns.get("description") or "N/A"
        elif returns:
            ret_str = str(returns)
    elif "returns" in info:
        returns = info["returns"]
        if isinstance(returns, dict):
            ret_str = returns.get("type_expr") or returns.get("type") or "N/A"
        elif returns:
            ret_str = str(returns)
    if len(ret_str) > 80:
        ret_str = ret_str[:77] + "..."

    # 4. Versión y estado
    version = info.get("version") or info.get("arma3_since") or info.get("since") or "N/A"
    status = info.get("status", "ok")
    status_str = f" ({status})" if status != "ok" else ""
    if info.get("replaced_by"):
        rep = ", ".join(info["replaced_by"]) if isinstance(info["replaced_by"], list) else str(info["replaced_by"])
        status_str += f" -> Reemplazado por: {rep}"

    # 5. Resumen (< 160 caracteres para asegurar total < 200 tokens)
    raw_summary = info.get("summary") or ""
    if not raw_summary and info.get("description"):
        desc = info["description"]
        if isinstance(desc, list):
            desc = " ".join(str(x) for x in desc)
        first_para = str(desc).split("\n\n")[0].replace("\n", " ").strip()
        raw_summary = first_para
    if not raw_summary and info.get("notes"):
        notes = info["notes"]
        if isinstance(notes, list):
            if notes and isinstance(notes[0], dict):
                raw_summary = notes[0].get("text", "")
            else:
                raw_summary = " ".join(str(x) for x in notes)
        elif isinstance(notes, dict):
            raw_summary = notes.get("text", "")
        else:
            raw_summary = str(notes)
    elif not raw_summary and info.get("markdown"):
        first_para = str(info["markdown"]).split("\n\n")[0].replace("\n", " ").strip()
        raw_summary = first_para
    if not raw_summary:
        raw_summary = "Sin descripción disponible."
    summary = " ".join(str(raw_summary).split())
    if len(summary) > 160:
        summary = summary[:157] + "..."

    url = info.get("url", "")

    lines = [
        f"Comando: {name} ({item_type}){mode_str}",
        f"Firma: {sig}",
        f"Localidad: Arg: {arg_tag} | Efe: {eff_tag}",
        f"Retorno: {ret_str}",
        f"Versión: {version}{status_str}",
        f"Resumen: {summary}",
    ]
    if url:
        lines.append(f"URL: {url}")
    return "\n".join(lines)


def _has_valid_a3ref_dataset(data_dir: Path, db_path: Path | None = None) -> bool:
    """Comprueba si data_dir (o db_path) contiene un dataset a3ref válido."""
    if resolve_wiki_db(db_path, data_dir) is not None:
        return True
    return any(
        (data_dir / fname).is_file()
        for fname in ("syntax.json", "commands.json", "topics.json", "functions.json")
    )


def _report_not_found(
    data_path: Path | None,
    db_path: Path | None,
    degraded_msg: str,
    normal_msg: str,
) -> None:
    """Emite en stderr el diagnóstico veraz ante ausencia de resultados."""
    if data_path is not None:
        if not _has_valid_a3ref_dataset(data_path, db_path=db_path):
            print(
                f"NO VERIFICADO: El directorio --wiki-path '{data_path}' no contiene un dataset a3ref válido "
                "(modo aislado; no se consultó wiki-cache.md)",
                file=sys.stderr,
            )
        else:
            print(normal_msg, file=sys.stderr)
    elif is_degraded_mode(data_path, db_path=db_path):
        print(degraded_msg, file=sys.stderr)
    else:
        print(normal_msg, file=sys.stderr)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Lector autónomo de la base de conocimiento BIKI (a3ref)")
    parser.add_argument("--command", type=str, default=None, help="Consultar información de un comando")
    parser.add_argument("--function", type=str, default=None, help="Consultar información de una función")
    parser.add_argument("--topic", type=str, default=None, help="Consultar un tópico de la wiki")
    parser.add_argument("--lookup", type=str, default=None, help="Búsqueda sintáctica en 2 pasos de un símbolo")
    parser.add_argument("--search", type=str, default=None, help="Búsqueda de texto completo FTS5 en la wiki")
    parser.add_argument("--wiki-path", type=str, default=None, help="Ruta personalizada a la carpeta data")
    parser.add_argument("--db-path", type=str, default=None, help="Ruta a la base de datos SQLite arma3_wiki.db")
    parser.add_argument("--update-wiki", "--update", action="store_true", help="Actualizar repositorios git")
    parser.add_argument("--include-parent", action="store_true", help="Con --update-wiki, incluir repositorio padre")
    parser.add_argument("--sha", action="store_true", help="Mostrar commit SHA de la réplica data")
    parser.add_argument("--dataset-sha", action="store_true", help="Mostrar hash SHA256 del dataset")
    parser.add_argument(
        "--full",
        action="store_true",
        help="Volcado exhaustivo completo en JSON (por defecto: salida sintética compacta < 200 tokens)",
    )

    args = parser.parse_args(argv)
    data_path = resolve_wiki_root(args.wiki_path) if args.wiki_path else None
    db_path = Path(args.db_path) if args.db_path else None

    if args.sha:
        print(get_data_git_sha(data_path, db_path=db_path))
        sys.exit(0)

    if args.dataset_sha:
        print(get_dataset_sha(data_path, db_path=db_path))
        sys.exit(0)

    if args.update_wiki:
        ok, msg = update_wiki(data_path, include_parent=args.include_parent)
        if ok:
            print(msg)
            sys.exit(0)
        else:
            print(f"Error al sincronizar wiki: {msg}", file=sys.stderr)
            sys.exit(1)

    if args.command:
        info = get_command(args.command, data_path, db_path=db_path)
        if info:
            if args.full:
                print(json.dumps(info, indent=2, ensure_ascii=False))
            else:
                print(format_synthetic(info))
            sys.exit(0)
        else:
            _report_not_found(
                data_path,
                db_path,
                f"NO VERIFICADO: El comando '{args.command}' no está presente en wiki-cache.md (modo degradado SIN_REPLICA)",
                f"Comando no encontrado: {args.command}",
            )
            sys.exit(1)

    if args.function:
        info = get_function(args.function, data_path, db_path=db_path)
        if info:
            if args.full:
                print(json.dumps(info, indent=2, ensure_ascii=False))
            else:
                print(format_synthetic(info))
            sys.exit(0)
        else:
            _report_not_found(
                data_path,
                db_path,
                f"NO VERIFICADO: La función '{args.function}' no está presente en wiki-cache.md (modo degradado SIN_REPLICA)",
                f"Función no encontrada: {args.function}",
            )
            sys.exit(1)

    if args.topic:
        info = get_topic(args.topic, data_path, db_path=db_path)
        if info:
            if args.full:
                print(json.dumps(info, indent=2, ensure_ascii=False))
            else:
                print(format_synthetic(info))
            sys.exit(0)
        else:
            _report_not_found(
                data_path,
                db_path,
                f"NO VERIFICADO: Tópico '{args.topic}' no disponible (modo degradado SIN_REPLICA)",
                f"Tópico no encontrado: {args.topic}",
            )
            sys.exit(1)

    if args.search:
        hits = search_wiki(args.search, data_path, db_path=db_path)
        if hits:
            print(json.dumps(hits, indent=2, ensure_ascii=False))
            sys.exit(0)
        else:
            _report_not_found(
                data_path,
                db_path,
                f"NO VERIFICADO: Sin coincidencias para '{args.search}' en wiki-cache.md (modo degradado SIN_REPLICA)",
                f"Sin resultados para: {args.search}",
            )
            sys.exit(1)

    if args.lookup:
        info = lookup_syntax_symbol(args.lookup, data_path, db_path=db_path)
        if info:
            if args.full:
                print(json.dumps(info, indent=2, ensure_ascii=False))
            else:
                cname = info.get("canonical_name")
                enriched = None
                if isinstance(cname, str) and cname:
                    enriched = get_command(cname, data_path, db_path=db_path) or get_function(cname, data_path, db_path=db_path)
                to_format = dict(enriched) if enriched else dict(info)
                to_format.update({k: v for k, v in info.items() if v is not None})
                print(format_synthetic(to_format))
            sys.exit(0)
        else:
            _report_not_found(
                data_path,
                db_path,
                f"NO VERIFICADO: El símbolo '{args.lookup}' no está presente en wiki-cache.md (modo degradado SIN_REPLICA)",
                f"Símbolo no identificado: {args.lookup}",
            )
            sys.exit(1)

    parser.print_help()
    sys.exit(2)


if __name__ == "__main__":
    main()

