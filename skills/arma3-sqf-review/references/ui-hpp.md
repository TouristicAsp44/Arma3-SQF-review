---
description: Mini-referencia concisa de UI y archivos .hpp en Arma 3 (RscTitles, diálogos, safeZone/pixelGrid, IDD/IDC, limpieza Unload/uiNamespace y P0 #3). Cargar bajo demanda.
---

# Referencia UI y `.hpp` — Arma 3 (carga bajo demanda)

Cargar esta referencia únicamente cuando el proyecto incluye archivos `.hpp` de interfaz, `RscTitles`, diálogos (`createDialog`) o manipulación de `display`/`control` en cliente.

## 1. Recordatorio crítico (P0 #3)
- La UI es **estrictamente de cliente** (`hasInterface`), **nunca** de servidor dedicado ni de Headless Client.
- Prohibido ejecutar comandos de interfaz (`createDialog`, `cutRsc`, `findDisplay`, `displayCtrl`, `ctrlCreate`, `uiNamespace`, `hint`, `titleText`, `ppEffect`, etc.) en rutas de servidor, **incluso detrás de `if (hasInterface)`** (ver [invariants.md](invariants.md) P0 #3 y [sqf-standards.md](sqf-standards.md) Regla 11).
- Si el servidor necesita disparar o actualizar UI, debe invocar una función cliente explícita mediante `remoteExec` (registrada en `CfgRemoteExec >> Functions`).

## 2. `RscTitles` (HUD) vs `createDialog` (Diálogo modal)
- **`RscTitles` vía `cutRsc`** (HUD no bloqueante):
  - No captura el ratón ni bloquea el movimiento/disparo del jugador.
  - Usar siempre una capa dedicada (`"TAG_hudLayer" cutRsc ["TAG_RscHud", "PLAIN", -1, false];`) o `BIS_fnc_rscLayer` para no pisar capas de otros scripts/mods.
  - Cerrar explícitamente con `"TAG_hudLayer" cutText ["", "PLAIN"];`.
- **`createDialog`** (diálogo modal bloqueante):
  - Captura ratón y teclado; usar solo para menús interactivos (tiendas, configuradores, pantallas de selección).
  - Verificar que no haya otro diálogo abierto si puede haber colisión (`!dialog`), y ofrecer cierre limpio (`closeDialog 0` / `Escape`).

## 3. Posicionamiento multi-resolución seguro
- Nunca hardcodear coordenadas absolutas asumiendo 16:9 ni una sola escala de interfaz.
- Anclar a los bordes reales de pantalla con **`safeZoneX`**, **`safeZoneY`**, **`safeZoneW`**, **`safeZoneH`** (p. ej. esquina superior izquierda: `x = safeZoneX + ...`, `y = safeZoneY + ...`).
- Para tamaños de fuente, márgenes y rejillas consistentes entre resoluciones y escalas de UI, usar **`pixelGrid`**, **`pixelGridNoUIScale`** o **`pixelGridBase`** (`pixelW`/`pixelH` para bordes de 1 píxel exacto).

## 4. Prevención de colisiones de `idd` e `idc`
- Reservar un **rango numérico propio por `TAG`/prefijo** y documentarlo mediante macros en un `.hpp` común (ej. `#define TAG_IDD_MENU 84200`, `#define TAG_IDC_LISTA 84201`).
- Evitar IDDs/IDCs bajos (`-1` salvo controles decorativos que no se referencian, `0–9999` frecuentemente usados por el motor y el juego base).
- En `RscTitles` no reutilizar el mismo `idd` entre capas simultáneas; cada recurso activo debe tener `idd` único (o usar `onLoad = "uiNamespace setVariable ['TAG_rscHud', _this select 0];"`).

## 5. Limpieza en `Unload` EH y saneamiento de `uiNamespace`
- Guardar referencias de `display` en `uiNamespace` con prefijo `TAG_` únicamente durante la vida del diálogo/HUD (`onLoad` / `displayAddEventHandler`).
- Registrar obligatoriamente un handler **`Unload`** (`onUnload` en `.hpp` o `displayAddEventHandler ["Unload", { ... }]`) para:
  1. Limpiar referencias en `uiNamespace`: `uiNamespace setVariable ["TAG_miDisplay", displayNull];` (o `nil`).
  2. Cancelar cualquier PFH (`CBA_fnc_removePerFrameHandler`) o `EachFrame` / `spawn` asociado a la actualización de controles del diálogo.
  3. Evitar guardar referencias a `control` o `display` en `missionNamespace` o variables globales sin comprobar `isNull _display` / `isNull _ctrl` antes de operar.
