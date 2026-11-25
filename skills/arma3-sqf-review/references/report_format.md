---
description: Especificación canónica del esquema de informe v1, contrato RESUMEN obligatorio para todos los subagentes, plantillas de entrega (Micro y 10 ítems en Paso 8) y regla de cómputo de Estado global.
---

# Especificación del Esquema de Informe y Plantilla de Entrega

Única fuente canónica para el formato de salida de scripts deterministas, subagentes revisores y entrega final del plugin `arma3-sqf-review`.

---

<!-- CANON:REPORT_SCHEMA -->
## 1. Contrato General (`REPORT_SCHEMA_VERSION: 1`)

- **Versión de esquema**: `REPORT_SCHEMA_VERSION: 1` (obligatoria en la primera línea de toda salida estructurada emitida por `scripts/sqf_orchestrator.py`).
- **Dos tipos de informes disjuntos**:
  1. **Informe de Hallazgos** (`--lint` y subagentes revisores): su línea `RESUMEN:` contiene `bloqueantes=`.
  2. **Informe de Modo** (`--mode-query`): su línea `RESUMEN:` contiene `modo=`.

## 2. Contrato `RESUMEN` Obligatorio para Todos los Subagentes

Todo subagente que emita hallazgos o verificaciones (`sqf-static-analyzer`, `sqf-best-practices-reviewer`, `sqf-locality-auditor`, `sqf-performance-auditor`, `sqf-mission-config-auditor`, `sqf-test-plan-generator`, `sqf-claim-verifier`) **DEBE** cerrar su reporte con esta línea exacta (antes de cualquier bloque de limitación textual):

```text
RESUMEN: bloqueantes=N; sugerencias=M; no_verificado=K
```

- `bloqueantes=N`: número entero (`>= 0`) de hallazgos clasificados como `Bloqueante (P0)` según [`invariants.md`](invariants.md) y [`rubrica.md`](rubrica.md).
- `sugerencias=M`: número entero (`>= 0`) de hallazgos clasificados como `Sugerencia`.
- `no_verificado=K`: número entero (`>= 0`) de comprobaciones que no pudieron ejecutarse (`SQFLINT_NO_DISPONIBLE`, `SIN_REPLICA`, archivo de config ausente, escala desconocida sin evidencia, etc.).
- **Prohibido** inventar claves divergentes en la línea `RESUMEN:` (como `sqflint=...`, `no-verificable=...` o `puntos_calientes=...`); cualquier metadato adicional se coloca en el cuerpo del reporte, nunca alterando el contrato de `RESUMEN:`.

## 3. Formato de Informe de Hallazgos (`--lint` y Revisores)

```text
REPORT_SCHEMA_VERSION: 1
[SEVERIDAD] archivo:linea (disciplina): descripcion
RESUMEN: bloqueantes=N; sugerencias=M; no_verificado=K
```

- `SEVERIDAD`: `BLOQUEANTE`, `SUGERENCIA`, `NO_VERIFICADO` o `INFO`. La severidad `INFO` (p. ej. comando oficial válido con casing canónico en `a3ref`/BIKI) es una nota informativa no accionable y **no incrementa** `bloqueantes`, `sugerencias` ni `no_verificado` en `RESUMEN:`.
- `archivo:linea`: ruta relativa al archivo evaluado y número de línea base 1.
- `(disciplina)`: disciplina o subagente detector (`Sintaxis`, `Scope`, `Biki`, `Locality`, `Performance`, `Config`, `BestPractices`).
- `descripcion`: descripción concisa y accionable; si es `BLOQUEANTE`, indicar la categoría `P0 #1`..`P0 #7`.

### Ejemplo

```text
REPORT_SCHEMA_VERSION: 1
[BLOQUEANTE] fn_init.sqf:12 (Scope): P0 #1 — Local variable "_z" is not from this scope (not private)
[SUGERENCIA] fn_init.sqf:18 (BestPractices): Variable "_tmp" no utilizada
RESUMEN: bloqueantes=1; sugerencias=1; no_verificado=0
```

## 4. Formato de Informe de Modo (`--mode-query`)

```text
REPORT_SCHEMA_VERSION: 1
MODO: <Micro|Estándar|Completo>
MOTIVO: <descripcion concisa del criterio cumplido>
RESUMEN: modo=<modo>; escalado=<si|no>
```
<!-- /CANON:REPORT_SCHEMA -->

---

<!-- CANON:ENTREGA -->
## 5. Regla de Cómputo de `Estado global`

El campo `Estado global` de la entrega final se calcula de forma estricta y determinista a partir de los 10 ítems y el conteo total de bloqueantes:

| `Estado global` | Condición exacta | ¿Permite entregar código final? |
| :--- | :--- | :--- |
| **`PASA`** | `bloqueantes == 0`, `0` ítems en `NO PASA` y `0` ítems en `NO VERIFICADO`. | **Sí.** |
| **`PASA (CON ÍTEMS NO VERIFICADOS)`** | `bloqueantes == 0`, `0` ítems en `NO PASA` y `>= 1` ítem en `NO VERIFICADO` (p. ej. Ítem 10 `Arma3Server` en entorno local). Debe listar explícitamente los ítems en `NO VERIFICADO`. | **Sí**, entregando el código final con aviso explícito de los ítems no verificados y sus limitaciones. |
| **`NO PASA (DETENIDO)`** | `bloqueantes >= 1` o `>= 1` ítem obligatorio en `NO PASA`. | **NO.** Prohibido entregar código como final ni declarar "terminado"; se detiene el flujo y se solicita intervención humana. |

> [!IMPORTANT]
> Un ítem en estado `NO VERIFICADO` **jamás** se convierte en `PASA`, pero tampoco se confunde con un `NO PASA` bloqueante cuando `bloqueantes == 0`: el estado resultante es `PASA (CON ÍTEMS NO VERIFICADOS)` enumerando los ítems afectados.

## 6. Plantilla de Entrega de 10 Ítems (Solo Estándar y Completo — Paso 8)

Esta plantilla se carga **exclusivamente en el Paso 8 (Pruebas, Docs y Entrega)** tras evaluar [`checklist-entrega.md`](checklist-entrega.md) (bloques A–I) y aplica **SOLO a modos `Estándar` y `Completo`** (en modo `Micro` NO se carga `checklist-entrega.md`; usar la Sección 7):

```markdown
## Resumen de revisión
- Modo: [Estándar / Completo] (escalado: sí/no)
- Iteraciones de corrección: N/3
- Estado global: [PASA / PASA (CON ÍTEMS NO VERIFICADOS: <lista de ítems>) / NO PASA (DETENIDO)]

### Informe de Estados por Ítem
| Ítem / Disciplina | Estado | Evidencia y Justificación |
| :--- | :--- | :--- |
| 1. Análisis Estático / Sintaxis (`run_sqflint.py`) | PASA / NO PASA / NO VERIFICADO | [0 errores / N errores detectados / NO VERIFICADO si `SQFLINT_NO_DISPONIBLE`] |
| 2. Ausencia de softlocks, loops infinitos y bloqueos de init | PASA / NO PASA | [Condición de salida con timeout, loops con cadencia o PFH, sin `sleep`/`waitUntil` bloqueante en hilo principal de init] |
| 3. Invariantes de Servidor Dedicado (Estático) | PASA / NO PASA / NO VERIFICADO | [Sin `player` ni `waitUntil {!isNull player}` en servidor; sin comandos UI en rutas de servidor — `if (hasInterface)` no los legitima] |
| 4. Contexto unscheduled (`preInit` / EH / `remoteExecCall`) | PASA / NO PASA | [Sin `sleep`/`uiSleep`/`waitUntil` con `canSuspend == false`; ambos requieren entorno scheduled] |
| 5. Whitelist `CfgRemoteExec` | PASA / NO PASA / NO APLICA | [Todas las funciones remotas declaradas en `CfgRemoteExec` `mode = 1` (`description.ext` en misión / `config.cpp` en addon) y sin ejecución arbitraria / NO APLICA] |
| 6. Contratos de interfaz y parámetros (`params`) | PASA / NO PASA | [Parámetros y tipos alineados entre módulos y llamadas; `CfgPatches` presente si `DESTINO: addon`] |
| 7. Dependencias de Framework (CBA / ACE3 vs Vanilla) | PASA / NO PASA | [Alineado con Perfil del Proyecto: PFH/eventos con CBA; vanilla estricto sin dependencias silenciosas si `CBA: no` / `ACE3: no`] |
| 8. Rendimiento y Scheduler | PASA / NO PASA / NO APLICA | [Bucles con cadencia, sin fugas ni escaneos globales intensivos por frame; plan de medición si aplica] |
| 9. Verificación de Comandos en Wiki / BIKI | PASA / NO VERIFICADO | [PASA: 100% de tokens contrastados contra réplica `a3ref` (commit: `<git_sha_runtime>`, 0 ausentes, 0 bloqueantes). NO VERIFICADO: `< 100%` contrastados o `SIN_REPLICA` / `SQFLINT_NO_DISPONIBLE`] |
| 10. Ejecución en Servidor Dedicado (Runtime `Arma3Server`) | PASA / NO VERIFICADO | [NO VERIFICADO salvo ejecución real en `Arma3Server` declarada en Perfil del Proyecto en esta sesión] |
```

Después de la tabla:
- Si `Estado global` es `PASA` o `PASA (CON ÍTEMS NO VERIFICADOS)`: entregar código final (con aviso explícito de los ítems no verificados si corresponde), sugerencias no bloqueantes y plan de prueba manual / guía de uso según modo.
- Si `Estado global` es `NO PASA (DETENIDO)`: omitir código final y presentar el desglose exacto de cada bloqueante abierto (subagente dueño, archivo, línea, P0, causa raíz e intentos fallidos).

## 7. Plantilla Mínima de Entrega (Modo Micro)

Esta plantilla aplica **exclusivamente al modo `Micro`** y **NO requiere cargar [`checklist-entrega.md`](checklist-entrega.md)**. Reporta únicamente el resumen compacto:

```markdown
## Resumen de entrega (Micro)
- Modo: Micro (escalado: no)
- Checklist compacto de dedicado (`sqf-standards.md`): [PASA / NO PASA]
- Análisis estático (`sqflint` / `--lint`): [PASA / NO PASA / NO VERIFICADO]
- Estado global: [PASA / PASA (CON ÍTEMS NO VERIFICADOS: <lista>) / NO PASA (DETENIDO)]
```

- Si `Estado global` es `PASA` o `PASA (CON ÍTEMS NO VERIFICADOS)`: entregar el código final y, si aplica, aviso breve de ítems no verificados y sugerencias no bloqueantes.
- Si `Estado global` es `NO PASA (DETENIDO)`: omitir el código final y detallar los bloqueantes abiertos.
<!-- /CANON:ENTREGA -->
