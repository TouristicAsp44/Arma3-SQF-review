---
trigger: always_on
description: Puntero N1 de invariantes SQF Arma 3 (dedicado, scope, unscheduled y honestidad técnica)
---

# Invariantes SQF — Arma 3 (Puntero N1)

Fuente canónica única:
- `skills/arma3-sqf-review/references/invariants.md` (7 bloqueantes P0, Puerta de Calidad, honestidad)
- `skills/arma3-sqf-review/references/sqf-standards.md` (estándar de escritura y checklist compacto)

## Reglas críticas (siempre activas)

- **Scope**: toda variable local declarada con `private` o `params`; cero fugas al scope exterior.
- **Unscheduled**: `sleep`, `uiSleep` y `waitUntil` solo con `canSuspend == true` (nunca en `preInit`, EH o `remoteExecCall`).
- **Dedicado (headless)**: `player` es `objNull`; lógica de jugador va en `initPlayerLocal.sqf` o por `remoteExec` al `owner`. Diagnóstico con `diag_log`, no `systemChat`.
- **Cero UI en servidor**: prohibido `hint`, `cutText`, `createDialog`, `uiNamespace`, `ppEffect` en rutas de servidor; `if (hasInterface)` NO la legitima.
- **Localidad y arranque**: no confundir `isServer`, `isDedicated` y `hasInterface`; sin esperas bloqueantes en `init.sqf`, `initServer.sqf` o `postInit` (delegar a `spawn` o PFH).
- **Honestidad**: lo no ejecutado en `Arma3Server` o `sqflint` se reporta `NO VERIFICADO`, jamás `PASA`.

Para scripts nuevos, auditorías o cambios de red/JIP/HC, activar la skill `arma3-sqf-review`.
