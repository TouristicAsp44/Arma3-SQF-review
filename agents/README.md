# Subagentes del Plugin `arma3-sqf-review`

Este directorio (`agents/`) contiene las definiciones de los **11 subagentes** de Google Antigravity que colaboran con el orquestador principal definido en [`skills/arma3-sqf-review/SKILL.md`](../skills/arma3-sqf-review/SKILL.md).

## 1. Regla de Precedencia Estricta (SSOT)

Los documentos canónicos del plugin constituyen la **única fuente de verdad técnica y normativa**:

1. [`skills/arma3-sqf-review/references/invariants.md`](../skills/arma3-sqf-review/references/invariants.md) — 7 Bloqueantes P0, Puerta de Verificación, Honestidad Técnica, Precedencia y Propiedad de reglas.
2. [`skills/arma3-sqf-review/references/rubrica.md`](../skills/arma3-sqf-review/references/rubrica.md) — Clasificación exacta de criterios adicionales (`Bloqueante (P0)` vs `Sugerencia`) y matriz de participación por modo.
3. [`skills/arma3-sqf-review/references/report_format.md`](../skills/arma3-sqf-review/references/report_format.md) — Esquema `REPORT_SCHEMA_VERSION: 1`, contrato obligatorio `RESUMEN: bloqueantes=N; sugerencias=M; no_verificado=K`, plantillas de entrega (mínima en Micro y de 10 ítems en Estándar/Completo) y cómputo de `Estado global`.
4. [`skills/arma3-sqf-review/references/sqf-standards.md`](../skills/arma3-sqf-review/references/sqf-standards.md) — Estándar de escritura SQF.

> [!IMPORTANT]
> **`references/invariants.md`, `references/rubrica.md` y `references/report_format.md` prevalecen siempre sobre cualquier archivo en `agents/*.md`.**
> Ante cualquier discrepancia entre el prompt de un subagente y los documentos canónicos (severidad de un hallazgo, dueño de una regla o formato de `RESUMEN:`), prevalece estrictamente el documento canónico.

---

## 2. Catálogo de los 11 Subagentes

### A. Subagentes del flujo de usuario (10 agentes)

Participan en los modos `Micro`, `Estándar` y `Completo` según la matriz de [`rubrica.md`](../skills/arma3-sqf-review/references/rubrica.md). Ningún subagente invoca a otro subagente; el orquestador coordina los paquetes de contexto y consolida resultados.

| # | Subagente | Archivo | Modelo | Flujo | Responsabilidad principal |
| :- | :--- | :--- | :---: | :--- | :--- |
| 1 | `sqf-innovator` | [`sqf-innovator.md`](sqf-innovator.md) | `pro` | Usuario (Paso 2) | Propone mecánicas viables para dedicado aplicando los 4 filtros (red, frame, JIP, dedicado), separando ideas de implementaciones verificadas. Solo lectura. |
| 2 | `sqf-architect` | [`sqf-architect.md`](sqf-architect.md) | `pro` | Usuario (Paso 2) | Diseña módulos con archivos disjuntos, contrato de interfaces (`params`), especificación de `CfgRemoteExec`, estado compartido, JIP y orden de init. Solo diseño. |
| 3 | `sqf-developer` | [`sqf-developer.md`](sqf-developer.md) | `pro` | Usuario (Paso 4 / 6) | Implementa exclusivamente los archivos asignados cumpliendo el contrato inmutable y `sqf-standards.md` (hasta 3 en paralelo). Si detecta inviabilidad, solicita cambio de contrato al orquestador. |
| 4 | `sqf-static-analyzer` | [`sqf-static-analyzer.md`](sqf-static-analyzer.md) | `flash` | Usuario (Paso 5 / 6) | Ejecuta `scripts/sqf_orchestrator.py --lint` y reporta el resultado determinista de `sqflint` sin reinterpretar severidades. Dueño único de **P0 #1** (sintaxis y scope por linter). |
| 5 | `sqf-mission-config-auditor` | [`sqf-mission-config-auditor.md`](sqf-mission-config-auditor.md) | `flash` | Usuario (Paso 3 / 5) | Audita hechos de configuración (`description.ext` en misión o `config.cpp` en addon), whitelist `CfgRemoteExec`, `CfgFunctions`, `CfgPatches`, init y slots HC. Dueño único de **P0 #5** y `CfgPatches` en addon (**P0 #6**). Solo lectura. |
| 6 | `sqf-best-practices-reviewer` | [`sqf-best-practices-reviewer.md`](sqf-best-practices-reviewer.md) | `flash` | Usuario (Paso 5 / 6) | Revisa estándar SQF, `params`, evaluación perezosa, nomenclatura, `compileFinal` y scope heurístico solo si `SQFLINT_NO_DISPONIBLE`. Dueño único de **P0 #6** (conformidad de firmas en código) y **P0 #7** (dependencias CBA/ACE3). Solo lectura. |
| 7 | `sqf-locality-auditor` | [`sqf-locality-auditor.md`](sqf-locality-auditor.md) | `pro` | Usuario (Paso 5 / 6) | Audita locality/MP contra la matriz `a3ref` (AL/AG, EL/EG), `remoteExec`, JIP, `publicVariable`, HC y scheduler crítico. Dueño único de **P0 #2** (softlocks y bloqueos de `init*.sqf`/`postInit`), **P0 #3** (invariantes de dedicado y UI prohibida en servidor) y **P0 #4** (suspensión en unscheduled). Solo lectura. |
| 8 | `sqf-performance-auditor` | [`sqf-performance-auditor.md`](sqf-performance-auditor.md) | `flash` | Usuario (Paso 5 / 6) | Evalúa coste en ejecución según escala (scheduler, handlers por frame, escaneos globales, complejidad, fugas, reparto servidor/HC) y entrega un plan de medición. Deriva bloqueos de init/unscheduled a `sqf-locality-auditor` y dependencias CBA/ACE3 a `sqf-best-practices-reviewer`. Solo lectura. |
| 9 | `sqf-test-plan-generator` | [`sqf-test-plan-generator.md`](sqf-test-plan-generator.md) | `flash` | Usuario (Paso 8) | Convierte los riesgos estáticos, ítems `NO VERIFICADO` y el plan de medición en pruebas manuales reproducibles para servidor dedicado, cliente con interfaz, JIP tardío y HC. Solo lectura. |
| 10 | `sqf-doc-writer` | [`sqf-doc-writer.md`](sqf-doc-writer.md) | `flash` | Usuario (Paso 8) | Redacta la guía de uso del script/sistema terminado (instalación, configuración, API, comportamiento MP y solución de problemas), alineada a `DESTINO` (`mision` vs `addon`). |

### B. Agente de mantenimiento del plugin — fuera del flujo de usuario (1 agente)

| # | Subagente | Archivo | Modelo | Flujo | Responsabilidad principal |
| :- | :--- | :--- | :---: | :--- | :--- |
| 11 | `sqf-claim-verifier` | [`sqf-claim-verifier.md`](sqf-claim-verifier.md) | `flash` | **Mantenimiento del plugin (fuera del flujo de usuario)** | Audita la capa declarativa del propio plugin (`rules/AGENTS.md`, `SKILL.md`, `sqf-standards.md`, `wiki-cache.md`) contra la réplica primaria `a3ref` (`sqf_wiki_reader.py`) y la BIKI oficial registrando URL, commit SHA dinámico y `revid`. **No se invoca durante revisiones de código de usuario** (Micro / Estándar / Completo). |

---

## 3. Reglas Operativas Comunes

- **Aislamiento de contexto**: los subagentes no heredan el historial del orquestador; reciben el paquete de contexto completo (incluido el Perfil del Proyecto de 7 parámetros).
- **Cero hallazgos duplicados**: si un subagente detecta un tema cuyo dueño único es otro subagente (ver tabla `Propiedad de reglas` en [`invariants.md`](../skills/arma3-sqf-review/references/invariants.md)), anota únicamente `derivado a <subagente>`.
- **Contrato de cierre obligatorio**: todo subagente revisor termina su informe con la línea exacta `RESUMEN: bloqueantes=N; sugerencias=M; no_verificado=K` conforme a [`report_format.md`](../skills/arma3-sqf-review/references/report_format.md).
