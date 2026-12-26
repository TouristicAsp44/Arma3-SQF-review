#!/usr/bin/env python3
"""
Envoltorio multiplataforma determinista para sqflint (Windows y Linux).
Uso: python run_sqflint.py <archivo.sqf | directorio>

Códigos de salida:
  0: SIN ERRORES (análisis completado sin errores de sintaxis)
  1: ERRORES (se detectaron errores de sintaxis en uno o más archivos)
  2: Error de argumentos o ruta no encontrada
  3: SQFLINT_NO_DISPONIBLE (el linter no está instalado ni accesible)
  4: Inventario vacío (no se encontraron archivos .sqf)
"""
from __future__ import annotations

import glob
import os
import re
import shutil
import site
import subprocess
import sys
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from sqf_models import read_text_robust  # noqa: E402

try:
    import sqf.analyzer as sqf_analyzer
    from sqf.exceptions import SQFParserError, SQFWarning
    from sqf.parser import parse as sqf_parse
    HAS_SQF_ENGINE = True
except ImportError:
    HAS_SQF_ENGINE = False
    sqf_analyzer = None
    SQFParserError = None
    SQFWarning = None
    sqf_parse = None

_SKIP_DIRS = frozenset({".git", "__pycache__", ".pytest_cache", ".venv", "venv", "node_modules"})


def locate_sqflint() -> list[str] | None:
    """
    Localiza el ejecutable o comando de sqflint en el sistema siguiendo una cascada multiplataforma:
    1. Invocación como módulo python en el intérprete actual (sys.executable -m sqflint).
    2. Búsqueda en PATH del sistema (shutil.which).
    3. Carpetas Scripts / bin del usuario (APPDATA, site.getuserbase(), sys.prefix).
    Retorna una lista con el comando base o None si no está disponible.
    """
    # 1. Prioridad: motor sqf disponible en el entorno activo
    if HAS_SQF_ENGINE:
        return [sys.executable, "-m", "sqflint"]

    # 2. Búsqueda directa en PATH
    exe = shutil.which("sqflint")
    if exe:
        return [exe]
    if sys.platform == "win32":
        exe = shutil.which("sqflint.exe")
        if exe:
            return [exe]

    # 3. Búsqueda en rutas de usuario y prefijos del intérprete
    candidates: list[str] = []
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA", "")
        if appdata:
            candidates.extend(glob.glob(os.path.join(appdata, "Python", "Python*", "Scripts", "sqflint.exe")))
            candidates.extend(glob.glob(os.path.join(appdata, "Python", "Python*", "Scripts", "sqflint.EXE")))
        localappdata = os.environ.get("LOCALAPPDATA", "")
        if localappdata:
            candidates.extend(glob.glob(os.path.join(localappdata, "Programs", "Python", "Python*", "Scripts", "sqflint.exe")))
            candidates.extend(glob.glob(os.path.join(localappdata, "Programs", "Python", "Python*", "Scripts", "sqflint.EXE")))
        try:
            user_base = site.getuserbase()
            if user_base:
                candidates.append(os.path.join(user_base, "Scripts", "sqflint.exe"))
                candidates.append(os.path.join(user_base, "Scripts", "sqflint.EXE"))
        except (AttributeError, OSError):
            pass
        candidates.append(os.path.join(sys.prefix, "Scripts", "sqflint.exe"))
        candidates.append(os.path.join(sys.prefix, "Scripts", "sqflint.EXE"))
    else:
        try:
            user_base = site.getuserbase()
            if user_base:
                candidates.append(os.path.join(user_base, "bin", "sqflint"))
        except (AttributeError, OSError):
            pass
        candidates.append(os.path.expanduser("~/.local/bin/sqflint"))
        candidates.append(os.path.join(sys.prefix, "bin", "sqflint"))
        candidates.append("/usr/local/bin/sqflint")
        candidates.append("/usr/bin/sqflint")

    for path in candidates:
        if os.path.isfile(path):
            is_executable = (sys.platform == "win32") or os.access(path, os.X_OK)
            if is_executable:
                return [path]

    return None


def parse_error_line(file_path: str, line: str) -> str:
    """
    Parsea una línea de salida de sqflint con formato [line,col]:error:msg o [line,col]:warning:msg
    y la formatea como archivo:línea: nivel: mensaje.
    """
    m = re.match(r"^\[(\d+),\s*(\d+)\]:(?:(error|warning):)?(.*)$", line, re.IGNORECASE)
    if m:
        line_num = m.group(1)
        level = (m.group(3) or "error").lower()
        msg = m.group(4).strip()
        return f"{file_path}:{line_num}: {level}: {msg}"
    if re.match(r"^(.*?):(\d+):\s*(error|warning):\s*(.*)$", line, re.IGNORECASE):
        return line
    return f"{file_path}:1: error: {line}"


def _collect_target_files(target: str) -> list[str]:
    files: list[str] = []
    if os.path.isdir(target):
        for root, dirnames, filenames in os.walk(target):
            dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
            for f in sorted(filenames):
                if f.lower().endswith(".sqf"):
                    files.append(os.path.join(root, f))
        files.sort()
    elif target.lower().endswith(".sqf"):
        files.append(target)
    return files


def _lint_single_file(f: str, sqflint_cmd: list[str]) -> tuple[str, list[str], list[str], bool]:
    if HAS_SQF_ENGINE and sqflint_cmd == [sys.executable, "-m", "sqflint"]:
        # Análisis directo en proceso: máxima portabilidad y velocidad multiplataforma
        code_text, read_err = read_text_robust(f)
        if read_err is not None:
            output = f"[1,0]:error:Excepción al ejecutar sqflint: {read_err}"
            rc = 1
        else:
            lines: list[str] = []
            has_analyzer_error = False
            try:
                assert sqf_parse is not None and sqf_analyzer is not None
                res = sqf_parse(code_text)
                for e in sqf_analyzer.analyze(res).exceptions:
                    pos = getattr(e, "position", (1, 1))
                    pos_line = pos[0]
                    pos_col = pos[1] - 1
                    is_warning = bool(SQFWarning and isinstance(e, SQFWarning))
                    level = "warning" if is_warning else "error"
                    message = getattr(e, "message", str(e))
                    lines.append(f"[{pos_line},{pos_col}]:{level}:{message}")
                    if not is_warning:
                        has_analyzer_error = True
                output = "\n".join(lines).strip()
                rc = 1 if has_analyzer_error else 0
            except (OSError, ValueError, RuntimeError, TypeError, AttributeError, IndexError, KeyError) as ex:
                output = f"[1,0]:error:Excepción al ejecutar sqflint: {ex}"
                rc = 1
            except BaseException as ex:
                if SQFParserError and isinstance(ex, SQFParserError):
                    pos = getattr(ex, "position", (1, 1))
                    pos_line = pos[0]
                    pos_col = pos[1] - 1
                    message = getattr(ex, "message", str(ex))
                    output = f"[{pos_line},{pos_col}]:error:{message}"
                    rc = 1
                elif isinstance(ex, Exception):
                    output = f"[1,0]:error:Excepción al ejecutar sqflint: {ex}"
                    rc = 1
                else:
                    raise
    else:
        cmd = [*sqflint_cmd, "-e", "e", os.path.abspath(f)]
        sub_env = os.environ.copy()
        sub_env["PYTHONUTF8"] = "1"
        try:
            res_proc = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=sub_env,
                check=False,
                timeout=30,
            )
            output = res_proc.stdout.strip()
            rc = res_proc.returncode
        except (subprocess.SubprocessError, OSError) as ex:
            output = f"[1,0]:error:Excepción al ejecutar sqflint: {ex}"
            rc = 1

    file_lines: list[str] = []
    file_errors: list[str] = []
    if output:
        for line in output.splitlines():
            s_line = line.strip()
            if not s_line:
                continue
            normalized = parse_error_line(f, s_line)
            file_lines.append(normalized)
            if re.search(r":\s*error:", normalized, re.IGNORECASE) or re.search(r":\s*warning:", normalized, re.IGNORECASE):
                file_errors.append(normalized)

    has_error = (rc != 0) or any(re.search(r":\s*error:", line_item, re.IGNORECASE) for line_item in file_lines)
    if has_error:
        effective_rc = rc if rc != 0 else 1
        status_tag = f"ERRORES (exit {effective_rc})"
        if not file_lines and rc != 0:
            file_errors.append(f"{f}:1: error: Error de sintaxis desconocido (exit {rc})")
            file_lines.append(file_errors[-1])
    else:
        status_tag = "OK"

    return status_tag, file_lines, file_errors, has_error


def _emit_linter_results(
    detailed_results: list[tuple[str, str, list[str]]],
    error_lines: list[str],
    total_files: int,
    total_with_errors: int,
) -> int:
    if total_with_errors == 0:
        print("ESTADO: SIN ERRORES")
        print(f"Total archivos analizados: {total_files}")
        for f, status_tag, lines in detailed_results:
            print(f"== {f} ({status_tag}) ==")
            for line_item in lines:
                print(f"  {line_item}")
        warnings_only = [e for e in error_lines if re.search(r":\s*warning:", e, re.IGNORECASE)]
        if warnings_only:
            print("\n--- ADVERTENCIAS (archivo:línea) ---")
            for w in warnings_only:
                print(f"  {w}")
        print(f"ARCHIVOS_CON_PROBLEMAS=0 DE {total_files} (advertencias: {len(warnings_only)})")
        sys.exit(0)
    else:
        print("ESTADO: ERRORES")
        print(f"ARCHIVOS_CON_PROBLEMAS={total_with_errors} DE {total_files}")
        print("\n--- DETALLE DE ERRORES (archivo:línea) ---")
        for err in error_lines:
            print(f"  {err}")
        print("\n--- DESGLOSE POR ARCHIVO ---")
        for f, status_tag, lines in detailed_results:
            print(f"== {f} ({status_tag}) ==")
            for line_item in lines:
                print(f"  {line_item}")
        sys.exit(1)


def main(argv: list[str] | None = None) -> int:
    if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
        reconfigure = getattr(sys.stdout, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8")
            except (AttributeError, OSError) as exc:
                print(f"[WARN run_sqflint] No se pudo reconfigurar stdout a UTF-8: {exc}", file=sys.stderr)

    args = sys.argv[1:] if argv is None else argv
    if len(args) < 1:
        print("Uso: python run_sqflint.py <archivo.sqf | directorio>")
        sys.exit(2)

    target = args[0]
    if not os.path.exists(target):
        print(f"ERROR: La ruta '{target}' no existe.")
        sys.exit(2)

    files = _collect_target_files(target)
    if not files:
        print(f"ESTADO: NO SE ENCONTRARON ARCHIVOS .sqf EN '{target}'")
        print("El analisis no se ejecuto. Reportar como NO VERIFICADO, nunca como PASA.")
        sys.exit(4)

    sqflint_cmd = locate_sqflint()
    if not sqflint_cmd:
        print("SQFLINT_NO_DISPONIBLE (instala con: pip install sqflint, o preinstálalo fuera del sandbox)")
        sys.exit(3)

    total_with_errors = 0
    detailed_results: list[tuple[str, str, list[str]]] = []
    error_lines: list[str] = []

    for f in files:
        status_tag, file_lines, file_errors, has_error = _lint_single_file(f, sqflint_cmd)
        if has_error:
            total_with_errors += 1
        error_lines.extend(file_errors)
        detailed_results.append((f, status_tag, file_lines))

    return _emit_linter_results(detailed_results, error_lines, len(files), total_with_errors)


if __name__ == "__main__":
    sys.exit(main())

