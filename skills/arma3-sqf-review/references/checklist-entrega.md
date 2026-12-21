---
description: Checklist de entrega y criterios de verificación deterministas para proyectos SQF de Arma 3 (misiones y addons).
---

# Checklist de Entrega y Salida — arma3-sqf-review

Criterios de verificación (`PASA`, `NO PASA`, `NO VERIFICADO`) para misiones y addons de Arma 3. Las reglas canónicas residen en [invariants.md](invariants.md), [rubrica.md](rubrica.md) y [sqf-standards.md](sqf-standards.md); aquí solo se enumeran los puntos de control sin duplicarlas.

## 1. Regla de Estados
- **`PASA`**: Comprobado mediante análisis estático (`sqf_orchestrator.py --root <raíz> --lint`), inspección de código o fuente primaria (`a3ref`/BIKI).
- **`NO PASA`**: Violación de invariante o defecto bloqueante; detiene la entrega.
- **`NO VERIFICADO`**: No comprobable en el entorno actual (p. ej., `SQFLINT_NO_DISPONIBLE`, falta de binarios `Arma3Server`/`sqfvm`). Nunca se asume como `PASA`.

## 2. Bloques de Verificación (A – I)

### Bloque A: Compilación y Sintaxis
- [ ] **A.1 Análisis estático**: `python skills/arma3-sqf-review/scripts/sqf_orchestrator.py --root <raíz> --lint` termina con exit `0` y `bloqueantes=0` (`PASA`); exit `10` o `SQFLINT_NO_DISPONIBLE` → `NO VERIFICADO`; exit `1` o bloqueantes > 0 → `NO PASA`.
- [ ] **A.2 Compatibilidad de versión**: Comandos vigentes para `ARMA_VERSION`.
- [ ] **A.3 Sin comandos obsoletos**: Ausencia de primitivas obsoletas (p. ej., `BIS_fnc_MP`; `sqf-standards.md` Regla 8).
- [ ] **A.4 Directivas y rutas**: `#include`, `#define` y rutas de recursos en `description.ext`/`config.cpp` (`CfgMusic`, `CfgSounds`, `CfgFunctions`, imágenes): estrictamente ASCII y existentes en disco (`Ogg Vorbis` válido en `.ogg`).

#### Ítem 9 del Checklist de Entrega
| Ítem / Disciplina | Estado | Regla de Cobertura Documental |
|---|---|---|
| 9. Verificación de Comandos en Wiki / BIKI | PASA / NO VERIFICADO | **PASA**: 100% de tokens candidatos contrastados contra `a3ref` (`commit: <git_sha_runtime>`, 0 ausentes, 0 bloqueantes).<br>**NO VERIFICADO**: <100% contrastados o `SQFLINT_NO_DISPONIBLE` (indicar bloqueantes por comando no identificado). |

### Bloque B: Invariantes de Servidor Dedicado (ver `invariants.md`)
- [ ] **B.1 Arranque headless y RPT limpio**: Sin errores ni warnings de pre-inicialización en dedicado.
- [ ] **B.2 Aislamiento de `player`**: Cero usos de `player` en hilos de servidor (`isDedicated`).
- [ ] **B.3 Sin softlock por jugador**: Prohibido `waitUntil {!isNull player}` en servidor (`initServer.sqf`).
- [ ] **B.4 Sin UI en servidor**: Cumple `sqf-standards.md` Regla 11 (ni siquiera con guarda `hasInterface`).
- [ ] **B.5 Sin suspensión en unscheduled**: Cumple `sqf-standards.md` Regla 5 (`sleep`/`uiSleep`/`waitUntil`).
- [ ] **B.6 Acotamiento de `waitUntil`**: Cadencia y timeout obligatorios (`sqf-standards.md` Regla 6).

### Bloque C: Red, Locality y Seguridad (ver `invariants.md` y `sqf-standards.md` Regla 8)
- [ ] **C.1 Targets explícitos**: `remoteExec`/`remoteExecCall` con destino concreto y justificado.
- [ ] **C.2 Whitelist `CfgRemoteExec`**: Funciones y comandos remotos registrados en `Functions` y `Commands` (`mode = 1`, prohibido `mode = 2` explícito; `class Commands` obligatorio ante comandos remotos y recomendado en todo MP, con `allowedTargets` y `jip` coherentes).
- [ ] **C.3 Validación en servidor**: Funciones remotas sensibles validan `remoteExecutedOwner`.
- [ ] **C.4 Sin broadcast de alta frecuencia**: Prohibido `remoteExec`/`publicVariable` por frame o en bucles rápidos.
- [ ] **C.5 Persistencia JIP**: Llamadas con `JIP = true` con ID registrado/limpiado; recuperación en `initPlayerLocal.sqf`; verificar que cues puntuales (`playMusic`) no re-disparen pistas vencidas a clientes JIP tardíos.

### Bloque D: Ciclo de Vida y Limpieza
- [ ] **D.1 Baja de handlers y acciones**: Todo EH y `addAction` tiene su baja (`sqf-standards.md` Regla 10).
- [ ] **D.2 Scope y variables locales**: Cumple `sqf-standards.md` Regla 1 (`private`/`params`).
- [ ] **D.3 Nomenclatura global**: Prefijo `TAG_` / `TAG_fnc_` (`sqf-standards.md` Regla 3).
- [ ] **D.4 Orden de inicialización**: Funciones públicas compiladas antes de cualquier invocación o evento remoto.

### Bloque E: Robustez y Manejo de Errores
- [ ] **E.1 `params` tipado con defaults**: Cumple `sqf-standards.md` Regla 1.
- [ ] **E.2 Límites y nulos**: Validación con `isNull` y tamaño de array antes de `select`.
- [ ] **E.3 Evaluación perezosa**: `&& { ... }` / `|| { ... }` conforme a `sqf-standards.md` Regla 2.
- [ ] **E.4 Frameworks (CBA/ACE3)**: Cumple perfil del proyecto (`sqf-standards.md` y [cba-ace3.md](cba-ace3.md)).

### Bloque F: Rendimiento y Scheduler
- [ ] **F.1 Cadencia en bucles periódicos**: PFH (`cba-ace3.md`) o alternativa vanilla acotada (`sqf-standards.md` Regla 10).
- [ ] **F.2 Cero compilaciones repetitivas**: Sin `execVM` en bucles; `CfgFunctions`/`compileFinal` (`sqf-standards.md` Reglas 4 y 7).
- [ ] **F.3 Inicialización ágil**: Sin bloqueos prolongados en `init*.sqf` ni `postInit` (`invariants.md`, `sqf-standards.md` Regla 5).

### Bloque G: Plan de Pruebas
- [ ] **G.1 Cobertura**: Escenarios para Dedicado, Cliente UI, JIP tardío y desconexión/reconexión.
- [ ] **G.2 Reproducibilidad**: Precondición, acción, resultado esperado y señal de fallo.
- [ ] **G.3 Auditoría RPT**: Directrices de revisión de `arma3server.rpt`.

### Bloque H: Entrega y Empaquetado
- [ ] **H.1 Rutas relativas**: Cero rutas absolutas locales.
- [ ] **H.2 Dependencias declaradas**: Versión y mods documentados en guía y configuración.
- [ ] **H.3 Guía de despliegue**: Alineada con `DESTINO` (Misión vs Addon).

### Bloque I: Honestidad Técnica
- [ ] **I.1 Desglose de estados**: Tabla completa (`PASA` / `NO PASA` / `NO VERIFICADO`).
- [ ] **I.2 Cero bloqueantes abiertos**: Prohibido declarar "terminado" con ítems obligatorios en `NO PASA`.
- [ ] **I.3 Transparencia dinámica**: Pruebas de servidor dedicado reportadas como `NO VERIFICADO` si no hubo ejecución real.

## 3. Sección Diferencial: Misiones (Eden) vs Addons (Mods)
> Para criterios específicos según `DESTINO`, consultar [diferencial-misiones-addons.md](diferencial-misiones-addons.md).
