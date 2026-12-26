# Changelog — `arma3-sqf-review`

Todas las novedades relevantes de este plugin se documentan aquí.
El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y el versionado
semántico ([SemVer](https://semver.org/lang/es/)).

## [2.2.0] — 2026-12-26

Endurecimiento de confiabilidad operativa, eliminación de falsos positivos/negativos y fallos silenciados en los 6 scripts productivos, tipado `mypy` estricto, reglas ampliadas de `ruff`, paridad de versiones y cobertura de regresión en perfiles completo y degradado (solo lectura).

### Añadido

- **Validación recursiva de `#include` y mejoras en `audit_config_file` (`scripts/sqf_models.py`)**:
  - Resolución recursiva de `#include "..."` / `<...>` con protección contra ciclos (`_visited`) y límite de profundidad (`_MAX_INCLUDE_DEPTH = 8`).
  - Detección de `remoteExec "cmd"` sin corchetes, `class Commands {}` sin `mode` explícito, rutas virtuales de mods (`\z\ace\...`, `\x\...`, `\rhsusf\...`, etc.) y `file` relativo dentro de `CfgFunctions`.
  - Lectura robusta (`read_text_robust`: UTF-8 BOM, UTF-16 LE/BE, UTF-8, Windows-1252) con reporte explícito `NO_VERIFICADO` ante archivos o `.ogg` ilegibles.
- **Nuevas utilidades compartidas y contratos explícitos**:
  - `split_markdown_row` y `_escape_like` en `scripts/sqf_wiki_reader.py`; esquema SQLite `1.1` con clave primaria compuesta `(key, kind)` en `symbols` (`scripts/wiki_db_builder.py`).
  - `tests/test_version_parity.py` validando paridad exacta de versión entre `plugin.json`, `pyproject.toml`, `README.md` y `CHANGELOG.md`, además de ausencia de cachés/`*.pyc`.

### Cambiado

- **Códigos de salida diferenciados (`BREAKING` respecto a ambigüedades previas)**:
  - `scripts/run_sqflint.py`: exit `4` para inventario/directorio vacío (separado de exit `3` cuando `sqflint` no está disponible) y exit `2` para argumentos inválidos.
  - `scripts/sqf_orchestrator.py`: exit `20` (`EXIT_IN_PROGRESS` / `ESTADO: EN_PROGRESO`) cuando quedan bloqueantes con iteraciones pendientes; exit `10` (`EXIT_UNVERIFIED`) ante `NO_VERIFICADO` en config-only, `--mode-query` con error de lectura o `rc in (3, 4)` con motivo real.
- **Escalado de triage y correlación Ítem 9 (`scripts/sqf_models.py`, `scripts/sqf_orchestrator.py`)**:
  - `MICRO_MAX_LINES = 50`, escalado automático a `Estándar` (`> 50` líneas) y `Completo` (`>= 4` archivos, `>= 3` módulos, o `>= 2` archivos con señales JIP/HC/persistencia) cuando no hay `--mode` explícito.
  - Correlación por ruta completa normalizada en `compute_item_9_report` (evita colisiones entre `a/init.sqf` y `b/init.sqf`).
- **Seguridad y atomicidad en caché/SQLite (`scripts/sqf_wiki_reader.py`, `scripts/wiki_db_builder.py`, `scripts/sync_wiki_cache.py`)**:
  - Conexión SQLite en modo solo lectura (`mode=ro`, fallback `immutable=1`) e importación sin E/S (`DEFAULT_WIKI_PATH` diferido).
  - Construcción atómica de SQLite (`tempfile.mkstemp` + `PRAGMA integrity_check` + `replace`) y verificación de paridad al 100 % de los 5 JSON de `a3ref`.
  - Escritura atómica y respaldo con microsegundos en `sync_wiki_cache.py`; aborto honesto (`NO_VERIFICADO`) si falta `a3ref` o hay `0` filas verificadas.
  - `update_wiki` sincroniza solo `[root]` por defecto (`include_parent=False`, opt-in `--include-parent`).
  - `pyproject.toml` y `requirements-dev.txt`: retirada de `platformdirs` huérfano, incorporación de `mypy>=1.10.0` en desarrollo, reglas `ruff` ampliadas (`B`, `BLE`, `S110`, `S112`, `UP`, `PLW1510`) y override `mypy` para `sqf.*`.
  - `.github/workflows/ci.yml`: añadidas compuertas de `mypy skills/arma3-sqf-review/scripts`, bloqueo de capturas ciegas `except Exception:`/`except:` y `tests/test_version_parity.py` en la etapa estructural.
- **`SKILL.md`**: etiquetas de bloque de código actualizadas de `bat` a `bash` preservando el presupuesto combinado.

### Corregido

- **Falsos positivos y aislamiento en linter (`scripts/run_sqflint.py`, `scripts/sqf_models.py`)**:
  - `evaluate_token_scope` sensible a mayúsculas/minúsculas corregido (`re.IGNORECASE`), variables globales sin `_` ya no se consideran locales sin `private`/`params`, y expresiones de valor/retorno ya no se marcan en posición de comando.
  - Propagación de `wiki_path` en `parse_sqflint_output`, `ScopeStatus.INDETERMINATE` sin inventar `BLOQUEANTE (Scope)`, y aislamiento de excepciones por archivo sin borrar hallazgos de otros archivos.
- **Fallos silenciados eliminados**: reemplazadas todas las capturas ciegas `except Exception: pass` en los scripts productivos por excepciones específicas y advertencias trazables en `stderr`; `lookup_syntax_symbol` ya no hace fallback si SQLite válido responde `None`; `load_wiki_cache_md` no descarta filas con la palabra `"Comando"` ni rompe celdas con `||` en backticks.
- **Compatibilidad Windows en SQLite (`scripts/sqf_wiki_reader.py`, `tests/test_sqf_wiki_reader.py`)**: URI solo lectura construida con `Path.as_uri()` (seguro con rutas Windows y espacios) y cierre explícito de conexiones antes de `chmod` o reemplazo (`clear_caches()` / `contextlib.closing`).
- **Continuación de notas (`scripts/sqf_orchestrator.py`)**: lectura de `notas_revision.txt` antes de archivarla (timestamp con microsegundos) y validación estricta de `isinstance(loaded_state, dict)`.

### Eliminado

- Flag muerto `--jobs` en `scripts/wiki_db_builder.py`.
- Dependencia de desarrollo no utilizada `platformdirs>=4.0.0` en `pyproject.toml` y `requirements-dev.txt`.

---

## [2.1.0] — 2026-12-21

Auditoría determinista de integridad de rutas, recursos de audio y configuración `CfgRemoteExec` en `description.ext` y `config.cpp`, junto con alineación documental de los subagentes y referencias SSOT (sin modificar `SKILL.md` ni `rules/AGENTS.md`; presupuesto preservado en `7631 / 7680 B`).

### Añadido

- **Auditoría determinista de configuración (`scripts/sqf_models.py`, integrada en `scripts/sqf_orchestrator.py --lint`)**:
  - **Regla A**: detección de rutas con caracteres no-ASCII en `CfgMusic`, `CfgSounds`, `CfgFunctions`, `loadScreen`, `overviewPicture`, claves `picture*` y `#include` (`BLOQUEANTE`, `P0 #6`).
  - **Regla B**: verificación de existencia en disco resuelta primero contra la raíz del propio archivo de configuración (`description.ext` → `BLOQUEANTE`; `config.cpp` de addon no verificable desde raíz de proyecto → `SUGERENCIA`; proyecto empaquetado en PBO → `NO_VERIFICADO`), eximiendo rutas virtuales del motor (`a3\...`, `#(...)`, prefijos PBO).
  - **Regla C**: validación de cabecera binaria Ogg Vorbis (`OggS` + `vorbis`) en archivos `.ogg` existentes (`BLOQUEANTE`, `Audio`, `P0 #6`).
  - **Regla D**: aviso sobre espacios en `db + 0` dentro de entradas `sound[]` (`SUGERENCIA`, preferir `1` o `db+0`).
  - **Regla E**: detección condicional de `class Commands` omitido cuando `CfgRemoteExec >> Functions` declara `mode = 1` en su cuerpo inmediato (`BLOQUEANTE`, `P0 #5` si el proyecto invoca comandos remotos fuera de `Functions`; `SUGERENCIA` en caso contrario).
  - **Regla F**: detección de `mode = 2` explícito en el cuerpo inmediato de `CfgRemoteExec >> Functions` o `CfgRemoteExec >> Commands` (`BLOQUEANTE`, `P0 #5`).
- **Golden y suite de pruebas**:
  - Nuevo golden determinista `evals/goldens/g06b_p06_config_nonascii_assets/` (`description.ext` + `expected.json`).
  - Nueva suite `tests/test_config_audit.py` cubriendo reglas A–F, cobertura genérica `picture*`, deduplicación A/B, degradación addon/PBO e integración con `run_lint`.
  - Cobertura parametrizada de goldens de configuración en `tests/test_goldens.py`.

### Cambiado

- **Documentos SSOT y subagentes**: actualizados `references/rubrica.md` (filas 6, 10 y nueva fila 11), `references/sqf-standards.md` (Regla 8 y nueva Regla 12), `references/checklist-entrega.md` (`A.4`, `C.2`, `C.5`), `agents/sqf-mission-config-auditor.md` (propiedad exclusiva, puntos 1, 2, nuevo punto 8 y limitación conocida L1) y `agents/sqf-locality-auditor.md` (patrón JIP en cues puntuales de `playMusic`).
- **Preservación de Ítem 9 en `run_lint`**: las ramas de archivo único de configuración y directorio solo-config emiten ahora el bloque de Ítem 9 (`compute_item_9_report`) con su estado honesto, manteniendo exit `0` ante hallazgos `BLOQUEANTE`.
- **Detección de ciclo de vida**: ampliado `LIFECYCLE_SIGNALS_RE` en `sqf_models.py` con `CfgMusic` y `CfgSounds`.

### Corregido

- **Deduplicación Regla A/B**: una ruta no-ASCII cuyo recurso tampoco existe en disco reporta ahora ambos hallazgos (no-ASCII + inexistencia); la inexistencia solo se suprime cuando el archivo existe en disco bajo nombre Unicode.
- **Anclaje de `mode` en `CfgRemoteExec`**: la comprobación de `mode = 1` y `mode = 2` se limita al cuerpo inmediato de `Functions`/`Commands`, evitando falsos positivos por claves anidadas en subclases.

---

## [2.0.0] — 2026-11-25

Consolidación arquitectónica del plugin `arma3-sqf-review` (Plan Maestro Fases 0–3): motor determinista Python estabilizado sin falsos positivos de scope, gobernanza SSOT con Capa 0 ultra-compacta, alineación estricta de los 11 subagentes, fronteras limpias de empaquetado/CI y portabilidad sin rutas absolutas.

### Añadido

- **Documentos de Fuente Única de Verdad (SSOT) — Fase 1**:
  - `skills/arma3-sqf-review/references/invariants.md`: invariantes canónicos de localidad, servidor dedicado, JIP y severidades P0.
  - `skills/arma3-sqf-review/references/rubrica.md`: criterios unificados de severidad (`BLOQUEANTE`, `SUGERENCIA`, `NO_VERIFICADO`, `INFO`) y matriz de participación por modo.
  - `skills/arma3-sqf-review/references/report_format.md`: formato canónico de informe y contrato `RESUMEN: bloqueantes=N; sugerencias=M; no_verificado=K`.
  - `skills/arma3-sqf-review/references/cba-ace3.md`: guía modular de CBA y ACE3 extraída de `sqf-standards.md` para carga condicional.
  - `agents/README.md`: índice operativo y mapa de responsabilidades del equipo de 11 subagentes.
- **Empaquetado y distribución — Fase 2**:
  - `MANIFEST.in` en la raíz incluyendo `skills/`, `agents/`, `rules/`, `tests/`, `evals/`, `assets/logo.png`, `plugin.json`, `LICENSE`, `README.md` y `CHANGELOG.md`, excluyendo cachés y artefactos de compilación.
  - `CHANGELOG.md` siguiendo Keep a Changelog y SemVer.
- **Suite de tests estructurales, evaluación golden y gate de CI — Fases 2 y 3**:
  - `tests/test_no_absolute_paths.py`: bloqueo de rutas absolutas hardcodeadas en código y documentación productiva.
  - `tests/test_no_stale_references.py`: verificación de existencia en disco de todas las referencias en `SKILL.md`, `agents/*.md` y `references/*.md`.
  - `tests/test_skill_structure.py`: validación de frontmatter, documentos SSOT, contrato `RESUMEN`, presupuestos de tamaño de contexto y separación producción/pruebas (6 módulos productivos).
  - Suite golden en `evals/goldens/` y `tests/test_goldens.py` integrada en el pipeline de CI.
- **Base de conocimiento SQLite/FTS5 y referencias modulares — Fase 3**:
  - `skills/arma3-sqf-review/scripts/wiki_db_builder.py`: constructor determinista de índice SQLite con FTS5 a partir de los JSON de `a3ref` (`build`, `stats`, `verify`, `query`), integrado con degradación controlada `SIN_REPLICA` hacia `references/wiki-cache.md` en `sqf_wiki_reader.py`.
  - `skills/arma3-sqf-review/references/ui-hpp.md`: guía modular dedicada a interfaces UI/Dialogs (`.hpp`, `RscTitles`, `CfgFunctions`, `safeZone*`).
  - Cobertura de reglas de Headless Client (`setGroupOwner`) y PFH *unscheduled* (`canSuspend == false`), junto con `references/cba-ace3.md` para ecosistemas CBA/ACE3.
- **Soporte ampliado de señales MP/HC y lectura robusta — Fase 0**:
  - Detección de `setVariable` con targets numéricos, array o booleanos y comandos modernos (`setGroupOwner`, `isRemoteExecuted`, `isRemoteExecutedJIP`, `didJIP`, `clientOwner`) en `sqf_models.py`.
  - Soporte `file_sources` en `parse_sqflint_output()` para resolver el código fuente por archivo en auditorías de directorios.

### Cambiado

- **Motor determinista Python (`scripts/sqf_models.py`, `scripts/sqf_orchestrator.py`, `scripts/run_sqflint.py`) — Fase 0**:
  - Reubicado `run_sqflint.py` desde `references/` a `scripts/` con soporte in-process para `SQFWarning`.
  - Autocontención de `sys.path` y modo solo lectura (`PYTHONDONTWRITEBYTECODE=1`, `sys.dont_write_bytecode = True`) en `sqf_orchestrator.py`.
  - `mode_query()` utiliza `read_sqf_file_robust` (UTF-8 con/sin BOM, UTF-16, Windows-1252) y detecta `description.ext` y `config.cpp`.
- **Gobernanza de contexto y alineación de subagentes — Fase 1**:
  - Compactación de `rules/AGENTS.md` y `skills/arma3-sqf-review/SKILL.md` hacia una Capa 0 ligera con carga progresiva de referencias.
  - Alineación de los 11 subagentes (`agents/*.md`): eliminación de redefiniciones locales de `Bloqueante`, asignación de dueño único P0, homogeneización del contrato `RESUMEN` y limpieza de notas de borrador.
  - Poda de `references/checklist-entrega.md` (-41 % de tamaño manteniendo todos los bloques A–I) y sincronización del checklist Micro en `references/sqf-standards.md`.
- **Empaquetado, CI y documentación — Fases 2 y 3**:
  - Declaración de los **6 módulos productivos** (`sqf_models`, `sqf_orchestrator`, `sqf_wiki_reader`, `sync_wiki_cache`, `run_sqflint`, `wiki_db_builder`) en `pyproject.toml` y `tests/test_skill_structure.py`.
  - Consolidación de `requirements.txt` en la raíz alineado con `stdlib` puro + extra `[linter]`.
  - Refuerzo de `.github/workflows/ci.yml` con `ruff check .`, tests estructurales obligatorios, suite golden (`tests/test_goldens.py`) y cobertura acotada a módulos productivos.
  - Actualización de `README.md` reemplazando la referencia obsoleta `cargo install sqflint` por `pip install .[linter]` / `pip install "sqflint>=0.3.2"` y documentando `SQF_WIKI_DB_PATH`, `SQF_WIKI_DATA_PATH`, `wiki_db_builder.py` y el fallback `SIN_REPLICA`.
  - Optimización de `assets/logo.png`: reducción de 1.054.417 bytes (1,05 MB) a **44.281 bytes (43,2 KB)** (>95 % de ahorro) preservando identidad visual.
- **Portabilidad, conocimiento BIKI y normalización — Fase 3**:
  - Endurecimiento de la resolución portable de la réplica offline BIKI (`a3ref`) con índice SQLite/FTS5 (`wiki_db_builder.py`), degradación explícita `SIN_REPLICA` y eliminación de rutas dependientes de entorno en `sync_wiki_cache.py`.
  - Compactación de `references/wiki-cache.md` (-45,4 % de tamaño) con localidad de `addAction` corregida a `AG | EL` verificada contra `a3ref`.
  - Normalización de severidad `INFO` para resultados `status == "ok"` en `sqf_models.py`.

### Corregido

- **Evaluación de scope (`evaluate_token_scope`) — Fase 0**: extracción de declaraciones `params` y `private` con literales antes de eliminar cadenas y corrección de falsos positivos `BLOQUEANTE (Scope)` en auditorías de directorios con comandos modernos.
- **Escalado Micro → Estándar — Fase 0**: `check_escalation_needed_for_files()` evalúa ahora los nombres de archivo de ciclo de vida (`initServer.sqf`, `initPlayerLocal.sqf`, `init.sqf`, etc.) además del contenido.
- **Enlace roto en documentación — Fase 1**: corregido enlace de esquema local absoluto en `references/checklist-entrega.md` a ruta relativa `diferencial-misiones-addons.md`.

### Eliminado

- **`skills/arma3-sqf-review/scripts/fake_linter.py` (movido a `tests/fixtures/fake_linter.py`) — Fase 2**: separación estricta entre scripts productivos y fixtures de pruebas.
- **Residuos de dependencias y fixtures — Fase 2**: retirada de `anyio>=4.0.0` huérfano, supresión de `skills/arma3-sqf-review/scripts/requirements.txt` duplicado y eliminación del archivo huérfano `fixtures/test_scope.sqf`.

---

## [1.1.0] — 2026-11-18

Versión estable inicial del plugin `arma3-sqf-review` para Antigravity.

### Añadido

- **Equipo colegiado de 11 subagentes especializados** (`agents/*.md`): `sqf-architect`, `sqf-developer`, `sqf-locality-auditor`, `sqf-innovator`, `sqf-static-analyzer`, `sqf-best-practices-reviewer`, `sqf-performance-auditor`, `sqf-mission-config-auditor`, `sqf-claim-verifier`, `sqf-test-plan-generator` y `sqf-doc-writer`.
- **Motor determinista en Python** (`skills/arma3-sqf-review/scripts/sqf_orchestrator.py` y `sqf_models.py`): clasificación automática de modos (`Micro`, `Estándar`, `Completo`), normalización de severidades del linter y puerta de calidad T09 (máximo 3 iteraciones).
- **Integración in-process de `sqflint`**: ejecución portable por módulo Python sin depender de binarios externos del sistema.
- **Soporte de réplica offline BIKI (`a3ref`)**: utilidades `sqf_wiki_reader.py` y `sync_wiki_cache.py` con degradación honesta a `NO VERIFICADO`.
- **Higiene de repositorio y CI**: `pyproject.toml` con extras `linter` y `dev`, `.gitattributes`, `.gitignore`, `CONTRIBUTING.md`, plantillas de issues, configuración de `ruff` y suite inicial de 48 pruebas unitarias y de integración.

[2.2.0]: https://github.com/TouristicAsp44/Arma3-SQF-review/releases/tag/v2.2.0
[2.1.0]: https://github.com/TouristicAsp44/Arma3-SQF-review/releases/tag/v2.1.0
[2.0.0]: https://github.com/TouristicAsp44/Arma3-SQF-review/releases/tag/v2.0.0
[1.1.0]: https://github.com/TouristicAsp44/Arma3-SQF-review/releases/tag/v1.1.0
