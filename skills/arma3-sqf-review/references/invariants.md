---
description: Fuente canónica (SSOT) de reglas normativas SQF (Arma 3) para arma3-sqf-review: 7 Bloqueantes P0, Puerta de Verificación, Honestidad Técnica, Precedencia y Propiedad de reglas.
---

# Invariantes SQF — Arma 3 (Fuente Canónica)

Única fuente canónica de reglas normativas del plugin `arma3-sqf-review`. Los demás documentos (`SKILL.md`, `rules/AGENTS.md`, [`agents/README.md`](../../../agents/README.md) y `agents/sqf-*.md`) pueden citarla o resumirla, pero **nunca redefinirla ni contradecirla**.

## Propiedad de documentos canónicos (SSOT disjunto)

| Documento | Anclas | Responsabilidad única |
| :--- | :--- | :--- |
| `references/invariants.md` | `CANON:BLOQUEANTES`, `CANON:PUERTA`, `CANON:HONESTIDAD`, `CANON:PRECEDENCIA`, `CANON:PROPIEDAD` | Los 7 Bloqueantes P0, Puerta de Verificación, Honestidad Técnica, Precedencia y dueños únicos. |
| [`references/rubrica.md`](rubrica.md) | `CANON:RUBRICA`, `CANON:PARTICIPACION` | Clasificación de criterios adicionales (`Bloqueante (P0)` vs `Sugerencia`) y matriz de participación por modo. |
| [`references/report_format.md`](report_format.md) | `CANON:REPORT_SCHEMA`, `CANON:ENTREGA` | Esquema `REPORT_SCHEMA_VERSION: 1`, contrato `RESUMEN`, plantillas de entrega (mínima en Micro y de 10 ítems en Estándar/Completo) y cómputo de `Estado global`. |
| [`references/sqf-standards.md`](sqf-standards.md) | — | Reglas de escritura SQF y convenciones de código. |
| [`references/checklist-entrega.md`](checklist-entrega.md) | — | Bloques de verificación (A–I) previos a la entrega. |

---

<!-- CANON:BLOQUEANTES -->
## Definición única de Bloqueante (P0)

ÚNICA definición normativa de los **7 Bloqueantes P0** del plugin. Ningún subagente ni documento puede añadir bloqueantes fuera de esta lista sin mapearlos explícitamente a una de estas 7 categorías en [`rubrica.md`](rubrica.md).

1. **P0 #1 — Errores de sintaxis SQF y fugas de scope**:
   Errores detectados determinísticamente por `scripts/run_sqflint.py` / `scripts/sqf_orchestrator.py --lint` (exit code `1`) **o variables locales fugadas al scope exterior sin `private`/`params`**.
   - Un warning de scope emitido por `sqflint` cuenta como **BLOQUEANTE**, nunca como sugerencia.
   - Comandos no reconocidos por `sqflint` se contrastan determinísticamente contra la réplica `a3ref` mediante `scripts/sqf_models.py`: **`INFO`** (`status == "ok"`: comando oficial válido con casing canónico exacto; nota informativa no accionable que no incrementa `bloqueantes` ni `sugerencias`), **`SUGERENCIA`** (`status == "deprecated"`) o **`BLOQUEANTE`** (`status == "broken"`, casing divergente o comando inexistente).
2. **P0 #2 — Softlocks potenciales, bucles infinitos o bloqueos de init**:
   `waitUntil` sin condición alcanzable garantizada ni timeout de seguridad; bucles infinitos sin cadencia (`while {true}` sin suspensión periódica o PFH); retrasos bloqueantes prolongados (`sleep`, `uiSleep`, `waitUntil`) en el hilo principal de scripts de inicialización (`init.sqf`, `initServer.sqf`, `initPlayerLocal.sqf`, `initPlayerServer.sqf`, `postInit`) que congelan la carga de la misión (deben delegarse a `spawn` desacoplado o PFH); o esperas cruzadas cliente-servidor donde un nodo espera indefinidamente una señal o variable nunca emitida (incluyendo clientes JIP).
3. **P0 #3 — Violaciones críticas de servidor dedicado (incluida UI prohibida en servidor)**:
   Uso de `player` o `waitUntil {!isNull player}` en servidor dedicado (`isDedicated == true`), donde `player` es permanentemente `objNull`; **o ejecución de comandos de interfaz UI (`hint`, `hintC`, `titleText`, `cutText`, `dialog`, `createDialog`, `ctrlCreate`, `displayCtrl`, `findDisplay`, `uiNamespace`, `ppEffect`) en cualquier ruta que pueda ejecutarse en el servidor**.
   - **Regla estricta sobre `if (hasInterface)`**: una guarda `if (hasInterface)` **NO legitima** comandos UI dentro de código o rutas de servidor — solo evita el error en runtime, no el trabajo inútil ni la mezcla de responsabilidades. Toda retroalimentación visual debe enviarse explícitamente por `remoteExec` al cliente propietario o ejecutarse en rutas exclusivas de cliente (`initPlayerLocal.sqf`).
4. **P0 #4 — Suspensión en contexto unscheduled**:
   Uso de `sleep`, `uiSleep` o `waitUntil` donde `canSuspend == false` (`preInit = 1`, Event Handlers del motor `addEventHandler`/`addMissionEventHandler`, `remoteExecCall`, callbacks de `CBA_fnc_addPerFrameHandler` (si `CBA: sí`), o código invocado mediante `call` desde un contexto unscheduled). **Tanto `sleep` como `uiSleep` requieren obligatoriamente entorno scheduled (`canSuspend == true`).**
5. **P0 #5 — Violaciones de whitelist y política en `CfgRemoteExec`**:
   Invocaciones remotas (`remoteExec`, `remoteExecCall`) de funciones ausentes de la lista blanca de `CfgRemoteExec >> Functions` cuando `mode = 1`, incompatibles con `allowedTargets` o `jip`, o configuraciones de `CfgRemoteExec` que habilitan ejecución remota arbitraria en MP publicado (`mode = 2` o exposición de `call`/`spawn`/`execVM` en whitelist).
6. **P0 #6 — Contratos de interfaz rotos, parámetros incompatibles o contrato estructural de destino**:
   Discrepancias en cantidad, orden o tipos de datos requeridos en `params` entre módulos o llamadas de función, colisiones confirmadas de variables compartidas de contrato, o incumplimiento del contrato estructural obligatorio del destino declarado (`CfgPatches` ausente cuando `DESTINO: addon`).
7. **P0 #7 — Inyección no permitida de dependencias de framework (CBA / ACE3)**:
   Uso de funciones, eventos o identificadores de CBA o ACE3 (`CBA_fnc_*`, `ace_*`) cuando el Perfil del Proyecto declara `CBA: no` o `ACE3: no` (dependencia silenciosa no autorizada).
<!-- /CANON:BLOQUEANTES -->

---

<!-- CANON:PUERTA -->
## Puerta de Verificación (Puerta de Calidad Infranqueable)

- El conteo de bloqueantes y la lista `archivo:línea` provienen directamente del informe estructurado emitido por `scripts/sqf_orchestrator.py --lint` (`RESUMEN: bloqueantes=N; sugerencias=M; no_verificado=K`) y de los subagentes revisores conformes a [`report_format.md`](report_format.md).
- **Regla del ciclo**: solo los defectos **Bloqueantes (P0)** reinician el ciclo de corrección (máximo **3 iteraciones**, orden de resolución: `sqf-locality-auditor` → `sqf-performance-auditor` → `sqf-best-practices-reviewer`).
- Si tras **3 iteraciones** todavía queda **al menos 1 Bloqueante (P0)** abierto:
  1. **DETENER** el flujo de forma inmediata.
  2. **INFORMAR AL USUARIO** con el desglose exacto de cada bloqueante sin resolver (subagente dueño, archivo, línea, categoría P0, causa raíz e intentos fallidos).
  3. **PROHIBIDO DECLARAR "TERMINADO" O ENTREGAR CÓDIGO COMO FINAL**. El estado global se fija obligatoriamente en `NO PASA (DETENIDO)` y se solicita intervención humana.
- Solo se avanza a Plan de prueba, Documentación y Entrega cuando `bloqueantes == 0` y ningún ítem obligatorio está en `NO PASA`.
- Implementación determinista: `scripts/sqf_orchestrator.py` (verificada mediante `tests/test_orchestrator_loop.py`). Si el orquestador no está disponible, la puerta aplica igual en prosa y su verificación automática se declara `NO VERIFICADO`.
<!-- /CANON:PUERTA -->

---

<!-- CANON:HONESTIDAD -->
## Principio de Honestidad Técnica (Invariante de Entorno)

- **`NO VERIFICADO` NUNCA es `PASA` ni `EXITOSO`**: prohibido presentar como `PASA` cualquier ítem no comprobado con una fuente primaria o ejecución real.
- **Análisis estático (`sqflint`)**: si `sqflint` no está disponible (`SQFLINT_NO_DISPONIBLE`, exit code `10` de `sqf_orchestrator.py --lint`), el análisis estático (Ítem 1) se reporta obligatoriamente como `NO VERIFICADO`, **jamás** como `PASA`.
- **Ejecución en servidor dedicado (`Arma3Server` / `sqfvm`)**: el Ítem 10 se reporta obligatoriamente como `NO VERIFICADO` **salvo** que el Perfil del Proyecto declare `SERVIDOR_DEDICADO` con ruta válida y se haya ejecutado realmente en esta máquina y en esta sesión.
- **Verificación contra BIKI (`a3ref`)**: fuente primaria `scripts/sqf_wiki_reader.py` con commit SHA dinámico (`git rev-parse HEAD`) y `revid`. [`wiki-cache.md`](wiki-cache.md) no constituye evidencia sin procedencia. Si la réplica `a3ref` no está disponible (`SIN_REPLICA`) o la cobertura documental es `< 100%`, el Ítem 9 queda `NO VERIFICADO`, nunca `PASA`.
- **Estados formales permitidos por ítem**: `PASA`, `NO PASA`, `NO VERIFICADO`, y `NO APLICA` únicamente cuando el componente no corresponde al modo activo o al `DESTINO` (`mision` vs `addon`).
- **Triage con inventario vacío o sin script**: 0 archivos `.sqf` devuelve `NO VERIFICADO` y exige preguntar la ruta (jamás `Micro` por defecto). Si `sqf_orchestrator.py --mode-query` no puede ejecutarse, el fallback obligatorio es `Estándar` con `NO VERIFICADO` (nunca `Micro` manual).
<!-- /CANON:HONESTIDAD -->

---

<!-- CANON:PRECEDENCIA -->
## Precedencia ante conflictos

1. **Correctitud de red y estabilidad en servidor dedicado** (locality, desync, softlock, JIP, dedicado).
2. **Rendimiento y scheduler**.
3. **Estilo y legibilidad**.

Una optimización de rendimiento **JAMÁS** se aplica si compromete la estabilidad o la localidad. Ante conflicto entre hallazgos, prevalece la categoría de mayor precedencia y el hallazgo subordinado se reporta como `Sugerencia`, nunca como `Bloqueante`.
<!-- /CANON:PRECEDENCIA -->

---

<!-- CANON:PROPIEDAD -->
## Propiedad de reglas (dueño único por P0 y por tema)

Cada Bloqueante P0 y cada disciplina tienen **un único dueño**. Si un subagente detecta un hallazgo cuyo dueño es otro subagente, **NO** emite un bloqueante duplicado ni reclasifica su severidad; anota únicamente una línea: `derivado a <subagente>`.

### Dueño único de los 7 Bloqueantes P0

| Bloqueante P0 | Alcance normativo | Dueño único | Notas de frontera |
| :--- | :--- | :--- | :--- |
| **P0 #1** | Sintaxis SQF y variables locales sin `private`/`params` | `sqf-static-analyzer` | Fallback heurístico en `sqf-best-practices-reviewer` **exclusivamente** cuando `sqflint` reporta `SQFLINT_NO_DISPONIBLE`. |
| **P0 #2** | Softlocks, bucles infinitos sin cadencia y bloqueos de `init*.sqf` / `postInit` | `sqf-locality-auditor` | Los bloqueos de `init*.sqf`/`postInit` y softlocks pertenecen **solo** a `sqf-locality-auditor`; `sqf-performance-auditor` los deriva. |
| **P0 #3** | Violaciones de servidor dedicado (`player` en server y **UI prohibida en servidor dedicado**, incluso tras `if (hasInterface)`) | `sqf-locality-auditor` | Dueño único de invariantes de dedicado y UI en rutas de servidor. |
| **P0 #4** | Suspensión (`sleep`/`uiSleep`/`waitUntil`) en contexto unscheduled (`canSuspend == false`) | `sqf-locality-auditor` | `sqf-best-practices-reviewer` y `sqf-performance-auditor` derivan cualquier hallazgo unscheduled a `sqf-locality-auditor`. |
| **P0 #5** | Whitelist `CfgRemoteExec` (`mode = 1`, `allowedTargets`, `jip`) y ejecución remota arbitraria en config | `sqf-mission-config-auditor` | Dueño único de todos los bloqueantes de configuración (`description.ext` / `config.cpp`). |
| **P0 #6** | Contratos de interfaz rotos / `params` incompatibles; `CfgPatches` ausente en addon | `sqf-best-practices-reviewer` (código SQF) / `sqf-mission-config-auditor` (`CfgPatches` en addon) | `sqf-architect` define el contrato; el orquestador verifica integración en Paso 5; `sqf-best-practices-reviewer` audita conformidad de firmas `params`; `sqf-mission-config-auditor` es dueño único de `CfgPatches` en `DESTINO: addon`. |
| **P0 #7** | Inyección no permitida de dependencias **CBA / ACE3** (`CBA_fnc_*`, `ace_*`) con perfil `CBA: no` o `ACE3: no` | `sqf-best-practices-reviewer` | Dueño único en código SQF. `sqf-performance-auditor` audita uso de PFH si `CBA: sí`, pero deriva dependencias no autorizadas a `sqf-best-practices-reviewer`. |

### Dueño único de disciplinas complementarias (no-P0)

| Tema / Disciplina | Dueño único |
| :--- | :--- |
| Propuesta y viabilidad de mecánicas nuevas (filtros red/frame/JIP/dedicado) | `sqf-innovator` |
| Diseño modular, contratos de interfaz y especificación de `CfgRemoteExec` | `sqf-architect` |
| Implementación de módulos asignados según contrato | `sqf-developer` |
| Evaluación perezosa, nomenclatura, tags de globales locales, `compileFinal`, micro-optimizaciones de sintaxis | `sqf-best-practices-reviewer` |
| `remoteExec`, JIP, `publicVariable` (tag y frecuencia), HC, ownership y matriz `a3ref` (AL/AG, EL/EG) | `sqf-locality-auditor` |
| Coste en ejecución: scheduler, handlers por frame, escaneos globales, estructuras de datos, fugas de scripts/EH/grupos/objetos, reparto servidor/HC y plan de medición | `sqf-performance-auditor` |
| Hechos de configuración (`description.ext`/`config.cpp`, `CfgFunctions`, `allowFunctionsRecompile`, slots HC, inventario broadcast) | `sqf-mission-config-auditor` |
| Plan de pruebas manual (dedicado + JIP + HC) | `sqf-test-plan-generator` |
| Guía de uso y documentación final | `sqf-doc-writer` |
| Auditoría declarativa del propio plugin contra `a3ref`/BIKI (mantenimiento, fuera del flujo de usuario) | `sqf-claim-verifier` |
<!-- /CANON:PROPIEDAD -->

---

## Perfil del Proyecto (7 parámetros)

Declarado una vez por sesión y propagado a todos los subagentes en el paquete de contexto:

`ARMA_VERSION` (ej. `2.22`) · `DESTINO` (`mision` | `addon`) · `CBA` (`sí` | `no`) · `ACE3` (`sí` | `no`) · `SERVIDOR_DEDICADO` (`ruta` | `no`) · `SQFLINT` (`ruta` | `no`) · `MODO` (`Micro` | `Estándar` | `Completo`).

Los requisitos diferenciales de `DESTINO: mision` frente a `DESTINO: addon` se rigen por [`diferencial-misiones-addons.md`](diferencial-misiones-addons.md).
