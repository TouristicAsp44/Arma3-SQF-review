---
description: Reglas condicionales de integración con CBA_A3 y ACE3 para proyectos SQF de Arma 3 (cargar solo si CBA: sí o ACE3: sí).
---

# Reglas de Framework: CBA y ACE3 Condicionales

Esta referencia se carga **únicamente** cuando el Perfil del Proyecto declara `CBA: sí` o `ACE3: sí`. Si ambos son `no`, aplica el entorno vanilla estricto definido en `sqf-standards.md` (prohibición absoluta de dependencias silenciosas `CBA_fnc_*` o `ace_*`).

## Con CBA declarado (`CBA: sí`)
1. **Bucles y Tareas Periódicas (PFH)**:
   - Prohibido crear bucles continuos mediante `spawn { while {true} do { sleep ...; }; }`.
   - Usar obligatoriamente `CBA_fnc_addPerFrameHandler` y almacenar el identificador de handle para su cancelación con `CBA_fnc_removePerFrameHandler`:
     ```sqf
     private _handle = [{
         params ["_args", "_handle"];
         _args params ["_unit"];
         if (!alive _unit) exitWith { [_handle] call CBA_fnc_removePerFrameHandler; };
         // Lógica recurrente
     }, _cadenciaSegundos, [_unit]] call CBA_fnc_addPerFrameHandler;
     ```
2. **Eventos Desacoplados**:
   - Registrar escuchas: `["TAG_evento", { params ["_arg1", "_arg2"]; ... }] call CBA_fnc_addEventHandler;`.
   - Emisión orientada a localidad: `CBA_fnc_localEvent`, `CBA_fnc_serverEvent`, `CBA_fnc_globalEvent`, `CBA_fnc_targetEvent`.
3. **Detección y `CfgPatches`**:
   - Clase de dependencia en `requiredAddons[]`: `"cba_main"`.
   - Detección en tiempo de ejecución: `isClass (configFile >> "CfgPatches" >> "cba_main")`.
   - Fuente oficial: https://github.com/CBATeam/CBA_A3 (consultado 2026-10-03).

## Con ACE3 declarado (`ACE3: sí`)
1. **Detección e Integración**:
   - Clase de dependencia en `requiredAddons[]`: `"ace_main"`.
   - Detección en tiempo de ejecución: `isClass (configFile >> "CfgPatches" >> "ace_main")`.
   - Fuente oficial: https://ace3.acemod.org/ (consultado 2026-10-03).

## Referencia Vanilla (`CBA: no`, `ACE3: no`)
- **Bucles periódicos**: `spawn` controlado con handle almacenado, condición de parada y `sleep`/`uiSleep`, o `addMissionEventHandler ["EachFrame", { ... }]` con acumulador de delta de tiempo.
- **Eventos personalizados**: `[missionNamespace, "TAG_evento", { params ["_arg1"]; ... }] call BIS_fnc_addScriptedEventHandler;` y emisión con `[missionNamespace, "TAG_evento", [_arg1]] call BIS_fnc_callScriptedEventHandler;`.
- **Dependencia silenciosa**: introducir `CBA_fnc_*` o `ace_*` con `CBA: no` / `ACE3: no` es **Bloqueante** (ver `invariants.md` y `rubrica.md`).
