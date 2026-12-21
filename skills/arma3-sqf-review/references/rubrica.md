---
description: Rúbrica canónica de severidad (Bloqueante P0 vs Sugerencia) para criterios adicionales y matriz de participación por modo. Complementaria de references/invariants.md.
---

# Rúbrica de Severidad y Participación por Modo

Documento canónico complementario de [`invariants.md`](invariants.md). Clasifica con precisión los **criterios adicionales** que auditan los subagentes —sin contradecir ni ampliar arbitrariamente los 7 Bloqueantes P0— y define la **matriz de participación por modo**.

- La definición única de los 7 Bloqueantes P0, la Puerta de Verificación, la Honestidad Técnica, la Precedencia y los dueños únicos viven en [`invariants.md`](invariants.md) y no se redefinen aquí.

---

<!-- CANON:RUBRICA -->
## 1. Principio de Clasificación

- **`Bloqueante (P0)`**: solo existe si el hallazgo corresponde a una de las **7 categorías P0** definidas en `CANON:BLOQUEANTES` de [`invariants.md`](invariants.md). Todo hallazgo bloqueante debe indicar su código P0 (`P0 #1`..`P0 #7`) y su dueño único.
- **`Sugerencia`**: hallazgo de estilo, legibilidad, robustez defensiva, optimización de red o mejora de rendimiento que **no** dispara ninguno de los 7 P0. No detiene la entrega ni reinicia el ciclo de corrección.
- **`NO_VERIFICADO`**: condición no comprobable por falta de herramienta (`SQFLINT_NO_DISPONIBLE`), falta de réplica (`SIN_REPLICA`), ausencia de configuración (`description.ext`/`config.cpp`) o falta de entorno `Arma3Server`.
- **`INFO`**: nota informativa no accionable (p. ej. comando oficial válido con casing canónico exacto en `a3ref`/BIKI no reconocido por `sqflint`). No constituye un criterio adicional, no reinicia el ciclo de corrección y no incrementa `bloqueantes`, `sugerencias` ni `no_verificado` (ver [`report_format.md`](report_format.md)).

## 2. Clasificación Exacta de Criterios Adicionales

Esta tabla resuelve todas las fronteras de severidad entre subagentes para evitar contradicciones con [`invariants.md`](invariants.md):

| # | Criterio adicional | Severidad base | Mapeo a P0 (solo bajo condición exacta) | Dueño único |
| :- | :--- | :--- | :--- | :--- |
| 1 | **Global sin tag** (variable global sin prefijo `TAG_`) | **Sugerencia** | Escala a **Bloqueante (`P0 #6`)** únicamente si rompe un contrato de interfaz declarado o produce una colisión confirmada de nombres entre módulos del proyecto. | `sqf-best-practices-reviewer` |
| 2 | **Falta de `compileFinal`** (función o código global mutable en MP) | **Sugerencia** | No es P0 por sí sola. Escala a **Bloqueante (`P0 #6`)** solo si el contrato exige función final/inmutable, o se evalúa bajo `P0 #5` si se combina con ejecución remota arbitraria en config. | `sqf-best-practices-reviewer` |
| 3 | **Evaluación perezosa (`&& { ... }` / `|| { ... }`) ausente** | **Sugerencia** | Escala a **Bloqueante (`P0 #1` / `P0 #6`)** únicamente cuando el 2.º operando produce un error de ejecución garantizado al ser falso el 1.º (p. ej. acceso a índice o tipo inválido sobre valor `objNull`/`nil` sin guarda). Nunca exigir bloques en condiciones triviales. | `sqf-best-practices-reviewer` |
| 4 | **Redundancia EG** (comando con `locality.effect = EG` envuelto en `remoteExec` broadcast) | **Sugerencia** | Escala a **Bloqueante (`P0 #5`)** si el `remoteExec` viola `CfgRemoteExec` (`mode = 1`), o a **Bloqueante (`P0 #2`)** si dispara un bucle de rebote / tormenta de red no acotada. | `sqf-locality-auditor` |
| 5 | **`publicVariable` sin tag o de alta frecuencia** | **Sugerencia** | Sin tag: escala a **Bloqueante (`P0 #6`)** solo ante colisión confirmada de contrato. Alta frecuencia (por frame o bucle rápido): escala a **Bloqueante (`P0 #2`)** solo si corre en un bucle infinito sin cadencia que bloquea o satura el enlace/scheduler. | `sqf-locality-auditor` |
| 6 | **JIP** (cola JIP, IDs sin limpieza, sincronización de cliente tardío) | **Sugerencia** | Escala a **Bloqueante (`P0 #2`)** si deja al cliente JIP en softlock o espera indefinida (variable/evento nunca emitido al tardío), o a **Bloqueante (`P0 #5`)** si invoca `remoteExec` con `JIP = true` contra una entrada `CfgRemoteExec` con `jip = 0` (`mode = 1`). Para cues puntuales de audio (`playMusic`), reutilizar un único ID JIP evita apilar pistas, pero todo cliente JIP tardío volverá a reproducir la última pista desde el inicio; preferir sin JIP (`false`) o limpiar con `remoteExec ["", _jipId]` al finalizar (**Sugerencia**). | `sqf-locality-auditor` |
| 7 | **EH sin validar** (`addPublicVariableEventHandler` o endpoint remoto sin validar `remoteExecutedOwner` / payload) | **Sugerencia** | Endurecimiento de seguridad recomendado. Escala a **Bloqueante (`P0 #6`)** solo si el contrato exige validación explícita de emisor/parámetros, o **Bloqueante (`P0 #5`)** si expone ejecución arbitraria (`call`/`spawn`/`execVM`). | `sqf-locality-auditor` |
| 8 | **Fugas (scripts/EH/grupos/objetos), escaneos globales por frame, complejidad cuadrática, `spawn` sin tope** | **Sugerencia** (prioridad alta + plan de medición) | Escala a **Bloqueante (`P0 #2`)** únicamente cuando constituye un bucle infinito sin cadencia, un congelamiento determinista del scheduler o un bloqueo en el hilo principal de `init*.sqf`/`postInit` (este último derivado a `sqf-locality-auditor`). Respeta siempre `CANON:PRECEDENCIA`: rendimiento no bloquea ni desplaza correctitud de red. | `sqf-performance-auditor` |
| 9 | **`CfgPatches` ausente en addon (`DESTINO: addon`)** | **Bloqueante (`P0 #6`)** | Contrato estructural obligatorio de todo addon de Arma 3 (sin `CfgPatches` el motor no registra el addon ni `requiredAddons[]`). Si `DESTINO: mision`, el estado es **`NO APLICA`** (prohibido exigirlo). | `sqf-mission-config-auditor` |
| 10 | **Recompilación (`allowFunctionsRecompile = 1`) / ejecución remota arbitraria (`CfgRemoteExec`)** | **Bloqueante (`P0 #5`)** para ejecución remota arbitraria / **Sugerencia** para `allowFunctionsRecompile = 1` o `Commands` omitido sin uso | `CfgRemoteExec` con `mode = 2` explícito en `Functions` o `Commands` (Regla F) o whitelisting de `call`/`spawn`/`execVM` en MP publicado es **Bloqueante (`P0 #5`)**. Omitir `class Commands` cuando `class Functions` define `mode = 1` (Regla E) escala a **Bloqueante (`P0 #5`)** cuando el proyecto invoca comandos remotos (`playMusic`, etc.) fuera de `Functions`; si no se detectan comandos remotos expuestos, queda como **Sugerencia**. `allowFunctionsRecompile = 1` es **Sugerencia** (riesgo en producción), escalando a **Bloqueante (`P0 #5`)** solo si el perfil exige endurecimiento estricto de MP publicado. | `sqf-mission-config-auditor` |
| 11 | **Integridad de rutas y recursos en configuración (`description.ext` / `config.cpp`)** (`CfgMusic`, `CfgSounds`, `CfgFunctions`, imágenes `picture*`/UI) | **Bloqueante (`P0 #6`)** en `description.ext` para rutas no-ASCII, archivos/carpetas inexistentes o `.ogg` sin cabecera Vorbis / **Sugerencia** para `db + 0` con espacios o ruta no verificable en `config.cpp` de addon / **`NO_VERIFICADO`** en proyectos PBO | Contrato estructural de recursos roto: el motor RV en Windows resuelve rutas ANSI/VFS y falla silenciosamente con tildes/`ñ` en UTF-8 o archivos faltantes. Si una ruta no-ASCII tampoco existe en disco se emiten **ambos** hallazgos (A y B); la inexistencia solo se suprime cuando el archivo existe en disco bajo nombre Unicode. Quedan exentas de comprobación en disco las rutas virtuales del motor/mods (`a3\...`, `\a3\...`, `#(...)`, prefijos PBO externos). `db + 0` con espacios se reporta como **Sugerencia** (preferir `1` o `db+0`). | `sqf-mission-config-auditor` |

### Notas de coherencia
- **Comandos AL en máquina equivocada**: ejecutar un comando de argumento local (`locality.argument = AL` según `a3ref`) sobre una entidad remota que provoca fallo de contrato o desync funcional grave se evalúa por `sqf-locality-auditor` como `Sugerencia` salvo que dispare softlock (`P0 #2`), violación de dedicado (`P0 #3`) o ruptura del contrato de interfaz (`P0 #6`).
- **Ciclo de corrección**: solo los defectos clasificados como `Bloqueante (P0)` reinician las iteraciones de corrección (máx. 3).
<!-- /CANON:RUBRICA -->

---

<!-- CANON:PARTICIPACION -->
## 3. Matriz de Participación por Modo

La selección del modo (`Micro`, `Estándar`, `Completo`) es determinista vía `python skills/arma3-sqf-review/scripts/sqf_orchestrator.py --root <raíz> --mode-query` (ver `CANON:HONESTIDAD` en [`invariants.md`](invariants.md)).

| Rol / Subagente | Micro | Estándar | Completo |
| :--- | :--- | :--- | :--- |
| `sqf-innovator` | — | opcional (si se piden mecánicas nuevas o mejoras) | ✔ si es sistema nuevo o diseño de mecánicas |
| `sqf-architect` | — (checklist propio) | — (mini-plan de 5 líneas del orquestador) | ✔ |
| `sqf-developer` | — (escribe el orquestador) | opcional (si hay módulos independientes) | ✔ por módulo (máx. 3 en paralelo) |
| Verificación wiki (orquestador vía `sqf_wiki_reader.py`) | solo comandos no triviales | ✔ (réplica `a3ref` / BIKI) | ✔ (sobre el plan, antes de codificar) |
| `sqf-static-analyzer` (`--lint`) | ✔ si hay archivo en disco | ✔ si hay archivo en disco | ✔ |
| `sqf-mission-config-auditor` | — | si hay red y raíz de proyecto (misión o addon) | ✔ |
| `sqf-best-practices-reviewer` | 1 pasada: solo bloqueantes + máx. 3 sugerencias | ✔ | ✔ |
| `sqf-locality-auditor` | — | solo con señales de red | ✔ |
| `sqf-performance-auditor` | — (checklist) | solo con señales de rendimiento | ✔ |
| `sqf-test-plan-generator` | — | si intervino `sqf-locality-auditor` | ✔ |
| `sqf-doc-writer` | — (cabecera en el código) | si hay API pública o parámetros configurables | ✔ si el sistema tiene interfaz de uso |
| `sqf-claim-verifier` | — (mantenimiento del plugin) | — (mantenimiento del plugin) | — (mantenimiento del plugin) |

### Reglas invariantes del modo Micro
- **Invariantes de servidor dedicado en Micro**: aplican con el mismo rigor que en Estándar y Completo (`P0 #3` incluida UI prohibida en servidor, `P0 #4` unscheduled y `P0 #1` sintaxis/scope).
- **Análisis estático obligatorio en Micro**: si hay archivo en disco, se ejecuta `python skills/arma3-sqf-review/scripts/sqf_orchestrator.py --root <raíz> --lint`. Códigos de salida: `0` = reporte producido sin error fatal, `1` = error duro o ruta inválida, `10` = linter no disponible (`NO VERIFICADO`, jamás `PASA`).
- **Puerta de Verificación en Micro**: aplica el mismo tope de 3 iteraciones y detención ante bloqueantes abiertos (`NO PASA (DETENIDO)`).
<!-- /CANON:PARTICIPACION -->
