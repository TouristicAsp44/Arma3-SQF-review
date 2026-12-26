#!/usr/bin/env python3
"""Constructor y gestor determinista de la base de conocimiento SQLite para SQF / BIKI (a3ref).

Genera una base de datos relacional con soporte FTS5 a partir de los datos JSON
de a3ref (commands.json, functions.json, index.json, syntax.json, topics.json).
Utiliza exclusivamente la biblioteca estándar de Python (>= 3.11).
"""

from __future__ import annotations

import sys

# Desactivar generación de bytecode para entornos de solo lectura
sys.dont_write_bytecode = True

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import tempfile
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.1"
SKILL_DIR = Path(__file__).resolve().parent.parent
_DATA_ENV_VARS = ("SQF_WIKI_DATA_PATH", "A3REF_WIKI_PATH", "A3REF_DATA_DIR", "SQF_WIKI_DATA_DIR")
_REQUIRED_JSON_FILES = ("commands.json", "functions.json", "index.json", "syntax.json", "topics.json")


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def is_writable_dir(directory: Path) -> bool:
    """Verifica si un directorio tiene permisos efectivos de escritura sin dejar residuos."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".write_probe_{os.getpid()}_{time.time_ns()}.tmp"
        probe.touch()
        probe.unlink()
        return True
    except OSError:
        return False


def get_container_cache_dir() -> Path:
    """Retorna la ruta de caché en contenedor si está disponible vía entorno o convención."""
    env_dir = os.environ.get("A3REF_CACHE_DIR")
    if env_dir:
        return Path(env_dir)
    claude_cache = os.environ.get("CLAUDE_A3REF_CACHE")
    if claude_cache:
        return Path(claude_cache).expanduser().parent
    return Path(os.sep.join(["", "home", "claude", "a3ref_cache"]))


def resolve_output_db(
    out: Path | str | None = None,
    db_path: Path | str | None = None,
    output_dir: Path | str | None = None,
) -> Path:
    """Resuelve la ruta absoluta del fichero SQLite de salida."""
    if db_path is not None:
        return Path(os.path.expandvars(os.path.expanduser(str(db_path)))).resolve()
    if out is not None:
        return Path(os.path.expandvars(os.path.expanduser(str(out)))).resolve()
    if output_dir is not None:
        out_d = Path(os.path.expandvars(os.path.expanduser(str(output_dir)))).resolve()
        return out_d / "arma3_wiki.db"

    env_path = os.environ.get("SQF_WIKI_DB_PATH")
    if env_path:
        return Path(os.path.expandvars(os.path.expanduser(env_path))).resolve()

    container_cache = get_container_cache_dir()
    if container_cache.is_dir() and is_writable_dir(container_cache):
        return (container_cache / "arma3_wiki.db").resolve()

    user_cache = Path.home() / ".a3ref"
    try:
        user_cache.mkdir(parents=True, exist_ok=True)
        if is_writable_dir(user_cache):
            return (user_cache / "arma3_wiki.db").resolve()
    except OSError as exc:
        print(f"[WARN wiki_db_builder] No se pudo preparar '{user_cache}': {exc}", file=sys.stderr)

    temp_dir = Path(tempfile.gettempdir())
    if is_writable_dir(temp_dir):
        return (temp_dir / "arma3_wiki.db").resolve()

    cwd = Path.cwd()
    if is_writable_dir(cwd):
        try:
            cwd.resolve().relative_to(SKILL_DIR.resolve())
        except ValueError:
            return (cwd / "arma3_wiki.db").resolve()

    return (temp_dir / "arma3_wiki.db").resolve()


def resolve_data_dir(data_dir: Path | str | None = None) -> Path:
    """Resuelve la ruta del directorio de datos JSON de a3ref."""
    if data_dir is not None:
        p = Path(os.path.expandvars(os.path.expanduser(str(data_dir)))).resolve()
        if p.is_dir():
            return p
        raise FileNotFoundError(f"Directorio de datos no encontrado: {p}")

    for env_var in _DATA_ENV_VARS:
        env_data = os.environ.get(env_var)
        if env_data:
            p = Path(os.path.expandvars(os.path.expanduser(env_data))).resolve()
            if p.is_dir() and (p / "commands.json").is_file():
                return p

    container_cache = get_container_cache_dir()
    candidates = [
        container_cache / "a3ref",
        container_cache,
        Path.home() / ".a3ref" / "a3ref",
        Path.home() / ".a3ref",
        Path.cwd() / "a3ref",
        Path.cwd(),
    ]
    for c in candidates:
        if c.is_dir() and (c / "commands.json").is_file():
            return c.resolve()

    raise FileNotFoundError(
        "Directorio de datos JSON de a3ref no especificado y no encontrado en rutas por defecto. "
        "Especifique la ruta con --data /ruta/a/a3ref"
    )


def resolve_existing_db(db_path: Path | str | None = None) -> Path | None:
    """Busca una base de datos existente en las rutas estándar si no se proporciona una."""
    if db_path is not None:
        p = Path(os.path.expandvars(os.path.expanduser(str(db_path)))).resolve()
        return p if p.is_file() else None

    env_path = os.environ.get("SQF_WIKI_DB_PATH")
    if env_path:
        p = Path(os.path.expandvars(os.path.expanduser(env_path))).resolve()
        if p.is_file():
            return p

    p_local = Path.cwd() / "arma3_wiki.db"
    if p_local.is_file():
        return p_local.resolve()

    p_user = Path.home() / ".a3ref" / "arma3_wiki.db"
    if p_user.is_file():
        return p_user.resolve()

    container_cache = get_container_cache_dir()
    p_container = container_cache / "arma3_wiki.db"
    if p_container.is_file():
        return p_container.resolve()

    p_temp = Path(tempfile.gettempdir()) / "arma3_wiki.db"
    if p_temp.is_file():
        return p_temp.resolve()

    return None


def check_fts5_supported(conn: sqlite3.Connection) -> bool:
    """Comprueba en tiempo de ejecución si SQLite soporta FTS5."""
    try:
        conn.execute("CREATE VIRTUAL TABLE temp._fts_check USING fts5(x)")
        conn.execute("DROP TABLE temp._fts_check")
        return True
    except (sqlite3.OperationalError, sqlite3.DatabaseError):
        return False


def get_git_sha(target_dir: Path) -> str:
    """Obtiene el commit SHA de Git del repositorio data si está disponible."""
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
        print(f"[WARN wiki_db_builder] No se pudo obtener commit Git en '{target_dir}': {exc}", file=sys.stderr)
    return "NO_VERIFICADO"


def compute_dataset_hash(data_dir: Path) -> tuple[str, str]:
    """Calcula un hash SHA256 determinista de los 5 archivos fuente y extrae el timestamp updated."""
    h = hashlib.sha256()
    dataset_updated = "NO_VERIFICADO"

    for fname in sorted(_REQUIRED_JSON_FILES):
        fpath = data_dir / fname
        if fpath.is_file():
            content = fpath.read_bytes()
            h.update(f"{fname}:{len(content)}".encode())
            h.update(content)
            if fname in ("syntax.json", "commands.json") and dataset_updated == "NO_VERIFICADO":
                try:
                    meta_raw = json.loads(content.decode("utf-8"))
                    if isinstance(meta_raw, dict) and "updated" in meta_raw:
                        dataset_updated = str(meta_raw["updated"])
                except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                    print(f"[WARN wiki_db_builder] Error leyendo metadata 'updated' de '{fpath}': {exc}", file=sys.stderr)

    return h.hexdigest(), dataset_updated


def init_schema(conn: sqlite3.Connection, enable_fts: bool = True) -> bool:
    """Crea las tablas relacionales y, si es posible y solicitado, la tabla FTS5."""
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS commands (
        name TEXT PRIMARY KEY,
        name_lower TEXT UNIQUE,
        title TEXT,
        type TEXT,
        url TEXT,
        revid INTEGER,
        updated TEXT,
        status TEXT,
        groups_json TEXT,
        games_json TEXT,
        since TEXT,
        arma3_since TEXT,
        description TEXT,
        operator TEXT,
        syntaxes_json TEXT,
        aliases_json TEXT,
        doc_json TEXT
    );
    """)
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_commands_name_lower ON commands(name_lower);")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS functions (
        name TEXT PRIMARY KEY,
        name_lower TEXT UNIQUE,
        title TEXT,
        type TEXT,
        url TEXT,
        revid INTEGER,
        updated TEXT,
        status TEXT,
        groups_json TEXT,
        games_json TEXT,
        since TEXT,
        arma3_since TEXT,
        description TEXT,
        operator TEXT,
        syntaxes_json TEXT,
        aliases_json TEXT,
        doc_json TEXT
    );
    """)
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_functions_name_lower ON functions(name_lower);")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS topics (
        title TEXT PRIMARY KEY,
        title_lower TEXT,
        name TEXT,
        type TEXT,
        url TEXT,
        revid INTEGER,
        updated TEXT,
        aliases_json TEXT,
        markdown TEXT,
        doc_json TEXT
    );
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_topics_title_lower ON topics(title_lower);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_topics_name_lower ON topics(LOWER(name));")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS symbols (
        key TEXT NOT NULL,
        kind TEXT NOT NULL,
        name TEXT,
        forms_json TEXT,
        status TEXT,
        syntax_json TEXT,
        operator TEXT,
        replaced_by_json TEXT,
        PRIMARY KEY (key, kind)
    );
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_symbols_key ON symbols(key);")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_symbols_name ON symbols(name);")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS index_items (
        name_lower TEXT,
        name TEXT,
        type TEXT,
        md TEXT,
        json TEXT,
        groups_json TEXT,
        syntax_json TEXT,
        summary TEXT,
        arma3_since TEXT,
        locality_json TEXT,
        status TEXT,
        operator TEXT,
        aliases_json TEXT
    );
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_index_items_name_lower ON index_items(name_lower);")

    cur.execute("""
    CREATE TABLE IF NOT EXISTS meta (
        key TEXT PRIMARY KEY,
        value TEXT
    );
    """)

    fts_active = False
    if enable_fts and check_fts5_supported(conn):
        cur.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS wiki_fts USING fts5(
            kind,
            name,
            title,
            summary,
            description,
            syntax,
            groups,
            tokenize = 'unicode61'
        );
        """)
        fts_active = True

    conn.commit()
    return fts_active


def build_db(data_dir: Path | str, out_db: Path | str, enable_fts: bool = True) -> dict[str, Any]:
    """Construye la base de datos SQLite de forma determinista y atómica (sin borrar la previa hasta validar)."""
    data_dir = Path(os.path.expandvars(os.path.expanduser(str(data_dir)))).resolve()
    out_db = Path(os.path.expandvars(os.path.expanduser(str(out_db)))).resolve()

    if not data_dir.is_dir():
        raise FileNotFoundError(f"Directorio de datos no encontrado: {data_dir}")

    parent_dir = out_db.parent
    if not is_writable_dir(parent_dir):
        raise PermissionError(
            f"El directorio destino '{parent_dir}' es de solo lectura o carece de permisos de escritura. "
            "Especifique un directorio escribible con --output-dir o --db-path."
        )

    if out_db.exists() and not os.access(out_db, os.W_OK):
        raise PermissionError(
            f"El archivo '{out_db}' ya existe pero es de solo lectura y no se puede sobrescribir."
        )

    tmp_fd, tmp_name = tempfile.mkstemp(prefix=".arma3_wiki_", suffix=".tmp.db", dir=parent_dir)
    os.close(tmp_fd)
    tmp_db = Path(tmp_name)

    fts_active = False
    cmd_count = 0
    fn_count = 0
    topic_count = 0
    symbol_count = 0
    idx_count = 0
    dataset_sha = ""
    dataset_updated = ""
    dataset_git_sha = ""

    try:
        with closing(sqlite3.connect(str(tmp_db))) as conn:
            conn.execute("PRAGMA journal_mode = OFF;")
            conn.execute("PRAGMA synchronous = OFF;")
            conn.execute("PRAGMA temp_store = MEMORY;")
            conn.execute("PRAGMA encoding = 'UTF-8';")

            fts_active = init_schema(conn, enable_fts=enable_fts)

            # 1. Cargar y ordenar commands.json
            commands_path = data_dir / "commands.json"
            if commands_path.is_file():
                with open(commands_path, encoding="utf-8") as f:
                    raw_cmds = json.load(f)
                cmd_items = raw_cmds.get("items", []) if isinstance(raw_cmds, dict) else raw_cmds
                cmd_items = sorted(cmd_items, key=lambda x: str(x.get("name", "")))

                insert_cmd = """
                INSERT INTO commands (
                    name, name_lower, title, type, url, revid, updated, status,
                    groups_json, games_json, since, arma3_since, description, operator,
                    syntaxes_json, aliases_json, doc_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                cmd_rows: list[tuple[Any, ...]] = []
                cmd_fts_rows: list[tuple[str, str, str, str, str, str, str]] = []
                for it in cmd_items:
                    name = str(it.get("name", ""))
                    name_lower = name.lower()
                    title = str(it.get("title", name))
                    itype = str(it.get("type", "command"))
                    url = it.get("url") or f"https://community.bistudio.com/wiki/{name} (NO_VERIFICADO: url ausente en snapshot)"
                    revid = it.get("revid")
                    updated = str(it.get("updated", ""))
                    status = str(it.get("status", "ok"))
                    groups_json = json.dumps(it.get("groups", []), ensure_ascii=False)
                    games_json = json.dumps(it.get("games", {}), ensure_ascii=False)
                    since = str(it.get("since") or "")
                    arma3_since = str(it.get("arma3_since") or "")
                    description = str(it.get("description") or "")
                    operator = str(it.get("operator") or "")
                    syntaxes_json = json.dumps(it.get("syntaxes", []), ensure_ascii=False)
                    aliases_json = json.dumps(it.get("aliases", []), ensure_ascii=False)
                    doc_json = json.dumps(it, ensure_ascii=False, sort_keys=True)

                    cmd_rows.append((
                        name, name_lower, title, itype, url, revid, updated, status,
                        groups_json, games_json, since, arma3_since, description, operator,
                        syntaxes_json, aliases_json, doc_json,
                    ))

                    if fts_active:
                        syntax_texts = [
                            str(s["syntax"]) for s in it.get("syntaxes", [])
                            if isinstance(s, dict) and "syntax" in s
                        ]
                        groups_str = " ".join(it.get("groups", []))
                        cmd_fts_rows.append((
                            "command", name, title, "", description, " ".join(syntax_texts), groups_str,
                        ))

                conn.executemany(insert_cmd, cmd_rows)
                if fts_active and cmd_fts_rows:
                    conn.executemany(
                        "INSERT INTO wiki_fts (kind, name, title, summary, description, syntax, groups) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        cmd_fts_rows,
                    )
                cmd_count = len(cmd_rows)

            # 2. Cargar y ordenar functions.json
            functions_path = data_dir / "functions.json"
            if functions_path.is_file():
                with open(functions_path, encoding="utf-8") as f:
                    raw_fns = json.load(f)
                fn_items = raw_fns.get("items", []) if isinstance(raw_fns, dict) else raw_fns
                fn_items = sorted(fn_items, key=lambda x: str(x.get("name", "")))

                insert_fn = """
                INSERT INTO functions (
                    name, name_lower, title, type, url, revid, updated, status,
                    groups_json, games_json, since, arma3_since, description, operator,
                    syntaxes_json, aliases_json, doc_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                fn_rows: list[tuple[Any, ...]] = []
                fn_fts_rows: list[tuple[str, str, str, str, str, str, str]] = []
                for it in fn_items:
                    name = str(it.get("name", ""))
                    name_lower = name.lower()
                    title = str(it.get("title", name))
                    itype = str(it.get("type", "function"))
                    url = it.get("url") or f"https://community.bistudio.com/wiki/{name} (NO_VERIFICADO: url ausente en snapshot)"
                    revid = it.get("revid")
                    updated = str(it.get("updated", ""))
                    status = str(it.get("status", "ok"))
                    groups_json = json.dumps(it.get("groups", []), ensure_ascii=False)
                    games_json = json.dumps(it.get("games", {}), ensure_ascii=False)
                    since = str(it.get("since") or "")
                    arma3_since = str(it.get("arma3_since") or "")
                    description = str(it.get("description") or "")
                    operator = str(it.get("operator") or "")
                    syntaxes_json = json.dumps(it.get("syntaxes", []), ensure_ascii=False)
                    aliases_json = json.dumps(it.get("aliases", []), ensure_ascii=False)
                    doc_json = json.dumps(it, ensure_ascii=False, sort_keys=True)

                    fn_rows.append((
                        name, name_lower, title, itype, url, revid, updated, status,
                        groups_json, games_json, since, arma3_since, description, operator,
                        syntaxes_json, aliases_json, doc_json,
                    ))

                    if fts_active:
                        syntax_texts = [
                            str(s["syntax"]) for s in it.get("syntaxes", [])
                            if isinstance(s, dict) and "syntax" in s
                        ]
                        groups_str = " ".join(it.get("groups", []))
                        fn_fts_rows.append((
                            "function", name, title, "", description, " ".join(syntax_texts), groups_str,
                        ))

                conn.executemany(insert_fn, fn_rows)
                if fts_active and fn_fts_rows:
                    conn.executemany(
                        "INSERT INTO wiki_fts (kind, name, title, summary, description, syntax, groups) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        fn_fts_rows,
                    )
                fn_count = len(fn_rows)

            # 3. Cargar y ordenar topics.json (sin markdown en FTS)
            topics_path = data_dir / "topics.json"
            if topics_path.is_file():
                with open(topics_path, encoding="utf-8") as f:
                    raw_topics = json.load(f)
                top_items = raw_topics.get("items", []) if isinstance(raw_topics, dict) else raw_topics
                top_items = sorted(top_items, key=lambda x: str(x.get("title") or x.get("name") or ""))

                insert_top = """
                INSERT INTO topics (
                    title, title_lower, name, type, url, revid, updated,
                    aliases_json, markdown, doc_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                topic_rows: list[tuple[Any, ...]] = []
                topic_fts_rows: list[tuple[str, str, str, str, str, str, str]] = []
                for it in top_items:
                    title = str(it.get("title") or it.get("name") or "")
                    title_lower = title.lower()
                    name = str(it.get("name") or title)
                    itype = str(it.get("type", "topic"))
                    url = str(it.get("url") or f"https://community.bistudio.com/wiki/{title}")
                    revid = it.get("revid")
                    updated = str(it.get("updated", ""))
                    aliases = it.get("aliases", [])
                    aliases_json = json.dumps(aliases, ensure_ascii=False)
                    markdown = str(it.get("markdown") or "")
                    doc_json = json.dumps(it, ensure_ascii=False, sort_keys=True)

                    topic_rows.append((
                        title, title_lower, name, itype, url, revid, updated,
                        aliases_json, markdown, doc_json,
                    ))

                    if fts_active:
                        groups_str = " ".join(it.get("groups", [])) + " " + " ".join(aliases)
                        topic_fts_rows.append((
                            "topic", name, title, "", "", "", groups_str,
                        ))

                conn.executemany(insert_top, topic_rows)
                if fts_active and topic_fts_rows:
                    conn.executemany(
                        "INSERT INTO wiki_fts (kind, name, title, summary, description, syntax, groups) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        topic_fts_rows,
                    )
                topic_count = len(topic_rows)

            # 4. Cargar y ordenar syntax.json -> symbols (PK compuesta: key, kind)
            syntax_path = data_dir / "syntax.json"
            if syntax_path.is_file():
                with open(syntax_path, encoding="utf-8") as f:
                    raw_syn = json.load(f)

                insert_sym = """
                INSERT INTO symbols (key, kind, name, forms_json, status, syntax_json, operator, replaced_by_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """
                sym_rows: list[tuple[str, str, str, str, str, str, str, str | None]] = []
                cmds_dict = raw_syn.get("commands", {})
                for k in sorted(cmds_dict.keys()):
                    v = cmds_dict[k]
                    name = str(v.get("name", k))
                    forms_json = json.dumps(v.get("forms", []), ensure_ascii=False)
                    status = str(v.get("status", "ok"))
                    syntax_json = json.dumps(v.get("syntax", []), ensure_ascii=False)
                    operator = str(v.get("operator") or "")
                    replaced_by_json = json.dumps(v.get("replaced_by", []), ensure_ascii=False) if "replaced_by" in v else None
                    sym_rows.append((k, "command", name, forms_json, status, syntax_json, operator, replaced_by_json))

                fns_dict = raw_syn.get("functions", {})
                for k in sorted(fns_dict.keys()):
                    v = fns_dict[k]
                    name = str(v.get("name", k))
                    forms_json = json.dumps(v.get("forms", []), ensure_ascii=False)
                    status = str(v.get("status", "ok"))
                    syntax_json = json.dumps(v.get("syntax", []), ensure_ascii=False)
                    operator = str(v.get("operator") or "")
                    replaced_by_json = json.dumps(v.get("replaced_by", []), ensure_ascii=False) if "replaced_by" in v else None
                    sym_rows.append((k, "function", name, forms_json, status, syntax_json, operator, replaced_by_json))

                conn.executemany(insert_sym, sym_rows)
                symbol_count = len(sym_rows)

            # 5. Cargar y ordenar index.json -> index_items
            index_path = data_dir / "index.json"
            if index_path.is_file():
                with open(index_path, encoding="utf-8") as f:
                    raw_idx = json.load(f)
                idx_items = raw_idx.get("items", []) if isinstance(raw_idx, dict) else raw_idx
                idx_items = sorted(idx_items, key=lambda x: (str(x.get("name", "")).lower(), str(x.get("type", ""))))

                insert_idx = """
                INSERT INTO index_items (
                    name_lower, name, type, md, json, groups_json, syntax_json,
                    summary, arma3_since, locality_json, status, operator, aliases_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """
                idx_rows: list[tuple[str, ...]] = []
                for it in idx_items:
                    name = str(it.get("name", ""))
                    name_lower = name.lower()
                    itype = str(it.get("type", ""))
                    md = str(it.get("md", ""))
                    json_rel = str(it.get("json", ""))
                    groups_json = json.dumps(it.get("groups", []), ensure_ascii=False)
                    syntax_json = json.dumps(it.get("syntax", []), ensure_ascii=False)
                    summary = str(it.get("summary") or "")
                    arma3_since = str(it.get("arma3_since") or "")
                    locality_json = json.dumps(it.get("locality", {}), ensure_ascii=False)
                    status = str(it.get("status", "ok"))
                    operator = str(it.get("operator") or "")
                    aliases_json = json.dumps(it.get("aliases", []), ensure_ascii=False)

                    idx_rows.append((
                        name_lower, name, itype, md, json_rel, groups_json, syntax_json,
                        summary, arma3_since, locality_json, status, operator, aliases_json,
                    ))

                conn.executemany(insert_idx, idx_rows)
                idx_count = len(idx_rows)

            # 6. Metadatos de procedencia
            dataset_sha, dataset_updated = compute_dataset_hash(data_dir)
            dataset_git_sha = get_git_sha(data_dir)
            built_at = datetime.now(UTC).isoformat()

            meta_entries = [
                ("schema_version", SCHEMA_VERSION),
                ("dataset_updated", dataset_updated),
                ("dataset_sha", dataset_sha),
                ("dataset_git_sha", dataset_git_sha),
                ("built_at", built_at),
                ("counts_commands", str(cmd_count)),
                ("counts_functions", str(fn_count)),
                ("counts_topics", str(topic_count)),
                ("counts_symbols", str(symbol_count)),
                ("counts_index_items", str(idx_count)),
                ("fts_enabled", "1" if fts_active else "0"),
            ]
            conn.executemany("INSERT INTO meta (key, value) VALUES (?, ?)", meta_entries)
            conn.commit()

            conn.execute("VACUUM;")
            integrity_row = conn.execute("PRAGMA integrity_check;").fetchone()
            if not integrity_row or str(integrity_row[0]).lower() != "ok":
                raise sqlite3.DatabaseError(f"PRAGMA integrity_check falló: {integrity_row}")

        tmp_db.replace(out_db)
    except BaseException:
        if tmp_db.exists():
            try:
                tmp_db.unlink()
            except OSError as rm_exc:
                print(f"[WARN wiki_db_builder] No se pudo eliminar temporal '{tmp_db}': {rm_exc}", file=sys.stderr)
        raise

    return {
        "schema_version": SCHEMA_VERSION,
        "db_path": str(out_db),
        "fts_enabled": fts_active,
        "dataset_sha": dataset_sha,
        "dataset_git_sha": dataset_git_sha,
        "dataset_updated": dataset_updated,
        "counts": {
            "commands": cmd_count,
            "functions": fn_count,
            "topics": topic_count,
            "symbols": symbol_count,
            "index_items": idx_count,
        },
    }


def compute_db_content_digest(db_path: Path) -> str:
    """Calcula un digest SHA256 determinista de todas las filas en las tablas para verificar determinismo."""
    h = hashlib.sha256()
    tables_and_cols = [
        ("commands", "SELECT name, name_lower, title, url, revid, status, description FROM commands ORDER BY name"),
        ("functions", "SELECT name, name_lower, title, url, revid, status, description FROM functions ORDER BY name"),
        ("topics", "SELECT title, title_lower, name, url, revid FROM topics ORDER BY title"),
        ("symbols", "SELECT key, kind, name, status FROM symbols ORDER BY key, kind"),
        ("index_items", "SELECT name_lower, name, type, summary FROM index_items ORDER BY name_lower, type"),
    ]
    with closing(sqlite3.connect(str(db_path))) as conn:
        for tbl, query in tables_and_cols:
            h.update(f"TABLE:{tbl}\n".encode())
            for row in conn.execute(query):
                line = "|".join("" if v is None else str(v) for v in row)
                h.update(f"{line}\n".encode())
    return h.hexdigest()


def get_db_stats(db_path: Path) -> dict[str, Any]:
    """Recupera estadísticas de la base de datos reportando errores de esquema explícitamente."""
    if not db_path.is_file():
        raise FileNotFoundError(f"Base de datos no encontrada: {db_path}")

    meta: dict[str, str] = {}
    actual_counts: dict[str, int] = {}
    fts_count = 0
    errors: list[str] = []

    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        for row in cur.execute("SELECT key, value FROM meta"):
            meta[row["key"]] = row["value"]

        for tbl in ("commands", "functions", "topics", "symbols", "index_items"):
            try:
                actual_counts[tbl] = int(cur.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
            except sqlite3.Error as exc:
                actual_counts[tbl] = -1
                errors.append(f"Error consultando tabla '{tbl}': {exc}")

        if meta.get("fts_enabled") == "1":
            try:
                fts_count = int(cur.execute("SELECT COUNT(*) FROM wiki_fts").fetchone()[0])
            except sqlite3.Error as exc:
                fts_count = -1
                errors.append(f"Error consultando tabla 'wiki_fts': {exc}")

    file_size_bytes = db_path.stat().st_size
    file_size_mb = round(file_size_bytes / (1024 * 1024), 2)

    result: dict[str, Any] = {
        "db_path": str(db_path),
        "file_size_bytes": file_size_bytes,
        "file_size_mb": file_size_mb,
        "meta": meta,
        "actual_counts": actual_counts,
        "fts_count": fts_count,
    }
    if errors:
        result["errors"] = errors
    return result


def query_db(
    db_path: Path,
    command: str | None = None,
    function: str | None = None,
    topic: str | None = None,
    search: str | None = None,
) -> dict[str, Any] | list[dict[str, Any]] | None:
    """Ejecuta consultas puntuales o búsqueda sobre la base de datos."""
    if not db_path.is_file():
        return None

    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()

        meta = dict(cur.execute("SELECT key, value FROM meta").fetchall())
        fts_enabled = meta.get("fts_enabled") == "1"

        if command:
            row = cur.execute(
                "SELECT doc_json FROM commands WHERE name_lower = ?", (command.strip().lower(),)
            ).fetchone()
            return json.loads(row["doc_json"]) if row else None

        if function:
            row = cur.execute(
                "SELECT doc_json FROM functions WHERE name_lower = ?", (function.strip().lower(),)
            ).fetchone()
            return json.loads(row["doc_json"]) if row else None

        if topic:
            t_low = topic.strip().lower()
            row = cur.execute(
                "SELECT doc_json FROM topics WHERE title_lower = ? OR LOWER(name) = ?", (t_low, t_low)
            ).fetchone()
            return json.loads(row["doc_json"]) if row else None

        if search:
            query_text = search.strip()
            results: list[dict[str, Any]] = []

            if fts_enabled:
                safe_query = " ".join(f'"{word}"' for word in query_text.replace('"', "").split() if word)
                if safe_query:
                    sql = """
                    SELECT kind, name, title, summary, description
                    FROM wiki_fts
                    WHERE wiki_fts MATCH ?
                    ORDER BY rank
                    LIMIT 25
                    """
                    try:
                        for r in cur.execute(sql, (safe_query,)).fetchall():
                            results.append({
                                "kind": r["kind"],
                                "name": r["name"],
                                "title": r["title"],
                                "summary": r["summary"],
                                "description": r["description"][:120] if r["description"] else "",
                            })
                    except sqlite3.OperationalError as exc:
                        print(f"[WARN wiki_db_builder] FTS5 falló, usando fallback LIKE: {exc}", file=sys.stderr)
                        fts_enabled = False

            if not fts_enabled or not results:
                pattern = f"%{_escape_like(query_text)}%"
                sql_cmds = """
                SELECT 'command' as kind, name, title, description
                FROM commands
                WHERE name LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\'
                LIMIT 15
                """
                for r in cur.execute(sql_cmds, (pattern, pattern, pattern)).fetchall():
                    results.append({
                        "kind": "command",
                        "name": r["name"],
                        "title": r["title"],
                        "summary": "",
                        "description": r["description"][:120] if r["description"] else "",
                    })

                sql_fns = """
                SELECT 'function' as kind, name, title, description
                FROM functions
                WHERE name LIKE ? ESCAPE '\\' OR title LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\'
                LIMIT 10
                """
                for r in cur.execute(sql_fns, (pattern, pattern, pattern)).fetchall():
                    results.append({
                        "kind": "function",
                        "name": r["name"],
                        "title": r["title"],
                        "summary": "",
                        "description": r["description"][:120] if r["description"] else "",
                    })

            return results

    return None


def verify_db_parity(db_path: Path, data_dir: Path) -> tuple[bool, list[str]]:
    """Comprueba la paridad completa al 100% entre la base de datos y los 5 JSON fuente."""
    errors: list[str] = []
    if not db_path.is_file():
        return False, [f"DB no existe: {db_path}"]
    if not data_dir.is_dir():
        return False, [f"Data dir no existe: {data_dir}"]

    missing_files = [fname for fname in _REQUIRED_JSON_FILES if not (data_dir / fname).is_file()]
    if missing_files:
        return False, [f"Archivos JSON requeridos faltantes en '{data_dir}': {', '.join(missing_files)}"]

    with closing(sqlite3.connect(str(db_path))) as conn:
        conn.row_factory = sqlite3.Row

        # 1. Comandos (100% de registros)
        with open(data_dir / "commands.json", encoding="utf-8") as f:
            raw_cmd = json.load(f)
        cmd_items = raw_cmd.get("items", []) if isinstance(raw_cmd, dict) else raw_cmd
        db_cmds = {
            row["name_lower"]: (row["name"], row["status"], row["url"])
            for row in conn.execute("SELECT name_lower, name, status, url FROM commands")
        }
        if len(cmd_items) != len(db_cmds):
            errors.append(f"commands count mismatch: JSON={len(cmd_items)} vs DB={len(db_cmds)}")
        for it in cmd_items:
            cname = str(it.get("name", ""))
            name_low = cname.lower()
            db_entry = db_cmds.get(name_low)
            if db_entry is None:
                errors.append(f"command missing in DB: {cname}")
            else:
                expected_status = str(it.get("status", "ok"))
                expected_url = it.get("url") or f"https://community.bistudio.com/wiki/{cname} (NO_VERIFICADO: url ausente en snapshot)"
                if db_entry != (cname, expected_status, expected_url):
                    errors.append(f"command field mismatch for {cname}: DB={db_entry!r}")

        # 2. Funciones (100% de registros)
        with open(data_dir / "functions.json", encoding="utf-8") as f:
            raw_fn = json.load(f)
        fn_items = raw_fn.get("items", []) if isinstance(raw_fn, dict) else raw_fn
        db_fns = {
            row["name_lower"]: (row["name"], row["status"], row["url"])
            for row in conn.execute("SELECT name_lower, name, status, url FROM functions")
        }
        if len(fn_items) != len(db_fns):
            errors.append(f"functions count mismatch: JSON={len(fn_items)} vs DB={len(db_fns)}")
        for it in fn_items:
            fname = str(it.get("name", ""))
            name_low = fname.lower()
            db_entry = db_fns.get(name_low)
            if db_entry is None:
                errors.append(f"function missing in DB: {fname}")
            else:
                expected_status = str(it.get("status", "ok"))
                expected_url = it.get("url") or f"https://community.bistudio.com/wiki/{fname} (NO_VERIFICADO: url ausente en snapshot)"
                if db_entry != (fname, expected_status, expected_url):
                    errors.append(f"function field mismatch for {fname}: DB={db_entry!r}")

        # 3. Topics (100% de registros)
        with open(data_dir / "topics.json", encoding="utf-8") as f:
            raw_top = json.load(f)
        top_items = raw_top.get("items", []) if isinstance(raw_top, dict) else raw_top
        db_tops = {
            row["title"]: (row["name"], row["url"])
            for row in conn.execute("SELECT title, name, url FROM topics")
        }
        if len(top_items) != len(db_tops):
            errors.append(f"topics count mismatch: JSON={len(top_items)} vs DB={len(db_tops)}")
        for it in top_items:
            title = str(it.get("title") or it.get("name") or "")
            expected_name = str(it.get("name") or title)
            expected_url = str(it.get("url") or f"https://community.bistudio.com/wiki/{title}")
            db_top = db_tops.get(title)
            if db_top is None:
                errors.append(f"topic missing in DB: {title}")
            elif db_top != (expected_name, expected_url):
                errors.append(f"topic field mismatch for {title}: DB={db_top!r}")

        # 4. Syntax / symbols (100% por clave compuesta key, kind)
        with open(data_dir / "syntax.json", encoding="utf-8") as f:
            raw_syn = json.load(f)
        db_syms = {
            (row["key"], row["kind"]): (row["name"], row["status"])
            for row in conn.execute("SELECT key, kind, name, status FROM symbols")
        }
        cmds_dict = raw_syn.get("commands", {})
        fns_dict = raw_syn.get("functions", {})
        expected_sym_count = len(cmds_dict) + len(fns_dict)
        if expected_sym_count != len(db_syms):
            errors.append(f"symbols count mismatch: JSON={expected_sym_count} vs DB={len(db_syms)}")
        for kind, mapping in (("command", cmds_dict), ("function", fns_dict)):
            for k, v in mapping.items():
                expected_sym = (str(v.get("name", k)), str(v.get("status", "ok")))
                db_sym = db_syms.get((k, kind))
                if db_sym is None:
                    errors.append(f"symbol missing in DB: ({k}, {kind})")
                elif db_sym != expected_sym:
                    errors.append(f"symbol field mismatch for ({k}, {kind}): DB={db_sym!r}")

        # 5. Index (100% conteo y conjunto ordenado de (name_lower, type, name, status))
        with open(data_dir / "index.json", encoding="utf-8") as f:
            raw_idx = json.load(f)
        idx_items = raw_idx.get("items", []) if isinstance(raw_idx, dict) else raw_idx
        expected_idx = sorted(
            (
                str(it.get("name", "")).lower(),
                str(it.get("type", "")),
                str(it.get("name", "")),
                str(it.get("status", "ok")),
            )
            for it in idx_items
        )
        actual_idx = sorted(
            (row["name_lower"], row["type"], row["name"], row["status"])
            for row in conn.execute("SELECT name_lower, type, name, status FROM index_items")
        )
        if len(expected_idx) != len(actual_idx):
            errors.append(f"index_items count mismatch: JSON={len(expected_idx)} vs DB={len(actual_idx)}")
        elif expected_idx != actual_idx:
            errors.append("index_items content mismatch between JSON and DB")

    return len(errors) == 0, errors


def create_parser() -> argparse.ArgumentParser:
    """Configura el parser de argumentos de línea de comandos."""
    parser = argparse.ArgumentParser(
        description="Constructor determinista de la base de datos BIKI SQLite"
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=False)

    # Subcomando: build
    p_build = subparsers.add_parser("build", help="Construir base de datos SQLite")
    p_build.add_argument(
        "--data", "--data-dir", dest="data", type=Path, default=None,
        help="Directorio con archivos JSON de a3ref",
    )
    p_build.add_argument(
        "--out", type=Path, default=None,
        help="Ruta del fichero .db de salida",
    )
    p_build.add_argument(
        "--db-path", type=Path, default=None,
        help="Ruta del fichero .db de salida (alias de --out)",
    )
    p_build.add_argument(
        "--output-dir", "-o", type=Path, default=None,
        help="Directorio destino escribible donde compilar arma3_wiki.db",
    )
    p_build.add_argument(
        "--no-fts", action="store_true",
        help="Desactivar índice de texto completo FTS5",
    )
    p_build.add_argument(
        "--quiet", "-q", action="store_true",
        help="Modo silencioso / desatendido para bootstrap (sin salida a stdout)",
    )

    # Subcomando: stats
    p_stats = subparsers.add_parser("stats", help="Mostrar estadísticas de la base de datos")
    p_stats.add_argument("--db", type=Path, default=None, help="Ruta del fichero .db")

    # Subcomando: verify
    p_verify = subparsers.add_parser("verify", help="Verificar paridad DB vs JSON")
    p_verify.add_argument("--db", type=Path, default=None, help="Ruta del fichero .db")
    p_verify.add_argument(
        "--data", "--data-dir", dest="data", type=Path, default=None,
        help="Directorio con archivos JSON de a3ref",
    )

    # Subcomando: query
    p_query = subparsers.add_parser("query", help="Consultar información en la base de datos")
    p_query.add_argument("--db", type=Path, default=None, help="Ruta del fichero .db")
    p_query.add_argument("--command", type=str, default=None, help="Nombre de comando a consultar")
    p_query.add_argument("--function", type=str, default=None, help="Nombre de función a consultar")
    p_query.add_argument("--topic", type=str, default=None, help="Título de tópico a consultar")
    p_query.add_argument("--search", type=str, default=None, help="Texto a buscar (FTS o LIKE)")

    return parser


def main(argv: list[str] | None = None) -> int:
    """Punto de entrada CLI para wiki_db_builder."""
    if argv is None:
        argv = sys.argv[1:]

    known_commands = {"build", "stats", "verify", "query"}
    if not argv or (argv[0] not in known_commands and not argv[0].startswith(("-h", "--h"))):
        argv = ["build"] + list(argv)

    parser = create_parser()
    args = parser.parse_args(argv)

    subcommand = args.subcommand or "build"

    if subcommand == "build":
        try:
            out_db = resolve_output_db(
                out=getattr(args, "out", None),
                db_path=getattr(args, "db_path", None),
                output_dir=getattr(args, "output_dir", None),
            )
            data_dir = resolve_data_dir(getattr(args, "data", None))
        except (FileNotFoundError, PermissionError) as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 1

        is_quiet = getattr(args, "quiet", False)
        no_fts = getattr(args, "no_fts", False)

        try:
            t0 = time.perf_counter()
            res = build_db(data_dir, out_db, enable_fts=not no_fts)
            elapsed = round(time.perf_counter() - t0, 3)
            res["build_time_seconds"] = elapsed
        except (PermissionError, FileNotFoundError, OSError, sqlite3.Error, json.JSONDecodeError, ValueError) as e:
            print(f"ERROR al compilar base de datos: {e}", file=sys.stderr)
            return 1

        if not is_quiet:
            print(f"Base de datos generada exitosamente en {out_db} ({elapsed}s)")
            print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

    if subcommand == "stats":
        db_path = resolve_existing_db(getattr(args, "db", None))
        if not db_path:
            print("ERROR: Base de datos no encontrada. Especifique --db <ruta>", file=sys.stderr)
            return 1
        try:
            stats = get_db_stats(db_path)
            print(json.dumps(stats, indent=2, ensure_ascii=False))
            return 0 if not stats.get("errors") else 1
        except (FileNotFoundError, OSError, sqlite3.Error) as e:
            print(f"ERROR al obtener estadísticas: {e}", file=sys.stderr)
            return 1

    if subcommand == "verify":
        db_path = resolve_existing_db(getattr(args, "db", None))
        if not db_path:
            print("ERROR: Base de datos no encontrada. Especifique --db <ruta>", file=sys.stderr)
            return 1
        try:
            data_dir = resolve_data_dir(getattr(args, "data", None))
        except FileNotFoundError as e:
            print(f"ERROR: {e}", file=sys.stderr)
            return 1

        try:
            ok, errs = verify_db_parity(db_path, data_dir)
        except (OSError, sqlite3.Error, json.JSONDecodeError) as e:
            print(f"ERROR al verificar paridad: {e}", file=sys.stderr)
            return 1

        if ok:
            print("VERIFICACIÓN EXITOSA: Paridad completa DB <-> JSON confirmada.")
            return 0
        print(f"FALLO DE VERIFICACIÓN: {len(errs)} error(es) detectado(s):", file=sys.stderr)
        for err in errs:
            print(f"  - {err}", file=sys.stderr)
        return 1

    if subcommand == "query":
        db_path = resolve_existing_db(getattr(args, "db", None))
        if not db_path:
            print("ERROR: Base de datos no encontrada. Especifique --db <ruta>", file=sys.stderr)
            return 1
        try:
            query_res: dict[str, Any] | list[dict[str, Any]] | None = query_db(
                db_path,
                command=args.command,
                function=args.function,
                topic=args.topic,
                search=args.search,
            )
        except (OSError, sqlite3.Error, json.JSONDecodeError) as e:
            print(f"ERROR al consultar base de datos: {e}", file=sys.stderr)
            return 1

        if query_res is not None:
            print(json.dumps(query_res, indent=2, ensure_ascii=False))
            return 0
        print("Elemento no encontrado en la base de datos.", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())

