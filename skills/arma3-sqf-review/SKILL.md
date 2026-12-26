---
name: arma3-sqf-review
description: >-
  Orquesta desarrollo y auditoría SQF de Arma 3 en servidor dedicado: CfgRemoteExec,
  init.sqf, remoteExec, publicVariable, JIP, HC, rendimiento, sqflint y documentación.
  Escala automáticamente en Micro, Estándar o Completo. Activar en scripts/sistemas
  nuevos o cambios de red/localidad. No usar para typos, ajustes triviales, dudas
  teóricas ni Python/otros lenguajes.
---

# Arma 3 SQF Review — Enrutador Capa 0

El agente principal es el **orquestador**: ejecuta el triage, arma el Paquete de Contexto, despacha subagentes en paralelo (ninguno invoca a otro), integra y aplica la Puerta de Calidad.

## 1. Triage Determinista y Escalado

Determinar el modo obligatoriamente con el script (nunca la raíz del plugin; códigos: `0` OK, `1` error de ruta, `10` `NO VERIFICADO`):
```bash
python skills/arma3-sqf-review/scripts/sqf_orchestrator.py --root <raíz del proyecto> --mode-query
```
- **Micro**: 1 archivo `.sqf` aislado, `<= 50` líneas, sin señales de red, ciclo de vida ni scheduler.
- **Estándar**: 2–3 archivos, `> 50` líneas, o cualquier señal de escalado.
- **Completo**: `>= 4` archivos o `>= 3` módulos, JIP, HC, persistencia o auditoría completa.
- **Escalado Micro → Estándar** (`scripts/sqf_models.py`): red/MP (`remoteExec*`, `publicVariable*`, `setVariable` público, `isDedicated`/`isServer`/`hasInterface`, JIP/HC), ciclo de vida incluido nombre de archivo (`init*.sqf`, `description.ext`, `config.cpp`, `CfgRemoteExec`, `CfgFunctions`), scheduler (`while`, `waitUntil`, `EachFrame`, `spawn`, `execVM`, escaneos, EH) o `> 50` líneas.
- **Bordes**: inventario vacío → `NO VERIFICADO` (pedir ruta, jamás Micro); fallo del script → `Estándar` (`NO VERIFICADO`, jamás Micro manual); `--mode` respeta override salvo Micro con red (escalar).

## 2. Flujo y Roles

**Subagentes de flujo de usuario** (ver participación y propiedad única en `references/rubrica.md` y `agents/README.md`):
- **Diseño/Creación**: `sqf-innovator` (viabilidad de mecánicas), `sqf-architect` (plan y contratos), `sqf-developer` (hasta 3 en paralelo por módulo disjunto).
- **Revisión**: `sqf-static-analyzer` (consume `--lint`), `sqf-mission-config-auditor` (`CfgRemoteExec`/init), `sqf-best-practices-reviewer` (estándar), `sqf-locality-auditor` (red/JIP/HC), `sqf-performance-auditor` (scheduler/fugas).
- **Cierre**: `sqf-test-plan-generator` (plan dedicado + JIP), `sqf-doc-writer` (guía de uso si hay API pública o MP).
- **Mantenimiento del plugin** (fuera del flujo de usuario; ver `agents/README.md`): `sqf-claim-verifier`.

**Secuencia Estándar/Completo**:
1. Perfil + Triage (`--mode-query`) → 2. Innovación/Diseño (si aplica) → 3. Verificación wiki local (`scripts/sqf_wiki_reader.py --command <cmd>`, web solo fallback; sin evidencia = `NO VERIFICADO`) + Config → 4. Implementación → 5. Revisión paralela con lint obligatorio:
```bash
python skills/arma3-sqf-review/scripts/sqf_orchestrator.py --root <raíz del proyecto> --lint
```
6. Corrección (máx. **3 iteraciones**, orden `locality → performance → best-practices`; re-ejecutar `--lint` + revisor) → 7. Puerta de Calidad (`0` bloqueantes) → 8. Pruebas, Docs y Entrega (`references/checklist-entrega.md`).

**Modo Micro**: escribir → checklist compacto de dedicado (`references/sqf-standards.md`; P0 #3: `if (hasInterface)` NO legitima UI en servidor, separar en `initPlayerLocal.sqf` o `remoteExec` dirigido) → `--lint` obligatorio si hay archivo → `sqf-best-practices-reviewer` → máx. 3 iteraciones → plantilla mínima (`references/report_format.md`). **NO cargar `references/checklist-entrega.md`.**

## 3. Invariantes P0 y Puerta de Calidad

SSOT en `references/invariants.md`. **7 Bloqueantes (P0)**: (1) sintaxis SQF / fugas de scope (`private`/`params`), (2) softlocks, bucles infinitos o bloqueos `init*`/`postInit`, (3) dedicado (`player` o UI en servidor; `if (hasInterface)` no legitima UI), (4) `sleep`/`uiSleep`/`waitUntil` en unscheduled, (5) remota fuera de whitelist `CfgRemoteExec` (`mode = 1`), (6) contratos/`params` rotos, (7) `CBA`/`ACE3` con perfil `no`.

**Puerta Infranqueable**: `>= 1` bloqueante tras 3 iteraciones → `DETENIDO (NO PASA)`, prohibido entregar. Sin `sqflint` o `Arma3Server` ejecutado → `NO VERIFICADO` (jamás `PASA`).

## 4. Paquete de Contexto (traspaso a subagentes)

```text
PERFIL: ARMA_VERSION=<v> | DESTINO=<mision|addon> | SERVIDOR_DEDICADO=<ruta|no> | SQFLINT=<ruta|no> | MODO=<Micro|Estándar|Completo> [| HC=<sí|no> | CBA=<sí|no> | ACE3=<sí|no>]
OBJETIVO: <1-3 líneas>
ARCHIVOS / RAÍZ: <rutas del proyecto>
MÁQUINA: <servidor|cliente|HC|todos por archivo> | ESCALA: <jugadores/IA/objetos o desconocida>
CONTRATO: <interfaces del plan, si existe>
HECHOS WIKI: <comando | argument | effect | estado>
INFORMES PREVIOS: <salida de --lint / config / hallazgos a corregir>
ESTÁNDAR: references/sqf-standards.md
RESTRICCIONES: <archivos intocables y límites>
```
*(Los subagentes no heredan esta skill; todo contexto necesario viaja en este paquete.)*

## 5. Enrutamiento SSOT (carga bajo demanda)

| Referencia | Cuándo cargarla |
|---|---|
| `references/invariants.md` | Definición normativa de los 7 P0, Puerta de Calidad y honestidad técnica |
| `references/rubrica.md` | Severidades, propiedad de reglas (sin duplicados) y participación por modo |
| `references/report_format.md` | Plantilla mínima (Micro) y tabla completa de 10 ítems (Estándar/Completo) |
| `references/sqf-standards.md` | Estándar único de escritura + checklist compacto de dedicado (todos los modos) |
| `references/diferencial-misiones-addons.md` | Criterios exclusivos según `DESTINO: mision` vs `DESTINO: addon` |
| `references/cba-ace3.md` | **Condicional**: cargar SOLO si `PERFIL` declara `CBA: sí` o `ACE3: sí` |
| `references/ui-hpp.md` | **Condicional**: cargar SOLO en tareas con UI o archivos `.hpp` |
| `references/wiki-cache.md` | Consulta puntual vía `grep_search`/`sqf_wiki_reader.py`; nunca carga completa |
| `references/checklist-entrega.md` | **Solo Estándar/Completo** (bloques A–I); NO cargar en Micro |
| `agents/README.md` | Catálogo de subagentes y rol de mantenimiento (`sqf-claim-verifier`) |
