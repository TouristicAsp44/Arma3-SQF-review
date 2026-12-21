---
description: Reglas canónicas de escritura y diseño SQF de Arma 3 para desarrolladores y revisores del equipo.
---

# Estándar SQF del equipo (fuente única)

Lo usan developer (para escribir), reviewers (para revisar) y orquestador (checklist Micro).
Es la fuente canónica de las **reglas de escritura** del equipo.

## Reglas de código
1. Toda variable local con `private _x = …;`. En funciones/EH, `params` tipado con defaults al inicio: `params [["_unit", objNull, [objNull]], ["_n", 0, [0]]];`
2. Evaluación perezosa `a && {b}` cuando `b` es costoso, tiene efectos o puede fallar con `a` falso. No en condiciones triviales.
3. Nombres: camelCase, significativos; `_i` solo en índices; constantes `MAYUS_CON_GUION`; globales y claves `setVariable` con prefijo `TAG_`; funciones `TAG_fnc_nombre`.
4. Funciones globales: `compileFinal` o CfgFunctions. Sin código ejecutable suelto en variables globales.
5. `call` por defecto (cero sobrecoste de scheduler); `spawn` solo si hace falta suspensión (`sleep`, `uiSleep`, `waitUntil`).
   - **Contextos UNSCHEDULED (`canSuspend == false`)**: `preInit` (`preInit = 1`), Event Handlers del motor (`addEventHandler`, `addMissionEventHandler`), `remoteExecCall`, callbacks de `CBA_fnc_addPerFrameHandler` (si `CBA: sí`), y funciones atómicas ejecutadas en `call` dentro de ellos. NUNCA usar `sleep`, `uiSleep` ni `waitUntil` en unscheduled (provoca error de script inmediato o detención silenciosa).
   - **Contextos SCHEDULED (`canSuspend == true`)**: `init.sqf`, `initServer.sqf`, `initPlayerLocal.sqf`, `initPlayerServer.sqf`, funciones `postInit` (`postInit = 1`), y scripts ejecutados mediante `spawn` o `execVM`.
   - **Regla de arranque en scripts de inicialización**: Aunque `init.sqf`, `initServer.sqf` y `postInit` se ejecutan en entorno scheduled, se PROHÍBE el uso de `sleep` o `waitUntil` bloqueantes prolongados en su flujo principal para evitar retrasar el arranque de la misión o congelar la pantalla de carga de los jugadores. Toda espera prolongada o bucle continuo debe delegarse a un `spawn` desacoplado o a un Per-Frame Handler (PFH).
   - **`sleep` vs `uiSleep`**: Ambos requieren obligatoriamente un entorno scheduled (`canSuspend == true`). `sleep` se rige por el tiempo de simulación (`time`) y se pausa con el menú de pausa o con `accTime == 0`. `uiSleep` se rige por el tiempo de sistema (`uiTime` / `diag_tickTime`) y continúa contando durante pausas, briefings o pantallas de carga. Ninguno funciona en unscheduled.
   - *Referencias oficiales de la Biki (consultadas 2026-10-03)*:
     * Event Scripts: https://community.bistudio.com/wiki/Event_Scripts
     * Functions Library (preInit/postInit): https://community.bistudio.com/wiki/Functions_Library_(Arma_3)
     * sleep: https://community.bistudio.com/wiki/sleep
     * uiSleep: https://community.bistudio.com/wiki/uiSleep
     * canSuspend: https://community.bistudio.com/wiki/canSuspend
6. `waitUntil` siempre con cadencia de suspensión (`sleep` / `uiSleep`) y condición alcanzable con salida obligatoria por timeout. Jamás usar `waitUntil` en contextos unscheduled.
7. Sin `execVM` repetido en bucles; sin lecturas repetidas de la misma global en un bucle; `getVariable [n, default]`; `isEqualTo` para tipos mixtos; `findIf`/`count`/`apply` cuando simplifican.
8. Red: target explícito en `remoteExec`; `publicVariableServer/Client` si el destino es conocido; no broadcast de alta frecuencia; JIP con ID guardado y borrado explícito (evitar JIP persistente en cues puntuales de `playMusic` salvo limpieza explícita con `remoteExec ["", _jipId]`); nada de `BIS_fnc_MP`. Toda función o comando invocado de forma remota (`remoteExec` o `remoteExecCall`) debe estar registrado en la whitelist de `CfgRemoteExec >> Functions` y `CfgRemoteExec >> Commands` (`mode = 1`; prohibido `mode = 2` explícito en `Functions` o `Commands` (`P0 #5`); declarar `class Commands` es obligatorio cuando se invocan comandos remotos y recomendado en todo MP) para evitar fallos silenciosos o ejecución abierta en servidores dedicados.
   - Fuente oficial: https://community.bistudio.com/wiki/Arma_3:_CfgRemoteExec (consultado 2026-10-03: VERIFICADO).
9. Sin `diag_log`/debug residual en la entrega (o tras una macro/flag `TAG_debug`).
10. Rendimiento: bucles persistentes con cadencia y condición de salida; sin escaneos globales (`allUnits`, `allMissionObjects`, `nearestObjects` grandes) dentro de bucles o EH frecuentes; `pushBack` en vez de `_a = _a + [x]`; guardar el handle de todo `spawn` de larga vida; todo `addEventHandler` y objeto/grupo creado tiene su limpieza.
11. Interfaz en servidor dedicado: los comandos de interfaz, hint, hintC, titleText, cutText, dialog, createDialog, ctrlCreate, displayCtrl, findDisplay, uiNamespace, ppEffect y afines, no se usan en ninguna ruta que pueda ejecutarse en el servidor, y una guarda if hasInterface no los legitima, porque la guarda solo evita el error y no el trabajo inutil. Si hace falta retroalimentacion visual, va por remoteExec al cliente. Cuando el proyecto incluya archivos `.hpp` o UI de cliente (`RscTitles`, `createDialog`, `uiNamespace`), cargar y aplicar [ui-hpp.md](ui-hpp.md).
12. Rutas y recursos en `description.ext` / `config.cpp`: todas las rutas de archivo o carpeta (`CfgMusic`, `CfgSounds`, `CfgFunctions` `file =`, `loadScreen`, `overviewPicture`, claves `picture*` como `pictureButton`/`pictureSelect`, `#include`) deben usar estrictamente caracteres **ASCII** (sin tildes, `ñ` ni símbolos no-ASCII; ej. `Music\` en lugar de `Música\`) y resolver a archivos/carpetas existentes en disco (en `config.cpp` de addon se resuelven primero contra la raíz del propio addon y se degradan a `SUGERENCIA` si no son verificables desde el proyecto, o a `NO_VERIFICADO` en proyectos empaquetados en PBO). Los archivos de audio `.ogg` deben ser **Ogg Vorbis** válidos y el volumen en `sound[]` debe escribirse como float (`1`) o `db+0` sin espacios.

## Headless Client (HC) avanzado
- **Detección estándar**: identificar un Headless Client exclusivamente con `!hasInterface && !isServer` (nunca asumir que el HC es servidor ni que tiene `player`/UI).
- **Transferencia de grupos IA**: usar **`setGroupOwner`** (ejecutado en el servidor con el `owner` del HC) para transferir grupos de IA completos, **no `setOwner`** sobre unidades sueltas (el motor devuelve la localidad al propietario del grupo y rompe waypoints/órdenes).
- **Recuperación ante desconexión de HC**: al caer un HC, el servidor recupera automáticamente el ownership de los grupos transferidos, pero los bucles/EHs locales que corrían en el HC se pierden. Registrar el Mission Event Handler `HandleDisconnect` en el servidor (para detectar la baja del slot HC y reasignar grupos a otro HC o al servidor) y/o el Event Handler `Local` en unidades/grupos para re-enganchar lógica local tras cualquier cambio de localidad.

## Cabecera de función (BI-style, en español)
```
/*
 * Función: TAG_fnc_nombre
 * Descripción: <qué hace, 1 línea>
 * Parámetros: 0: <tipo> <nombre> - <desc> (por defecto: …)
 * Retorno: <tipo> - <desc>
 * Ejecución: <servidor|cliente|HC|todos> · <scheduled|unscheduled>
 * Efecto de red: <ninguno|remoteExec a …|publicVariable …>
 * Ejemplo: [player] call TAG_fnc_nombre;
 */
```

## Reglas de Framework: CBA y ACE3 Condicionales

El código debe adaptarse estrictamente al **Perfil del Proyecto** (`CBA: sí/no`, `ACE3: sí/no`):
- **Si `CBA: sí` o `ACE3: sí`**: cargar y aplicar [cba-ace3.md](cba-ace3.md) (PFH con `CBA_fnc_addPerFrameHandler`, eventos desacoplados `CBA_fnc_*Event`, detección vía `CfgPatches >> "cba_main"` / `"ace_main"`).
- **Si `CBA: no` y `ACE3: no` (entorno vanilla estricto)**: usar alternativas vanilla (`spawn` acotado con handle y salida, `EachFrame` con delta time, `BIS_fnc_*ScriptedEventHandler`). Prohibido introducir identificadores `CBA_fnc_*` o `ace_*` (dependencia silenciosa = **Bloqueante**, ver `invariants.md`).

## Checklist de autoverificación (modo Micro, obligatorio antes de entregar)
- [ ] Todas las locales con `private`/`params`; params tipados si es función.
- [ ] Sin comandos de interfaz en rutas de servidor, ni siquiera con guarda `hasInterface`.
- [ ] Sin `sleep`/`uiSleep`/`waitUntil` en contexto unscheduled (`preInit`, EHs, `remoteExecCall`, callbacks de `CBA_fnc_addPerFrameHandler`).
- [ ] Sin `sleep` o esperas bloqueantes prolongadas en el hilo principal de `init.sqf`, `initServer.sqf` o `postInit`.
- [ ] Respetar perfil CBA/ACE3: sin dependencias silenciosas si `CBA: no`/`ACE3: no`; ver `cba-ace3.md` si aplica.
- [ ] Funciones remotas (`remoteExec`/`remoteExecCall`) declaradas en whitelist `CfgRemoteExec >> Functions` (`mode = 1`).
- [ ] Comandos no triviales verificados (o declarados sin verificar).
- [ ] Condiciones costosas con evaluación perezosa.
- [ ] Nombres y tag correctos; cabecera presente.
- [ ] Sin globales sin tag; sin debug residual.
- [ ] Bucles con cadencia y salida; sin escaneos globales en ciclos frecuentes; EH/objetos/grupos con limpieza.
- [ ] Si aparece cualquier señal de red, ciclo de vida (`init*.sqf`, `description.ext`, `config.cpp`), scheduler/rendimiento (`while`, `waitUntil`, `spawn`, `execVM`, `EachFrame`, escaneos globales) o el archivo supera 50 líneas → escalar a Estándar (en línea con `../scripts/sqf_models.py`).
