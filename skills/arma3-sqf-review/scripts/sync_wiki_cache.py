#!/usr/bin/env python3
"""sync_wiki_cache.py - Sincronización determinista, reversible e idempotente de wiki-cache.md.

Aplica la regla de solo celdas vacías, preservando notas humanas e invariantes
de servidor dedicado, actualizando procedencia con Git SHA dinámico.
"""

from __future__ import annotations

import argparse
import datetime
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

# Agregar carpeta scripts para importar sqf_wiki_reader
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from sqf_wiki_reader import (  # noqa: E402
    _has_valid_a3ref_dataset,
    get_command,
    get_data_git_sha,
    get_function,
    resolve_wiki_root,
    split_markdown_row,
)

DEFAULT_CACHE_PATH = SCRIPT_DIR.parent / "references" / "wiki-cache.md"
BACKUP_DIR_ENV_VAR = "SQF_WIKI_BACKUP_DIR"
MIN_CACHE_ROWS = 31


def resolve_backup_dir(backup_dir: str | Path | None = None) -> Path | None:
    """Resuelve la ruta opcional de respaldo desde CLI (`--backup-dir`) o `SQF_WIKI_BACKUP_DIR`."""
    if backup_dir is not None and str(backup_dir).strip():
        return Path(backup_dir)
    env_val = os.environ.get(BACKUP_DIR_ENV_VAR, "").strip()
    if env_val:
        return Path(env_val)
    return None


def _find_col(header_cells: list[str], candidates: tuple[str, ...]) -> int | None:
    for name in candidates:
        if name in header_cells:
            return header_cells.index(name)
    return None


def sync_cache(
    cache_path: Path,
    dry_run: bool = False,
    wiki_path: str | None = None,
    backup_dir: str | Path | None = None,
) -> tuple[bool, str]:
    if not cache_path.exists():
        return False, f"Error: no existe el archivo {cache_path}"

    data_dir = resolve_wiki_root(wiki_path)
    if not _has_valid_a3ref_dataset(data_dir):
        return (
            False,
            f"NO_VERIFICADO: No se encontró un dataset a3ref válido en '{data_dir}'. "
            "No se modifica wiki-cache.md para evitar sobrescribir entradas verificadas.",
        )

    data_sha = get_data_git_sha(data_dir)
    today_str = datetime.date.today().isoformat()

    content = cache_path.read_text(encoding="utf-8")
    lines = content.splitlines()

    table_header_idx = -1
    for idx, line in enumerate(lines):
        if line.startswith("| Comando"):
            table_header_idx = idx
            break

    if table_header_idx == -1:
        return False, "Error: no se encontró la cabecera de la tabla en wiki-cache.md"

    header_cells = split_markdown_row(lines[table_header_idx])
    col_cmd = _find_col(header_cells, ("Comando / Slug", "Comando"))
    col_arg = _find_col(header_cells, ("Arg (AL/AG)", "Arg"))
    col_efe = _find_col(header_cells, ("Efecto (EL/EG)", "Efe"))
    col_nota = _find_col(header_cells, ("Nota", "Nota MP / Restricciones"))

    if None in (col_cmd, col_arg, col_efe, col_nota):
        return (
            False,
            "Error en estructura de columnas de la tabla: se requieren columnas de Comando, Arg, Efecto y Nota",
        )

    assert col_cmd is not None and col_arg is not None and col_efe is not None
    col_sintaxis = _find_col(header_cells, ("Sintaxis",))
    col_url = _find_col(header_cells, ("URL Biki",))
    col_estado = _find_col(header_cells, ("Estado",))
    col_consultado = _find_col(header_cells, ("Consultado",))
    col_fuente = _find_col(header_cells, ("Fuente",))

    filas_verificadas = 0
    filas_ausentes = 0
    filas_no_revisadas = 0

    new_lines = list(lines)
    row_count = 0

    for i in range(table_header_idx + 2, len(lines)):
        line = lines[i]
        if not line.startswith("|"):
            break
        if re.match(r"^\|[-:\s|]+\|?$", line):
            continue
        cells = split_markdown_row(line)
        if len(cells) != len(header_cells):
            return False, (
                f"Desalineación de columnas en línea {i + 1}: "
                f"{len(cells)} != {len(header_cells)}"
            )

        raw_cmd = cells[col_cmd].strip()
        cmd_match = re.match(r"^`?([a-zA-Z0-9_]+)`?$", raw_cmd)
        if not cmd_match:
            return False, f"Formato inválido de comando en fila {row_count + 1} (línea {i + 1}): {raw_cmd!r}"

        row_count += 1
        cmd_name = cmd_match.group(1)

        # Consultar catálogo a3ref (aislado al data_dir resuelto)
        info = get_command(cmd_name, data_dir) or get_function(cmd_name, data_dir)

        if info:
            filas_verificadas += 1

            # 1. Sintaxis (solo si la columna existe y está vacía o con guión)
            if col_sintaxis is not None and (not cells[col_sintaxis] or cells[col_sintaxis] == "-"):
                syntaxes = info.get("syntaxes", [])
                if syntaxes and isinstance(syntaxes, list):
                    first_syn = syntaxes[0].get("syntax", "")
                    if first_syn:
                        cells[col_sintaxis] = f"`{first_syn}`"
                if not cells[col_sintaxis] or cells[col_sintaxis] == "-":
                    cells[col_sintaxis] = f"`{info.get('canonical_name', cmd_name)}`"

            # 2. Localidad: Arg y Efecto (solo celda vacía o guión)
            loc = info.get("locality", {})
            if isinstance(loc, dict):
                arg_val = loc.get("argument")
                if not cells[col_arg] or cells[col_arg] == "-":
                    if arg_val == "global":
                        cells[col_arg] = "AG"
                    elif arg_val == "local":
                        cells[col_arg] = "AL"

                efe_val = loc.get("effect")
                if not cells[col_efe] or cells[col_efe] == "-":
                    if efe_val == "global":
                        cells[col_efe] = "EG"
                    elif efe_val == "local":
                        cells[col_efe] = "EL"

            # 3. Columnas de procedencia por fila (solo si existen en formato legado)
            if col_url is not None and (
                not cells[col_url]
                or cells[col_url] == "-"
                or not cells[col_url].startswith("https://community.bistudio.com/wiki/")
            ):
                cells[col_url] = info.get("url") or f"https://community.bistudio.com/wiki/{info.get('canonical_name', cmd_name)}"

            if col_estado is not None:
                cells[col_estado] = "VERIFICADO"

            if col_consultado is not None and (not cells[col_consultado] or cells[col_consultado] == "-"):
                cells[col_consultado] = today_str

            if col_fuente is not None and (not cells[col_fuente] or cells[col_fuente] == "-"):
                cells[col_fuente] = f"a3ref (commit: {data_sha})"
        else:
            filas_ausentes += 1
            if col_estado is not None:
                cells[col_estado] = "NO VERIFICADO"

        new_lines[i] = "| " + " | ".join(cells) + " |"

    total_filas_tabla = row_count
    if (
        filas_verificadas + filas_ausentes + filas_no_revisadas != total_filas_tabla
        or total_filas_tabla < MIN_CACHE_ROWS
    ):
        return False, (
            f"Violación de invariante de conservación de filas: "
            f"verificadas ({filas_verificadas}) + ausentes ({filas_ausentes}) + "
            f"no revisadas ({filas_no_revisadas}) != total ({total_filas_tabla}), "
            f"esperado >= {MIN_CACHE_ROWS}"
        )

    if filas_verificadas == 0:
        return (
            False,
            f"NO_VERIFICADO: 0 filas verificadas en '{data_dir}' sobre {total_filas_tabla} filas. "
            "No se sobrescribe wiki-cache.md.",
        )

    summary_msg = (
        f"Sincronización analizada: {total_filas_tabla} filas totales | "
        f"{filas_verificadas} verificadas | {filas_ausentes} ausentes | {filas_no_revisadas} no revisadas | "
        f"Git SHA: {data_sha}"
    )

    if dry_run:
        return True, f"[DRY-RUN] {summary_msg} (Sin escrituras en disco)."

    # Crear respaldo externo opcional si se configuró --backup-dir o SQF_WIKI_BACKUP_DIR
    resolved_backup_dir = resolve_backup_dir(backup_dir)
    backup_note = "sin respaldo externo; configure SQF_WIKI_BACKUP_DIR o --backup-dir para respaldar"
    if resolved_backup_dir is not None:
        resolved_backup_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        ts_bak = resolved_backup_dir / f"wiki-cache.md.{ts}.bak"
        latest_bak = resolved_backup_dir / "wiki-cache.md.bak.latest"
        shutil.copyfile(cache_path, ts_bak)
        shutil.copyfile(cache_path, latest_bak)

        if not ts_bak.exists() or ts_bak.stat().st_size != cache_path.stat().st_size:
            return False, f"Error: Falló la creación del respaldo externo en {ts_bak}"
        backup_note = f"respaldado en {ts_bak.name}"

    # Escritura atómica mediante archivo temporal único
    tmp_fd, tmp_name = tempfile.mkstemp(prefix=".wiki_cache_", suffix=".tmp", dir=cache_path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(new_lines) + "\n")
        tmp_path.replace(cache_path)
    except OSError as exc:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError as rm_exc:
                print(f"[WARN sync_wiki_cache] No se pudo limpiar temporal '{tmp_path}': {rm_exc}", file=sys.stderr)
        return False, f"Error al escribir wiki-cache.md de forma atómica: {exc}"

    return True, f"[EXITO] {summary_msg} (Archivo wiki-cache.md actualizado; {backup_note})."



def main() -> None:
    parser = argparse.ArgumentParser(description="Sincronizador de wiki-cache.md con la réplica a3ref")
    parser.add_argument("--dry-run", action="store_true", help="Simulación sin modificar archivos en disco")
    parser.add_argument("--target", type=str, default=str(DEFAULT_CACHE_PATH), help="Ruta al archivo wiki-cache.md")
    parser.add_argument("--wiki-path", type=str, default=None, help="Ruta personalizada a la base de datos data")
    parser.add_argument(
        "--backup-dir",
        type=str,
        default=None,
        help=f"Directorio opcional para respaldos previos (por defecto toma {BACKUP_DIR_ENV_VAR} si existe)",
    )

    args = parser.parse_args()
    ok, msg = sync_cache(
        Path(args.target),
        dry_run=args.dry_run,
        wiki_path=args.wiki_path,
        backup_dir=args.backup_dir,
    )
    print(msg)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
