# Changelog — `arma3-sqf-review`

Todas las novedades relevantes de este plugin se documentan aquí.
El formato sigue [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y el versionado
semántico ([SemVer](https://semver.org/lang/es/)).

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

[2.0.0]: https://github.com/TouristicAsp44/Arma3-SQF-review/releases/tag/v2.0.0
[1.1.0]: https://github.com/TouristicAsp44/Arma3-SQF-review/releases/tag/v1.1.0
