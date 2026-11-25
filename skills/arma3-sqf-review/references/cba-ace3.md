---
description: Reglas condicionales de integración con CBA_A3 y ACE3 para proyectos SQF de Arma 3 (cargar solo si CBA: sí o ACE3: sí).
---

# Reglas de Framework: CBA y ACE3 Condicionales

Esta referencia se carga **únicamente** cuando el Perfil del Proyecto declara `CBA: sí` o `ACE3: sí`. Si ambos son `no`, aplica el entorno vanilla estricto definido en `sqf-standards.md` (prohibición absoluta de dependencias silenciosas `CBA_fnc_*` o `ace_*`).

## Con CBA declarado (`CBA: sí`)
1. **Bucles y Tareas Periódicas (PFH)**:
   - Prohibido crear bucles continuos mediante `spawn { while {true} do { sleep ...; }; }`.
   - **Entorno unscheduled**: el callback de `CBA_fnc_addPerFrameHandler` se ejecuta siempre en contexto **unscheduled** (`canSuspend == false`). Está **prohibido** usar `sleep`, `uiSleep` o `waitUntil` dentro del callback (P0 #4).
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
1. **Detección y carga condicional**:
   - Clase de dependencia base en `requiredAddons[]`: `"ace_main"` (y submódulos específicos si se invocan directamente, p. ej. `"ace_interact_menu"`, `"ace_medical_engine"`).
   - Detección en tiempo de ejecución antes de invocar submódulos opcionales: `isClass (configFile >> "CfgPatches" >> "ace_main")`, `"ace_interact_menu"`, `"ace_medical"`.
   - Si el proyecto soporta modo dual o submódulos opcionales, encapsular las llamadas `ace_*` tras comprobación de `CfgPatches` y nunca inyectarlas cuando el perfil declare `ACE3: no` (P0 #7).
   - Fuente oficial: https://ace3.acemod.org/ (consultado 2026-10-03).
2. **Interacciones (`ace_interact_menu` vs `addAction` vanilla)**:
   - Cuando `ace_interact_menu` esté activo, preferir `ace_interact_menu_fnc_createAction` + `ace_interact_menu_fnc_addActionToObject` / `ace_interact_menu_fnc_addActionToClass` (interacción 3D/propia) en lugar de `addAction` vanilla donde aplique, para evitar saturar el menú de scroll y mantener coherencia UX.
   - Recordar que `addActionToObject` tiene efecto local (registrar en clientes / JIP) y `addActionToClass` debe ejecutarse una sola vez en `postInit`/cliente por clase.
3. **Sistema médico ACE3 (`ace_medical`) vs `setDamage`**:
   - Con `ace_medical` activo, **no usar `setDamage` directo** sobre unidades de infantería para curar (`setDamage 0`) ni aplicar heridas controladas: `setDamage` desincroniza las heridas, el estado de dolor/sangrado y la inconsciencia gestionados por ACE Medical.
   - Usar las APIs oficiales de ACE Medical (p. ej. `ace_medical_fnc_addDamageToUnit`, `ace_medical_treatment_fnc_fullHealLocal` / `fullHeal` respetando la localidad de la unidad).
4. **Configuración vía `CBA_settings` (`CBA_fnc_addSetting`)**:
   - Exponer parámetros configurables de misión/addon mediante `CBA_fnc_addSetting` durante `preInit` / `XEH_preInit` (en lugar de constantes hardcodeadas o `paramsArray` rígidos), permitiendo overrides por servidor/misión y sincronización automática con clientes y JIP.

## Referencia Vanilla (`CBA: no`, `ACE3: no`)
- **Bucles periódicos**: `spawn` controlado con handle almacenado, condición de parada y `sleep`/`uiSleep`, o `addMissionEventHandler ["EachFrame", { ... }]` con acumulador de delta de tiempo.
- **Eventos personalizados**: `[missionNamespace, "TAG_evento", { params ["_arg1"]; ... }] call BIS_fnc_addScriptedEventHandler;` y emisión con `[missionNamespace, "TAG_evento", [_arg1]] call BIS_fnc_callScriptedEventHandler;`.
- **Dependencia silenciosa**: introducir `CBA_fnc_*` o `ace_*` con `CBA: no` / `ACE3: no` es **Bloqueante** (ver `invariants.md` y `rubrica.md`).
