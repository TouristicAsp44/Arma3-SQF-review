# ==============================================================================
# RESOLUCIÓN DE RUTA E IMPORTACIÓN DE MÓDULOS (D10):
# Este módulo reside en 'skills/arma3-sqf-review/scripts/'. Cuando es ejecutado
# como script o importado desde la raíz del plugin, subdirectorios o arnés de
# pruebas, asegura la inclusión de su directorio contenedor en 'sys.path' para
# permitir la resolución directa de su módulo hermano 'sqf_wiki_reader.py'.
# ==============================================================================
import os
import re
import sys
from dataclasses import asdict, dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Literal

_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPT_DIR))

from sqf_wiki_reader import lookup_syntax_symbol


class ScopeStatus(Enum):
    NOT_LOCAL = "NOT_LOCAL"
    LOCAL = "LOCAL"
    MIXED = "MIXED"
    INDETERMINATE = "INDETERMINATE"


@dataclass
class SQFFinding:
    severity: Literal["BLOQUEANTE", "SUGERENCIA", "NO_VERIFICADO", "INFO"]
    file: str
    line: int
    description: str
    evidence: str
    discipline: str

    def model_dump(self) -> dict[str, Any]:
        return asdict(self)


# Advertencias de scope de sqflint: "Local variable \"_x\" is not from this scope (not private)"
# El linter las reporta como warning, no como error, asi que con rc==0 el codigo previously
# las descartaba. SKILL.md declara esa misma categoria como BLOQUEANTE (P0), de modo que
# el mapeo se hace por patron estable y no por texto libre.
SCOPE_WARNING_RE = re.compile(
    r"not from this scope|not private|is not defined but was used",
    re.IGNORECASE,
)


_COMMENT_OR_STRING_RE = re.compile(
    r'/\*[\s\S]*?\*/|//.*|"(?:[^"]|"")*"|\'(?:[^\']|\'\')*\''
)
_SQF_DECL_TOKEN_RE = re.compile(
    r'"(?:[^"]|"")*"|\'(?:[^\']|\'\')*\'|[a-zA-Z_][a-zA-Z0-9_]*|[\[\],;]'
)


def strip_comments(code: str) -> str:
    """Elimina comentarios de línea y bloque preservando el contenido de cadenas."""
    def replacer(match: re.Match[str]) -> str:
        s = match.group(0)
        if s.startswith("/"):
            return " " * len(s)
        return s

    return _COMMENT_OR_STRING_RE.sub(replacer, code)


def strip_comments_and_strings(code: str) -> str:
    """Elimina comentarios de línea y bloque, y sustituye contenido de cadenas por espacios."""
    def replacer(match: re.Match[str]) -> str:
        s = match.group(0)
        if s.startswith(('/', '/*')):
            return " " * len(s)
        # Cadena entre comillas: preservar las comillas delimitadoras pero vaciar el contenido interior
        return s[0] + (" " * (len(s) - 2)) + s[-1] if len(s) >= 2 else s

    return _COMMENT_OR_STRING_RE.sub(replacer, code)


def _extract_declared_string_vars(code_no_comments: str) -> set[str]:
    """Extrae nombres de variables declaradas con literales en `private` y `params`."""
    declared: set[str] = set()
    tokens = _SQF_DECL_TOKEN_RE.findall(code_no_comments)
    n = len(tokens)
    i = 0
    while i < n:
        low = tokens[i].lower()
        if low == "private" and i + 1 < n:
            nxt = tokens[i + 1]
            if len(nxt) >= 2 and nxt[0] in ('"', "'"):
                declared.add(nxt[1:-1].lower())
                i += 2
                continue
            if nxt == "[":
                depth = 0
                j = i + 1
                while j < n:
                    t = tokens[j]
                    if t == "[":
                        depth += 1
                    elif t == "]":
                        depth -= 1
                        if depth == 0:
                            break
                    elif depth == 1 and len(t) >= 2 and t[0] in ('"', "'"):
                        declared.add(t[1:-1].lower())
                    j += 1
                i = j + 1
                continue
        elif low == "params" and i + 1 < n and tokens[i + 1] == "[":
            depth = 0
            first_in_sub = False
            j = i + 1
            while j < n:
                t = tokens[j]
                if t == "[":
                    depth += 1
                    if depth == 2:
                        first_in_sub = True
                elif t == "]":
                    depth -= 1
                    if depth == 0:
                        break
                elif t == "," and depth == 2:
                    first_in_sub = False
                elif len(t) >= 2 and t[0] in ('"', "'"):
                    if depth == 1:
                        declared.add(t[1:-1].lower())
                    elif depth == 2 and first_in_sub:
                        declared.add(t[1:-1].lower())
                        first_in_sub = False
                j += 1
            i = j + 1
            continue
        i += 1
    return declared


def read_text_robust(path: str | Path) -> tuple[str, str | None]:
    """Lee un archivo de texto SQF/config con detección de codificación y BOM.

    Soporta UTF-8 (con y sin BOM), UTF-16 LE/BE (con BOM) y Windows-1252.
    Retorna (contenido_texto, mensaje_error).
    """
    try:
        raw = Path(path).read_bytes()
    except OSError as e:
        return "", f"Error de E/S al leer archivo: {e}"

    if raw.startswith(b"\xef\xbb\xbf"):
        try:
            return raw.decode("utf-8-sig"), None
        except UnicodeDecodeError as e:
            return "", f"BOM UTF-8 presente pero fallo de decodificación: {e}"
    if raw.startswith(b"\xff\xfe"):
        try:
            return raw.decode("utf-16-le"), None
        except UnicodeDecodeError as e:
            return "", f"BOM UTF-16 LE presente pero fallo de decodificación: {e}"
    if raw.startswith(b"\xfe\xff"):
        try:
            return raw.decode("utf-16-be"), None
        except UnicodeDecodeError as e:
            return "", f"BOM UTF-16 BE presente pero fallo de decodificación: {e}"

    try:
        return raw.decode("utf-8"), None
    except UnicodeDecodeError:
        pass

    try:
        return raw.decode("windows-1252"), None
    except UnicodeDecodeError as e:
        return "", f"Codificación no soportada: {e}"


def evaluate_token_scope(token: str, source_code: str) -> ScopeStatus:
    """Determina si un token aparece asignado/declarado como variable local, distinguiendo posición de comando."""
    if not source_code.strip():
        return ScopeStatus.INDETERMINATE

    # Extraer declaraciones `params`/`private` con literales de cadena ANTES de vaciar strings
    code_no_comments = strip_comments(source_code)
    declared_string_vars = _extract_declared_string_vars(code_no_comments)
    has_string_decl = token.lower() in declared_string_vars

    clean_code = strip_comments_and_strings(source_code)
    escaped = re.escape(token)
    if token.startswith("_"):
        assign_pattern = rf"\b(?:private\s+)?{escaped}\s*=(?!=)"
    else:
        # Las variables sin prefijo '_' son globales en SQF salvo declaración explícita `private`
        assign_pattern = rf"\bprivate\s+{escaped}\s*=(?!=)"
    private_ident_pattern = rf"\bprivate\s+{escaped}\b"

    has_assign = bool(re.search(assign_pattern, clean_code, re.IGNORECASE))
    has_private_ident = bool(re.search(private_ident_pattern, clean_code, re.IGNORECASE))
    is_local_declared = has_string_decl or has_assign or has_private_ident

    if not is_local_declared:
        return ScopeStatus.NOT_LOCAL

    # Posición de comando: precedida de inicio de línea, ;, { o }, y no seguida de =, } u operador de valor
    if token.startswith("_"):
        command_pos_pattern = (
            rf"(?:^|[;{{}}])\s*\b{escaped}\b"
            r"(?!\s*(?:=(?!=)|\}|[+\-*/%]|==|!=|<=|>=|&&|\|\|))"
        )
    else:
        command_pos_pattern = rf"(?:^|[;{{}}])\s*\b{escaped}\b" + r"(?!\s*(?:=(?!=)|\}))"
    has_command_pos = bool(re.search(command_pos_pattern, clean_code, re.MULTILINE | re.IGNORECASE))

    if has_command_pos:
        return ScopeStatus.MIXED
    return ScopeStatus.LOCAL


def _classify_biki_symbol(
    cmd_name: str,
    wiki_dir: Path | None,
) -> tuple[Literal["BLOQUEANTE", "SUGERENCIA", "NO_VERIFICADO", "INFO"], str, str | None]:
    """Consulta un símbolo en BIKI/a3ref y devuelve (severidad, disciplina, mensaje_o_None)."""
    wiki_info = lookup_syntax_symbol(cmd_name, data_dir=wiki_dir)
    if wiki_info is None:
        return "BLOQUEANTE", "Sintaxis", None
    canonical = wiki_info["canonical_name"]
    if cmd_name != canonical:
        return "BLOQUEANTE", "Sintaxis", f"Comando oficial '{canonical}' escrito con casing divergente '{cmd_name}'"
    status = wiki_info.get("status", "ok")
    if status == "broken":
        return "BLOQUEANTE", "Biki", f"Comando oficial reportado como ROTO (broken) en el snapshot: {canonical}"
    if status == "deprecated":
        rep = ", ".join(wiki_info["replaced_by"]) if wiki_info.get("replaced_by") else "sin sustituto"
        return "SUGERENCIA", "Biki", f"Comando oficial deprecado: {canonical} (reemplazado por: {rep}; ver {wiki_info['url']})"
    ver = wiki_info.get("version", "versión no disponible en el snapshot")
    return "INFO", "Biki", f"Comando oficial válido según Biki: {canonical} (desde v{ver}; ver {wiki_info['url']})"


def parse_sqflint_output(
    rc: int,
    stdout: str,
    source_code: str = "",
    file_sources: dict[str, str] | None = None,
    wiki_path: str | Path | None = None,
) -> list[SQFFinding]:
    if rc == 2:
        raise ValueError(f"Error de uso de sqflint (rc=2): {stdout.strip()}")

    if rc == 4 or "NO SE ENCONTRARON ARCHIVOS .sqf" in stdout:
        return [SQFFinding(
            severity="NO_VERIFICADO",
            file="desconocido",
            line=0,
            description="No se encontraron archivos .sqf en el objetivo",
            evidence=stdout.strip(),
            discipline="Sintaxis",
        )]

    if rc == 3 or "SQFLINT_NO_DISPONIBLE" in stdout:
        return [SQFFinding(
            severity="NO_VERIFICADO",
            file="desconocido",
            line=0,
            description="Analizador estático no disponible en el host (SQFLINT_NO_DISPONIBLE)",
            evidence=stdout.strip(),
            discipline="Sintaxis",
        )]

    if "TIMEOUT EXPIRED" in stdout:
        return [SQFFinding(
            severity="NO_VERIFICADO",
            file="desconocido",
            line=0,
            description="El linter fue bloqueado, no se pudo ejecutar o supero el tiempo limite",
            evidence=stdout.strip(),
            discipline="Sistema",
        )]

    pattern = re.compile(r'^(.*?):(\d+):\s*(error|warning):\s*(.*)$', re.IGNORECASE)
    if "Excepción al ejecutar sqflint" in stdout and not any(
        pattern.match(line_text.strip()) for line_text in stdout.splitlines()
    ):
        return [SQFFinding(
            severity="NO_VERIFICADO",
            file="desconocido",
            line=0,
            description="El linter fue bloqueado, no se pudo ejecutar o supero el tiempo limite",
            evidence=stdout.strip(),
            discipline="Sistema",
        )]

    wiki_dir = Path(wiki_path) if wiki_path is not None else None

    normalized_sources: dict[str, str] = {}
    abs_sources: dict[str, str] = {}
    basename_sources: dict[str, list[str]] = {}
    if file_sources:
        for fpath, fcode in file_sources.items():
            norm_k = os.path.normcase(os.path.normpath(fpath))
            normalized_sources[norm_k] = fcode
            abs_k = os.path.normcase(os.path.normpath(os.path.abspath(fpath)))
            abs_sources[abs_k] = fcode
            base_k = os.path.normcase(os.path.basename(fpath))
            basename_sources.setdefault(base_k, []).append(fcode)

    def _resolve_source(fpath: str) -> str:
        if file_sources:
            norm_p = os.path.normcase(os.path.normpath(fpath))
            if norm_p in normalized_sources:
                return normalized_sources[norm_p]
            abs_p = os.path.normcase(os.path.normpath(os.path.abspath(fpath)))
            if abs_p in abs_sources:
                return abs_sources[abs_p]
            base_p = os.path.normcase(os.path.basename(fpath))
            matches = basename_sources.get(base_p, [])
            if len(matches) == 1:
                return matches[0]
        return source_code

    findings: list[SQFFinding] = []
    seen: set[tuple[str, int, str]] = set()
    for line_text in stdout.splitlines():
        match = pattern.match(line_text.strip())
        if match:
            file_path, line_num, level, msg = match.groups()
            key = (file_path, int(line_num), msg)
            if key in seen:
                continue
            seen.add(key)

            if "Excepción al ejecutar sqflint" in msg:
                findings.append(SQFFinding(
                    severity="NO_VERIFICADO",
                    file=file_path,
                    line=int(line_num),
                    description=msg,
                    evidence=line_text,
                    discipline="Sistema",
                ))
                continue

            is_scope = bool(SCOPE_WARNING_RE.search(msg))
            cmd_match = re.search(r"<Variable\(([a-zA-Z0-9_]+)\)>", msg, re.IGNORECASE)
            cmd_name = cmd_match.group(1) if cmd_match is not None else ""

            # PRECEDENCIA DE ÁMBITO SOBRE TRATAMIENTO DE COMANDO (D2):
            # Si el mensaje es un aviso de ámbito, la severidad es BLOQUEANTE y la
            # disciplina es Scope, independientemente de si incluye marcas <Variable(...)>.
            severity: Literal["BLOQUEANTE", "SUGERENCIA", "NO_VERIFICADO", "INFO"]
            if is_scope:
                severity = "BLOQUEANTE"
                discipline = "Scope"
            elif cmd_name:
                effective_source = _resolve_source(file_path)
                scope_status = evaluate_token_scope(cmd_name, effective_source)
                if scope_status in (ScopeStatus.LOCAL, ScopeStatus.MIXED):
                    severity = "BLOQUEANTE"
                    discipline = "Scope"
                elif scope_status == ScopeStatus.INDETERMINATE:
                    sev_biki, disc_biki, msg_biki = _classify_biki_symbol(cmd_name, wiki_dir)
                    if msg_biki is not None:
                        severity = sev_biki
                        discipline = disc_biki
                        msg = msg_biki
                    else:
                        severity = "NO_VERIFICADO"
                        discipline = "Sintaxis"
                        msg = (
                            f"Símbolo '{cmd_name}' no verificable sin código fuente "
                            "ni coincidencia en el snapshot BIKI"
                        )
                else:  # ScopeStatus.NOT_LOCAL
                    sev_biki, disc_biki, msg_biki = _classify_biki_symbol(cmd_name, wiki_dir)
                    severity = sev_biki
                    discipline = disc_biki
                    if msg_biki is not None:
                        msg = msg_biki
            elif level.lower() == "error":
                severity = "BLOQUEANTE"
                discipline = "Sintaxis"
            else:
                severity = "SUGERENCIA"
                discipline = "Sintaxis"

            findings.append(SQFFinding(
                severity=severity,
                file=file_path,
                line=int(line_num),
                description=msg,
                evidence=line_text,
                discipline=discipline,
            ))

    if not findings and rc not in (0, 1):
        findings.append(SQFFinding(
            severity="NO_VERIFICADO",
            file="desconocido",
            line=0,
            description=f"Fallo del linter o rc desconocido (rc={rc})",
            evidence=stdout,
            discipline="Sintaxis",
        ))
    elif not findings and rc == 1:
        findings.append(SQFFinding(
            severity="BLOQUEANTE",
            file="desconocido",
            line=0,
            description="Error de sintaxis o formato no reconocido del linter (rc=1)",
            evidence=stdout,
            discipline="Sintaxis",
        ))
    return findings


# Fuente de verdad de señales de escalado Micro -> Estándar -> Completo (red/MP, rendimiento y ciclo de vida).
# SKILL.md incluye únicamente una prelectura informativa en la sección "Triage de Modo".
NETWORK_SIGNALS_RE = re.compile(
    r"\b(remoteExec|remoteExecCall|publicVariable|publicVariableServer|publicVariableClient"
    r"|addPublicVariableEventHandler|remoteExecutedOwner|setOwner|setGroupOwner"
    r"|isRemoteExecuted|isRemoteExecutedJIP|didJIP|clientOwner"
    r"|BIS_fnc_MP|isDedicated|isServer|hasInterface|HeadlessClient)\b"
    r"|\bsetVariable\s*\[[^\];]*\btrue\b"
    r"|\bsetVariable\s*\[\s*[^,\];]+,\s*(?:[^,\[\];]|\[[^\]]*\])+,\s*(?:true\b|-?\d+|\[)",
    re.IGNORECASE,
)

PERFORMANCE_SIGNALS_RE = re.compile(
    r"\b(while|waitUntil|EachFrame|onEachFrame|Draw3D|allUnits|allGroups|allMissionObjects"
    r"|nearestObjects|nearEntities|createVehicle|createUnit|createGroup|addEventHandler"
    r"|addMissionEventHandler|spawn|execVM)\b",
    re.IGNORECASE,
)

LIFECYCLE_SIGNALS_RE = re.compile(
    r"init\.sqf|initServer\.sqf|initPlayerLocal\.sqf|initPlayerServer\.sqf"
    r"|description\.ext|config\.cpp|CfgRemoteExec|CfgFunctions|CfgMusic|CfgSounds",
    re.IGNORECASE,
)

FULL_COMPLEXITY_SIGNALS_RE = re.compile(
    r"\b(didJIP|isRemoteExecutedJIP|HeadlessClient|profileNamespace|saveProfileNamespace)\b",
    re.IGNORECASE,
)

MICRO_MAX_LINES = 50


def _normalize_files_inventory(files: dict[str, str] | list[Any]) -> list[tuple[str, str]]:
    """Convierte un dict o lista de rutas en pares (ruta_str, contenido)."""
    items: list[tuple[str, str]] = []
    if isinstance(files, dict):
        for fpath, raw in files.items():
            items.append((str(fpath), raw))
    else:
        for f in files:
            p = Path(f)
            if p.is_file():
                content, err = read_text_robust(p)
                raw = content if err is None else ""
            else:
                raw = str(f)
            items.append((str(f), raw))
    return items


def _count_distinct_modules(paths: list[str]) -> int:
    """Cuenta subdirectorios de primer nivel distintos cuando hay múltiples archivos."""
    if len(paths) < 3:
        return 0
    parents = [str(Path(p).resolve().parent) for p in paths]
    try:
        common = Path(os.path.commonpath(parents))
    except ValueError:
        return len(set(parents))
    modules: set[str] = set()
    for p_str in parents:
        rel = Path(p_str).relative_to(common)
        if rel != Path("."):
            modules.add(rel.parts[0])
    return len(modules)


def check_escalation_needed(raw_code: str, current_mode: str) -> str:
    """Escala fuera de Micro si el codigo cumple CUALQUIER criterio de exclusion de SKILL.md."""
    if current_mode != "Micro":
        return current_mode
    if len(raw_code.splitlines()) > MICRO_MAX_LINES:
        return "Estándar"
    clean_code = strip_comments_and_strings(raw_code)
    if (NETWORK_SIGNALS_RE.search(clean_code)
            or PERFORMANCE_SIGNALS_RE.search(clean_code)
            or LIFECYCLE_SIGNALS_RE.search(clean_code)):
        return "Estándar"
    return current_mode


def check_escalation_needed_for_files(files: dict[str, str] | list[Any], current_mode: str) -> str:
    """Escala entre Micro, Estándar y Completo según los umbrales de SKILL.md.

    Un inventario VACIO no es un archivo limpio: no es 'Micro', es 'no se puede decidir'.
    Se lanza ValueError para que la capa de arriba lo trate como NO VERIFICADO y no
    como un veredicto. Un modo concedido por defecto sobre nada es un verde por omision.
    """
    if not files:
        raise ValueError(
            "Inventario vacio: no se encontraron archivos .sqf. No se puede decidir el modo "
            "sobre cero archivos; un inventario vacio NO es 'Micro'. Revisa la ruta de --root "
            "o indica los archivos concretos."
        )
    if current_mode == "Completo":
        return "Completo"

    items = _normalize_files_inventory(files)
    file_count = len(items)
    distinct_modules = _count_distinct_modules([p for p, _ in items])

    if file_count >= 4 or distinct_modules >= 3:
        return "Completo"
    if file_count >= 2:
        for _, raw in items:
            if FULL_COMPLEXITY_SIGNALS_RE.search(strip_comments_and_strings(raw)):
                return "Completo"

    if current_mode != "Micro":
        return current_mode
    if file_count > 1:
        return "Estándar"
    for fpath, raw in items:
        if LIFECYCLE_SIGNALS_RE.search(Path(fpath).name):
            return "Estándar"
        if check_escalation_needed(raw, current_mode) != "Micro":
            return "Estándar"
    return current_mode


def determine_escalation_reason(files: dict[str, str] | list[Any], mode: str) -> str:
    """Determina la causa exacta del escalado o de la permanencia en Micro."""
    if not files:
        return "Sin archivos .sqf detectados en la raíz analizada"
    items = _normalize_files_inventory(files)
    paths = [p for p, _ in items]
    file_names = [Path(p).name for p in paths]

    if mode == "Completo":
        reasons: list[str] = []
        if len(items) >= 4:
            reasons.append(f"{len(items)} archivos (>= 4)")
        modules = _count_distinct_modules(paths)
        if modules >= 3:
            reasons.append(f"{modules} módulos (>= 3)")
        if len(items) >= 2 and any(
            FULL_COMPLEXITY_SIGNALS_RE.search(strip_comments_and_strings(raw)) for _, raw in items
        ):
            reasons.append("señales de JIP / HC / persistencia")
        if reasons:
            return "Escalado a Completo: " + "; ".join(reasons)

    if len(items) > 1:
        if any(name.lower() in {"description.ext", "config.cpp"} for name in file_names):
            return "Scripts de ciclo de vida / configuración detectados"
        return f"Proyecto multi-archivo ({len(items)} archivos .sqf)"

    file_name, code = items[0]
    file_name = Path(file_name).name
    if len(code.splitlines()) > MICRO_MAX_LINES:
        return f"Archivo supera el umbral de {MICRO_MAX_LINES} líneas ({len(code.splitlines())} líneas)"

    clean = strip_comments_and_strings(code)
    if NETWORK_SIGNALS_RE.search(clean):
        return "Señales de red / MP detectadas"
    if PERFORMANCE_SIGNALS_RE.search(clean):
        return "Señales de scheduler / rendimiento detectadas"
    if LIFECYCLE_SIGNALS_RE.search(file_name) or LIFECYCLE_SIGNALS_RE.search(clean):
        return "Scripts de ciclo de vida / configuración detectados"

    if mode == "Micro":
        return "Archivo único autocontenido sin señales de red ni scheduler"
    return "Configuración manual o modo previo preservado"



def format_findings_report(findings: list[SQFFinding], item_9_status: str | None = None) -> str:
    """Produce el informe de hallazgos estructurado de una línea por hallazgo más RESUMEN."""
    lines: list[str] = []
    bloqueantes = 0
    sugerencias = 0
    no_verificado = 0

    for f in findings:
        lines.append(f"[{f.severity}] {f.file}:{f.line} ({f.discipline}): {f.description}")
        if f.severity == "BLOQUEANTE":
            bloqueantes += 1
        elif f.severity == "SUGERENCIA":
            sugerencias += 1
        elif f.severity == "NO_VERIFICADO":
            no_verificado += 1

    if item_9_status == "NO_VERIFICADO" and no_verificado == 0:
        no_verificado = 1

    lines.append(f"RESUMEN: bloqueantes={bloqueantes}; sugerencias={sugerencias}; no_verificado={no_verificado}")
    return "\n".join(lines)


def summarize_escalation(mode: str, reason: str = "") -> str:
    """Produce el informe estructurado del resultado de triage / escalado de modo."""
    lines: list[str] = [f"MODO: {mode}"]
    if reason:
        lines.append(f"MOTIVO: {reason}")
    escalado = "si" if mode != "Micro" else "no"
    lines.append(f"RESUMEN: modo={mode}; escalado={escalado}")
    return "\n".join(lines)


# ==============================================================================
# Auditoría determinista de archivos de configuración (description.ext / config.cpp)
# ==============================================================================

_CONFIG_FILENAMES = frozenset({"description.ext", "config.cpp"})
_CONFIG_SKIP_DIRS = frozenset({".git", "__pycache__", ".pytest_cache", ".venv", "venv"})
_MAX_INCLUDE_DEPTH = 8
_VIRTUAL_MOD_PREFIXES = (
    "a3/",
    "/a3/",
    "ca/",
    "/ca/",
    "z/",
    "/z/",
    "x/",
    "/x/",
    "rhsusf/",
    "/rhsusf/",
    "rhsafrf/",
    "/rhsafrf/",
    "cup/",
    "/cup/",
    "ace/",
    "/ace/",
    "cba/",
    "/cba/",
)
_SOUND_ARRAY_RE = re.compile(r"\bsound\s*\[\s*\]\s*=\s*\{([^}]*)\}", re.IGNORECASE | re.DOTALL)
_SINGLE_PATH_PROP_RE = re.compile(
    r'\b(file|loadScreen|overviewPicture|picture\w*)\s*=\s*"([^"]*)"',
    re.IGNORECASE,
)
_INCLUDE_DIRECTIVE_RE = re.compile(r'^\s*#include\s+(?:"([^"]+)"|<([^>]+)>)', re.MULTILINE | re.IGNORECASE)
_DB_SPACE_RE = re.compile(r"\bdb\s+[+-]\s*\d", re.IGNORECASE)
_FIRST_QUOTED_RE = re.compile(r'"([^"]*)"')
_MODE_ONE_RE = re.compile(r"\bmode\s*=\s*1\s*;", re.IGNORECASE)
_MODE_TWO_RE = re.compile(r"\bmode\s*=\s*2\s*;", re.IGNORECASE)
_MODE_ANY_RE = re.compile(r"\bmode\s*=\s*[012]\s*;", re.IGNORECASE)
_REMOTE_EXEC_CALL_RE = re.compile(
    r"""\bremoteExec(?:Call)?\s*(?:\[\s*(?:"([^"]*)"|'([^']*)')|(?:"([^"]*)"|'([^']*)'))""",
    re.IGNORECASE,
)
_FILE_PROP_RE = re.compile(r'\bfile\s*=\s*"([^"]*)"', re.IGNORECASE)


def _strip_comments_preserve_newlines(code: str) -> str:
    """Elimina comentarios // y /* ... */ preservando saltos de línea y cadenas."""
    def replacer(match: re.Match[str]) -> str:
        s = match.group(0)
        if s.startswith("/"):
            return re.sub(r"[^\n]", " ", s)
        return s

    return _COMMENT_OR_STRING_RE.sub(replacer, code)


def _is_virtual_engine_path(raw_path: str, is_addon_config: bool) -> bool:
    """Indica si una ruta pertenece al motor/mods o es procedural (no en disco local)."""
    stripped = raw_path.strip()
    if not stripped:
        return True
    if stripped.startswith(("#(", "$")):
        return True
    norm = stripped.replace("\\", "/").lower()
    if norm.startswith(_VIRTUAL_MOD_PREFIXES):
        return True
    if is_addon_config and norm.startswith("/"):
        return True
    return False


def _check_ogg_vorbis_header(ogg_path: Path) -> Literal["ok", "invalid", "unreadable"]:
    """Verifica que un archivo .ogg comience con OggS y contenga paquete de identificación Vorbis."""
    try:
        with ogg_path.open("rb") as fh:
            header = fh.read(64)
    except OSError as exc:
        print(f"[WARN sqf_models] No se pudo leer archivo OGG '{ogg_path}': {exc}", file=sys.stderr)
        return "unreadable"
    if header.startswith(b"OggS") and b"\x01vorbis" in header:
        return "ok"
    return "invalid"


def _extract_class_span(clean_text: str, class_name: str) -> tuple[int, int, str] | None:
    """Extrae (inicio_clase, inicio_cuerpo, cuerpo_interno) balanceando llaves."""
    pattern = re.compile(
        rf"\bclass\s+{re.escape(class_name)}\b(?:\s*:\s*[A-Za-z0-9_]+)?\s*\{{",
        re.IGNORECASE,
    )
    match = pattern.search(clean_text)
    if match is None:
        return None

    body_start = match.end()
    depth = 1
    i = body_start
    n = len(clean_text)
    in_string = False

    while i < n:
        ch = clean_text[i]
        if in_string:
            if ch == '"':
                if i + 1 < n and clean_text[i + 1] == '"':
                    i += 2
                    continue
                in_string = False
        else:
            if ch == '"':
                in_string = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return match.start(), body_start, clean_text[body_start:i]
        i += 1
    return None


def _iter_class_spans(clean_text: str) -> list[tuple[str, int, int, str]]:
    """Lista las clases de primer nivel dentro de clean_text con balanceo de llaves."""
    spans: list[tuple[str, int, int, str]] = []
    class_re = re.compile(r"\bclass\s+([A-Za-z0-9_]+)\b(?:\s*:\s*[A-Za-z0-9_]+)?\s*\{", re.IGNORECASE)
    pos = 0
    n = len(clean_text)
    while pos < n:
        match = class_re.search(clean_text, pos)
        if match is None:
            break
        body_start = match.end()
        depth = 1
        i = body_start
        in_string = False
        body_end = -1
        while i < n:
            ch = clean_text[i]
            if in_string:
                if ch == '"':
                    if i + 1 < n and clean_text[i + 1] == '"':
                        i += 2
                        continue
                    in_string = False
            else:
                if ch == '"':
                    in_string = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        body_end = i
                        break
            i += 1
        if body_end == -1:
            break
        spans.append((match.group(1), match.start(), body_start, clean_text[body_start:body_end]))
        pos = body_end + 1
    return spans


def _strip_nested_braces(body: str) -> str:
    """Reemplaza contenido dentro de llaves anidadas por espacios, preservando saltos de línea."""
    out: list[str] = []
    depth = 0
    i = 0
    n = len(body)
    in_string = False

    while i < n:
        ch = body[i]
        if in_string:
            if ch == '"':
                out.append(ch if depth == 0 else " ")
                if i + 1 < n and body[i + 1] == '"':
                    out.append(body[i + 1] if depth == 0 else " ")
                    i += 2
                    continue
                in_string = False
            else:
                out.append("\n" if ch == "\n" else (ch if depth == 0 else " "))
        else:
            if ch == '"':
                in_string = True
                out.append(ch if depth == 0 else " ")
            elif ch == "{":
                depth += 1
                out.append(" ")
            elif ch == "}":
                if depth > 0:
                    depth -= 1
                out.append(" ")
            else:
                out.append("\n" if ch == "\n" else (ch if depth == 0 else " "))
        i += 1
    return "".join(out)


def _extract_immediate_class_names(body: str) -> set[str]:
    """Devuelve nombres (en minúsculas) de las subclases directas del cuerpo dado."""
    immediate = _strip_nested_braces(body)
    return {
        name.lower()
        for name in re.findall(r"\bclass\s+([A-Za-z0-9_]+)\b", immediate, re.IGNORECASE)
    }


def _collect_cfgfunctions_file_overrides(clean_text: str) -> dict[int, str]:
    """Mapea offset absoluto de propiedades `file` dentro de funciones CfgFunctions al `file` de su categoría padre."""
    overrides: dict[int, str] = {}
    cf = _extract_class_span(clean_text, "CfgFunctions")
    if cf is None:
        return overrides
    _, cf_body_start, cf_body = cf
    for _, _, tag_body_start, tag_body in _iter_class_spans(cf_body):
        for _, _, cat_body_start, cat_body in _iter_class_spans(tag_body):
            cat_imm = _strip_nested_braces(cat_body)
            cat_file_match = _FILE_PROP_RE.search(cat_imm)
            if cat_file_match is None:
                continue
            cat_dir = cat_file_match.group(1).strip()
            if not cat_dir:
                continue
            for _, _, fn_body_start, fn_body in _iter_class_spans(cat_body):
                fn_imm = _strip_nested_braces(fn_body)
                for m in _FILE_PROP_RE.finditer(fn_imm):
                    abs_start = cf_body_start + tag_body_start + cat_body_start + fn_body_start + m.start()
                    overrides[abs_start] = cat_dir
    return overrides


def _is_pbo_packaged(cfg_path: Path, base_root: Path) -> bool:
    """Detecta si el proyecto o la ruta de configuración están empaquetados en PBO."""
    if any(part.lower().endswith(".pbo") for part in (*cfg_path.parts, *base_root.parts)):
        return True
    if base_root.is_dir():
        try:
            for entry in base_root.iterdir():
                if entry.is_file() and entry.suffix.lower() == ".pbo":
                    return True
            addons_dir = base_root / "addons"
            if addons_dir.is_dir():
                for entry in addons_dir.iterdir():
                    if entry.is_file() and entry.suffix.lower() == ".pbo":
                        return True
        except OSError as exc:
            print(f"[WARN sqf_models] Error inspeccionando PBO en '{base_root}': {exc}", file=sys.stderr)
            return False
    return False


def _project_invokes_remote_command(
    root: Path,
    allowed_functions: set[str],
) -> tuple[bool, list[str]]:
    """Detecta llamadas remoteExec/remoteExecCall hacia nombres no registrados en Functions."""
    if not root.is_dir():
        return False, []

    saw_readable_sqf = False
    found: list[str] = []
    seen_lower: set[str] = set()

    for cur_dir, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _CONFIG_SKIP_DIRS)
        for fname in sorted(filenames):
            if not fname.lower().endswith(".sqf"):
                continue
            fpath = Path(cur_dir) / fname
            text, err = read_text_robust(fpath)
            if err is not None:
                print(f"[WARN sqf_models] No se pudo leer '{fpath}' al auditar remoteExec: {err}", file=sys.stderr)
                continue
            saw_readable_sqf = True
            clean_sqf = _strip_comments_preserve_newlines(text)
            for match in _REMOTE_EXEC_CALL_RE.finditer(clean_sqf):
                target_name = next((g for g in match.groups() if g is not None), "").strip()
                if not target_name:
                    continue
                low = target_name.lower()
                if low not in allowed_functions and low not in seen_lower:
                    seen_lower.add(low)
                    found.append(target_name)

    if not saw_readable_sqf:
        return False, []
    return bool(found), found


def audit_config_file(
    config_path: str | Path,
    project_root: str | Path | None = None,
    _visited: set[Path] | None = None,
    _depth: int = 0,
) -> list[SQFFinding]:
    """Audita determinísticamente rutas, recursos OGG, #include y CfgRemoteExec en configs Arma 3."""
    cfg_path = Path(config_path)
    base_root = Path(project_root) if project_root is not None else cfg_path.parent
    file_label = str(cfg_path)

    resolved_cfg = cfg_path.resolve()
    visited = _visited if _visited is not None else set()
    if resolved_cfg in visited:
        return []
    visited.add(resolved_cfg)

    raw_text, read_err = read_text_robust(cfg_path)
    if read_err is not None:
        return [
            SQFFinding(
                severity="NO_VERIFICADO",
                file=file_label,
                line=0,
                description=f"No se pudo leer archivo de configuración ({read_err})",
                evidence=read_err,
                discipline="Sistema",
            )
        ]

    clean = _strip_comments_preserve_newlines(raw_text)
    is_addon_config = cfg_path.name.lower() == "config.cpp"
    is_pbo = _is_pbo_packaged(cfg_path, base_root)
    findings: list[SQFFinding] = []

    def check_path(
        val: str,
        line_no: int,
        expect_dir_ok: bool,
        evidence: str,
        extra_base: str | None = None,
    ) -> Path | None:
        has_non_ascii = any(ord(ch) > 127 for ch in val)
        if has_non_ascii:
            findings.append(
                SQFFinding(
                    severity="BLOQUEANTE",
                    file=file_label,
                    line=line_no,
                    description=(
                        f"Ruta con caracteres no-ASCII en configuración ('{val}'): "
                        "el motor RV en Windows resuelve rutas ANSI/VFS y falla silenciosamente; "
                        "usar solo ASCII (P0 #6)"
                    ),
                    evidence=evidence,
                    discipline="Config",
                )
            )

        if _is_virtual_engine_path(val, is_addon_config):
            return None

        rel = val.lstrip("\\/").replace("\\", "/")
        candidate = cfg_path.parent / rel
        if extra_base and not candidate.exists():
            base_rel = extra_base.lstrip("\\/").replace("\\", "/")
            alt = cfg_path.parent / base_rel / rel
            if alt.exists():
                candidate = alt
            elif base_root != cfg_path.parent:
                alt_root = base_root / base_rel / rel
                if alt_root.exists():
                    candidate = alt_root
        if base_root != cfg_path.parent and not candidate.exists():
            candidate = base_root / rel

        exists = (candidate.is_file() or candidate.is_dir()) if expect_dir_ok else candidate.is_file()
        if not exists:
            if is_pbo:
                findings.append(
                    SQFFinding(
                        severity="NO_VERIFICADO",
                        file=file_label,
                        line=line_no,
                        description=(
                            f"Ruta de recurso no verificable en disco ('{val}'): "
                            "proyecto empaquetado en PBO"
                        ),
                        evidence=evidence,
                        discipline="Config",
                    )
                )
            elif is_addon_config:
                findings.append(
                    SQFFinding(
                        severity="SUGERENCIA",
                        file=file_label,
                        line=line_no,
                        description=(
                            f"Ruta de recurso '{val}' no verificable desde la raiz del proyecto "
                            "(ruta relativa a la raiz del addon); confirmar sobre el addon empaquetado"
                        ),
                        evidence=evidence,
                        discipline="Config",
                    )
                )
            else:
                findings.append(
                    SQFFinding(
                        severity="BLOQUEANTE",
                        file=file_label,
                        line=line_no,
                        description=f"Ruta de recurso inexistente en disco ('{val}') (P0 #6)",
                        evidence=evidence,
                        discipline="Config",
                    )
                )
            return None

        if candidate.is_file() and candidate.suffix.lower() == ".ogg":
            ogg_status = _check_ogg_vorbis_header(candidate)
            if ogg_status == "unreadable":
                findings.append(
                    SQFFinding(
                        severity="NO_VERIFICADO",
                        file=file_label,
                        line=line_no,
                        description=f"No se pudo leer cabecera del archivo de audio '{val}'",
                        evidence=evidence,
                        discipline="Audio",
                    )
                )
            elif ogg_status == "invalid":
                findings.append(
                    SQFFinding(
                        severity="BLOQUEANTE",
                        file=file_label,
                        line=line_no,
                        description=(
                            f"Archivo de audio '{val}' no tiene cabecera Ogg Vorbis válida "
                            "(OggS/vorbis) (P0 #6)"
                        ),
                        evidence=evidence,
                        discipline="Audio",
                    )
                )
        return candidate

    # Reglas A/B/C/D en sound[] = { "ruta", volumen, pitch }
    for match in _SOUND_ARRAY_RE.finditer(clean):
        inner = match.group(1)
        inner_offset = match.start(1)
        m_path = _FIRST_QUOTED_RE.search(inner)
        if m_path is not None:
            val = m_path.group(1)
            line_no = clean[: inner_offset + m_path.start()].count("\n") + 1
            check_path(val, line_no, False, match.group(0).strip())
            rest = inner[m_path.end():]
            m_db = _DB_SPACE_RE.search(rest)
            if m_db is not None:
                db_line = clean[: inner_offset + m_path.end() + m_db.start()].count("\n") + 1
                findings.append(
                    SQFFinding(
                        severity="SUGERENCIA",
                        file=file_label,
                        line=db_line,
                        description=(
                            "Volumen en sound[] usa espacios alrededor de 'db' "
                            "(ej. 'db + 0'); usar float ('1') o 'db+0' sin espacios "
                            "para compatibilidad con herramientas PBO"
                        ),
                        evidence=m_db.group(0),
                        discipline="Config",
                    )
                )

    # Reglas A/B/C en propiedades de ruta única (incluye picture* y file relativo en CfgFunctions)
    cfgfunctions_overrides = _collect_cfgfunctions_file_overrides(clean)
    for match in _SINGLE_PATH_PROP_RE.finditer(clean):
        prop = match.group(1).lower()
        val = match.group(2)
        line_no = clean[: match.start()].count("\n") + 1
        parent_dir = cfgfunctions_overrides.get(match.start()) if prop == "file" else None
        check_path(val, line_no, prop == "file", match.group(0).strip(), extra_base=parent_dir)

    # Reglas A/B y auditoría recursiva en directivas #include "..." / #include <...>
    for match in _INCLUDE_DIRECTIVE_RE.finditer(clean):
        val = match.group(1) if match.group(1) is not None else match.group(2)
        is_quoted = match.group(1) is not None
        line_no = clean[: match.start()].count("\n") + 1
        if not is_quoted and _is_virtual_engine_path(val, is_addon_config):
            continue
        inc_path = check_path(val, line_no, False, match.group(0).strip())
        if inc_path is not None and inc_path.is_file():
            if _depth < _MAX_INCLUDE_DEPTH:
                findings.extend(
                    audit_config_file(
                        inc_path,
                        project_root=base_root,
                        _visited=visited,
                        _depth=_depth + 1,
                    )
                )
            else:
                findings.append(
                    SQFFinding(
                        severity="NO_VERIFICADO",
                        file=file_label,
                        line=line_no,
                        description=f"Límite de profundidad de #include ({_MAX_INCLUDE_DEPTH}) alcanzado en '{val}'",
                        evidence=match.group(0).strip(),
                        discipline="Config",
                    )
                )

    # Reglas E y F: CfgRemoteExec (Commands omitido o sin mode explícito + mode = 2 explícito)
    cre = _extract_class_span(clean, "CfgRemoteExec")
    if cre is not None:
        cre_pos, cre_body_start, cre_body = cre
        fn_span = _extract_class_span(cre_body, "Functions")
        cmd_span = _extract_class_span(cre_body, "Commands")

        fn_imm = ""
        if fn_span is not None:
            _, fn_body_start, fn_body = fn_span
            fn_imm = _strip_nested_braces(fn_body)
            m_fn2 = _MODE_TWO_RE.search(fn_imm)
            if m_fn2 is not None:
                abs_pos = cre_body_start + fn_body_start + m_fn2.start()
                line_no = clean[:abs_pos].count("\n") + 1
                findings.append(
                    SQFFinding(
                        severity="BLOQUEANTE",
                        file=file_label,
                        line=line_no,
                        description=(
                            "CfgRemoteExec >> Functions declara mode = 2 "
                            "(ejecucion remota arbitraria en MP publicado) (P0 #5)"
                        ),
                        evidence=m_fn2.group(0),
                        discipline="CfgRemoteExec",
                    )
                )

        cmd_imm = ""
        if cmd_span is not None:
            _, cmd_body_start, cmd_body = cmd_span
            cmd_imm = _strip_nested_braces(cmd_body)
            m_cmd2 = _MODE_TWO_RE.search(cmd_imm)
            if m_cmd2 is not None:
                abs_pos = cre_body_start + cmd_body_start + m_cmd2.start()
                line_no = clean[:abs_pos].count("\n") + 1
                findings.append(
                    SQFFinding(
                        severity="BLOQUEANTE",
                        file=file_label,
                        line=line_no,
                        description=(
                            "CfgRemoteExec >> Commands declara mode = 2 "
                            "(ejecucion remota arbitraria en MP publicado) (P0 #5)"
                        ),
                        evidence=m_cmd2.group(0),
                        discipline="CfgRemoteExec",
                    )
                )

        commands_unrestricted = (cmd_span is None) or (not _MODE_ANY_RE.search(cmd_imm))
        if fn_span is not None and _MODE_ONE_RE.search(fn_imm) and commands_unrestricted:
            allowed_fns = _extract_immediate_class_names(fn_span[2])
            scan_root = base_root if base_root.is_dir() else cfg_path.parent
            invokes_cmd, cmds = _project_invokes_remote_command(scan_root, allowed_fns)
            cre_line = clean[:cre_pos].count("\n") + 1
            reason_clause = (
                "omite 'class Commands'"
                if cmd_span is None
                else "declara 'class Commands' sin 'mode = 1;' explícito"
            )
            if invokes_cmd:
                findings.append(
                    SQFFinding(
                        severity="BLOQUEANTE",
                        file=file_label,
                        line=cre_line,
                        description=(
                            f"CfgRemoteExec define Functions con mode = 1 pero {reason_clause} "
                            f"y el proyecto invoca comandos remotos ({', '.join(cmds)}) "
                            "(queda abierto en mode = 2 por defecto; declarar whitelist explícita en Commands) (P0 #5)"
                        ),
                        evidence="class CfgRemoteExec",
                        discipline="CfgRemoteExec",
                    )
                )
            else:
                findings.append(
                    SQFFinding(
                        severity="SUGERENCIA",
                        file=file_label,
                        line=cre_line,
                        description=(
                            f"CfgRemoteExec define Functions con mode = 1 pero {reason_clause} "
                            "(queda abierto en mode = 2 por defecto); "
                            "se recomienda declarar una whitelist explicita en Commands"
                        ),
                        evidence="class CfgRemoteExec",
                        discipline="CfgRemoteExec",
                    )
                )

    # Deduplicar preservando orden y ordenar por línea/severidad
    deduped: list[SQFFinding] = []
    seen_keys: set[tuple[str, int, str, str, str]] = set()
    for f in findings:
        k = (f.file, f.line, f.severity, f.discipline, f.description)
        if k not in seen_keys:
            seen_keys.add(k)
            deduped.append(f)

    deduped.sort(key=lambda f: (f.line, f.severity, f.file))
    return deduped


def audit_project_configs(root: str | Path) -> list[SQFFinding]:
    """Audita todos los archivos description.ext y config.cpp bajo una ruta dada."""
    root_path = Path(root)
    if root_path.is_file():
        if root_path.name.lower() in _CONFIG_FILENAMES:
            return audit_config_file(root_path, project_root=root_path.parent)
        return []
    if not root_path.is_dir():
        return []

    findings: list[SQFFinding] = []
    for cur_dir, dirnames, filenames in os.walk(root_path):
        dirnames[:] = sorted(d for d in dirnames if d not in _CONFIG_SKIP_DIRS)
        for fname in sorted(filenames):
            if fname.lower() in _CONFIG_FILENAMES:
                findings.extend(audit_config_file(Path(cur_dir) / fname, project_root=root_path))
    return findings

