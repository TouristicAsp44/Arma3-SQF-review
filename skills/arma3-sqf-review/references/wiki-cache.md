# Caché compacta de referencia SQF (BIKI / a3ref)

- **URL base BIKI:** `https://community.bistudio.com/wiki/<Slug>`
- **Snapshot `a3ref`:** commit `2c396002987f3ab536931b5a4f627ae03397d449` (dataset `2026-11-04T21:31:31Z`, auditado `2026-11-25`)
- **Leyenda:** `AL` Arg Local | `AG` Arg Global | `EL` Efecto Local | `EG` Efecto Global
- **Uso obligatorio:** No cargar este archivo completo en contexto; consultar entradas puntuales vía `grep_search` o `python skills/arma3-sqf-review/scripts/sqf_wiki_reader.py --command <cmd>`.
- **Aviso:** Índice compacto de consulta rápida; toda verificación formal debe respaldarse con `sqf_wiki_reader.py` o la página BIKI oficial.

| Comando / Slug | Arg (AL/AG) | Efecto (EL/EG) | Nota |
|---|---|---|---|
| `remoteExec` | AG | EG | `params remoteExec [fnc, targets, JIP]`. Sujeto a `CfgRemoteExec` (mode=1, whitelist). Funciones en scheduled; comandos en unscheduled. |
| `remoteExecCall` | AG | EG | `params remoteExecCall [fnc, targets, JIP]`. Síncrono en unscheduled en target. PROHIBIDO `sleep`/`waitUntil`. Whitelist en `CfgRemoteExec`. |
| `publicVariable` | AL | EG | Broadcast global de variable. No dispara PVEH en máquina emisora. Alto coste en bucles. |
| `publicVariableServer` | AL | EL (Servidor) | Envía variable únicamente al servidor dedicado / host (`clientOwner` 2). |
| `publicVariableClient` | AL | EL (Cliente) | `clientId publicVariableClient "var"`. Envía variable solo al ID de máquina indicado. |
| `addEventHandler` | AG | EL | Manejador local a la máquina; no transfiere con `setOwner`. Requiere `removeEventHandler`. |
| `removeEventHandler` | AG | EL | `entity removeEventHandler [type, id]`. Elimina EH por ID para evitar fugas. |
| `addMissionEventHandler` | AL | EL | Manejador de misión (`EachFrame`, `PlayerConnected`, `Ended`). Requiere baja con `removeMissionEventHandler`. |
| `removeMissionEventHandler` | AL | EL | Elimina manejador de misión para prevenir leaks en `EachFrame`. |
| `params` | AL | EL | Declara y tipa variables locales con defaults seguros ante inputs inválidos. |
| `spawn` | AL | EL | Crea hilo asíncrono en scheduler. Permite `sleep`/`waitUntil`. Retorna Script Handle. |
| `call` | AL | EL | Ejecución síncrona en entorno del llamador. En unscheduled, `sleep` causa error. |
| `execVM` | AG | EL | Compila y ejecuta archivo SQF en hilo scheduled. Evitar en bucles o llamadas recurrentes. |
| `waitUntil` | AL | EL | Suspende hilo scheduled hasta `true`. En servidor con `player` causa softlock infinito. Requiere cadencia y timeout. |
| `sleep` | AL | EL | Pausa en tiempo de simulación (~0.03 s mín.). Solo entorno scheduled. |
| `uiSleep` | AL | EL | Pausa en tiempo real de interfaz (no afectada por pausa/`setAccTime`). Solo scheduled. |
| `isServer` | AL | EL | `true` en servidor dedicado y host; `false` en clientes puros y HC. |
| `isDedicated` | AL | EL | `true` únicamente en servidor dedicado sin interfaz humana. |
| `hasInterface` | AL | EL | `true` si hay UI/jugador humano; `false` en dedicado y Headless Client. |
| `createUnit` | AL | EG | `group createUnit [type, pos, ...]`. Verificado en `a3ref`: `group` debe ser local (si no, registra warning); unidad sincronizada globalmente. |
| `createVehicle` | AG | EG | `type createVehicle pos`. Crea vehículo con propagación global. Preferente en servidor en MP. |
| `deleteVehicle` | AG | EG | Elimina entidad globalmente en todas las máquinas conectadas. |
| `addAction` | AG | EL | `object addAction [title, script, ...]`. Verificado en `a3ref` (`AG`/`EL`). Acción local; ejecutar en clientes para visibilidad. |
| `removeAction` | AG | EL | `object removeAction id`. Elimina acción local por ID en la máquina donde se añadió. |
| `hint` | AL | EL | UI solo cliente humano. PROHIBIDO en rutas que puedan correr en servidor (`hasInterface` no lo legitima); enviar vía `remoteExec` al cliente. |
| `diag_log` | AL | EL | Escribe línea en `arma3.rpt` local. Crítico para diagnóstico en servidor dedicado. |
| `setOwner` | AG (Servidor) | EG | `object setOwner clientID`. Solo servidor; transfiere localidad de objeto/IA a otro cliente o HC. |
| `setGroupOwner` | AG (Servidor) | EG | `group setGroupOwner clientID`. Solo servidor (`server_exec`); transfiere localidad de todo el grupo a otro cliente o HC. |
| `owner` | AG (Servidor) | EL | Solo servidor (`server_exec`). Retorna `clientOwner` ID de la máquina donde el objeto es local. |
| `clientOwner` | AL | EL | Retorna el ID de red de la máquina actual (`2` = servidor dedicado/host). |
| `isRemoteExecuted` | AL | EL | Retorna `true` si el contexto actual proviene de `remoteExec`/`remoteExecCall` (`false` en SP). |
| `remoteExecutedOwner` | AL | EL | Retorna el client ID que disparó el `remoteExec` actual. Validación de seguridad en servidor. |
| `didJIP` | AL | EL | `true` si la máquina cliente actual se unió a la partida en progreso (JIP). |
| `createHashMap` | AL | EL | Crea un `HashMap` vacío local (O(1) lookup, Arma 3 v2.02+). |
| `playSoundUI` | AL | EL | Reproduce sonido 2D en canal UI local sin atenuación espacial (Arma 3 v2.02+). |
