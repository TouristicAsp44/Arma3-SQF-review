# Arma 3 SQF Review Plugin

<p align="center">
  <img src="assets/logo.png" alt="Arma 3 SQF Review Logo" width="180">
</p>

<p align="center">
  <strong>Equipo de agentes de IA y arnés determinista para desarrollo, auditoría de localidad multijugador, rendimiento y mejores prácticas en scripts SQF de Arma 3.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11+-blue.svg" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Version-2.2.0-informational.svg" alt="Version 2.2.0">
  <img src="https://img.shields.io/badge/Tests-146%20passing-brightgreen.svg" alt="Tests">
  <img src="https://github.com/TouristicAsp44/Arma3-SQF-review/actions/workflows/ci.yml/badge.svg" alt="CI">
  <img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT">
  <img src="https://img.shields.io/badge/Arma%203-Vanilla%20%7C%20CBA%20%7C%20ACE3-orange.svg" alt="Arma 3">
</p>

---

## 🎯 Descripción General

`arma3-sqf-review` es un plugin avanzado para el entorno **Antigravity** diseñado específicamente para creadores de misiones y desarrolladores de mods/addons en **Arma 3**.

Desarrollar para Arma 3 en servidores dedicados (`Arma3Server`) presenta desafíos técnicos únicos: localidad de argumentos y efectos (`AL`/`AG`/`EL`/`EG`), jugadores que se unen en progreso (`JIP`), suspensión en contextos no programados (*unscheduled*), orden de inicialización y sincronización de red vía `remoteExec` y `publicVariable`. 

Este plugin implementa un **equipo colegiado de 11 subagentes especializados** guiados por un motor determinista en Python, asegurando que el código producido o auditado sea robusto, eficiente, respetuoso del scheduler y libre de fugas de variables o bloqueos de inicialización.

---

## 🏛️ Arquitectura de Ejecución

El plugin opera bajo el principio **"El script es la puerta, la prosa es el flujo"**:
- **La prosa (`SKILL.md`)** gobierna el flujo conversacional y el ciclo de corrección entre subagentes (máximo 3 iteraciones).
- **El script Python (`sqf_orchestrator.py`)** actúa como puerta de calidad determinista e inmutable: clasifica modos de proyecto, normaliza severidades del linter y aborta formalmente si persisten defectos bloqueantes tras 3 ciclos (Puerta de Calidad T09).

```
                               ┌─────────────────────────────┐
                               │   Usuario / Orquestador     │
                               └──────────────┬──────────────┘
                                              │ Triage (--mode-query)
                     ┌────────────────────────┴────────────────────────┐
                     ▼                                                 ▼
             Modo Micro (1 archivo)                         Modos Estándar / Completo
                     │                                                 │
        ┌────────────┴────────────┐                    ┌───────────────┴───────────────┐
        ▼                         ▼                    ▼               ▼               ▼
sqf-static-analyzer      sqf-best-practices      sqf-architect   sqf-developer   sqf-locality
   (run_sqflint)              reviewer               (diseño)      (por módulo)      auditor
        │                         │                    │               │               │
        └────────────┬────────────┘                    └───────────────┼───────────────┘
                     │                                                 │
                     ▼                                                 ▼
        ┌─────────────────────────┐                    ┌───────────────────────────────┐
        │   Ciclo de Corrección   │                    │   Oleada de Revisión + Gate   │
        │   (Máximo 3 pasadas)    │                    │  (Locality + Perf + Syntax)   │
        └────────────┬────────────┘                    └───────────────┬───────────────┘
                     │                                                 │
                     └────────────────────────┬────────────────────────┘
                                              ▼
                                 Puerta de Calidad Final
                             (Informe estructurado PASA / NO)
```

---

## 🤖 El Equipo de Subagentes (11 Especialistas)

| Agente | Rol | Responsabilidad | Tier |
|---|---|---|---|
| `sqf-architect` | Arquitectura | Contrato de interfaces públicas, mapa de máquinas (servidor/cliente/HC) y configuración de `CfgRemoteExec`. | `pro` |
| `sqf-developer` | Desarrollador | Implementación estricta de módulos SQF según el contrato, con archivos disjuntos. | `pro` |
| `sqf-locality-auditor` | Red y Locality | Invariantes de servidor dedicado, flags `remoteExec`, persistencia JIP, compatibilidad Headless Client y prevención de softlocks. | `pro` |
| `sqf-innovator` | Innovación | Propone mecánicas viables aplicando filtros de ancho de banda, presupuesto por frame y persistencia. | `pro` |
| `sqf-static-analyzer` | Análisis Estático | Ejecución determinista de `sqflint` vía envoltorio normalizador. | `flash` |
| `sqf-best-practices-reviewer` | Buenas Prácticas | Evaluación perezosa, scope local (`private`), nomenclatura y micro-optimizaciones. | `flash` |
| `sqf-performance-auditor` | Rendimiento | Carga del scheduler, optimización de bucles por frame (PFH vs EachFrame), escaneos globales y plan de medición. | `flash` |
| `sqf-mission-config-auditor` | Configuración | Extracción y validación de hechos de `description.ext` o `config.cpp`, `CfgPatches` y whitelists. | `flash` |
| `sqf-claim-verifier` | Verificación Wiki *(mantenimiento)* | Auditoría de la capa declarativa del plugin contra la réplica oficial BIKI (`a3ref`) y extracción de SHA en runtime (fuera del flujo de usuario). | `flash` |
| `sqf-test-plan-generator` | Plan de Pruebas | Generación de planes de prueba manuales específicos para servidor dedicado y clientes tardíos (JIP). | `flash` |
| `sqf-doc-writer` | Documentación | Redacción de guías de uso completas del sistema implementado (instalación, API y multijugador). | `flash` |

---

## 🚦 Modos de Operación

El modo de revisión se determina determinísticamente mediante el análisis del inventario de código:

1. **Micro**:
   - **Criterio**: Exactamente 1 archivo `.sqf`, $\le 50$ líneas, sin archivos de ciclo de vida (`init*.sqf`, `description.ext`) ni primitivas de red.
   - **Flujo**: Rápido (1–2 agentes), análisis estático con `sqflint`, verificación de invariantes de servidor dedicado y entrega sin burocracia.
2. **Estándar**:
   - **Criterio**: 2 a 3 archivos, o $> 50$ líneas, o presencia de primitivas de red (`remoteExec`, `publicVariable`).
   - **Flujo**: Auditoría de red, análisis de rendimiento, revisión semántica y plan de pruebas.
3. **Completo**:
   - **Criterio**: $\ge 4$ archivos, $\ge 3$ módulos, JIP, Headless Client, persistencia o encargo explícito de auditoría integral.
   - **Flujo**: Ciclo completo con diseño de interfaces (`sqf-architect`), desarrollo modular en paralelo y suite documental.

---

## 🛠️ Herramientas de Línea de Comandos (CLI)

El plugin incluye utilidades CLI deterministas ejecutables de forma independiente:

### 1. Consulta Determinista de Modo (`--mode-query`)
Calcula el modo de revisión analizando los archivos del proyecto:
```bash
python skills/arma3-sqf-review/scripts/sqf_orchestrator.py --root <raíz_del_proyecto> --mode-query
```

### 2. Análisis Estático con Severidades Normalizadas (`--lint`)
Ejecuta el análisis estático unificado (eleva advertencias de fugas de scope a `BLOQUEANTE`):
```bash
python skills/arma3-sqf-review/scripts/sqf_orchestrator.py --root <raíz_del_proyecto> --lint
```
*(o sobre un archivo específico: `python skills/arma3-sqf-review/scripts/sqf_orchestrator.py <archivo.sqf> --lint`)*

### 3. Modo Forzado (`--mode`)
Permite fijar un modo explícito desactivando el re-escalado automático:
```bash
python skills/arma3-sqf-review/scripts/sqf_orchestrator.py --root <raíz> --mode Micro --lint
```

### 4. Auditoría Determinista de Configuración y Códigos de Salida
- **`description.ext` / `config.cpp`**: validación integrada en `--lint` para rutas no-ASCII, existencia de recursos (respetando rutas virtuales de mods y `file` relativo en `CfgFunctions`), cabeceras binarias Ogg Vorbis, `db + 0`, `#include` recursivo (con límite de profundidad y protección anti-ciclos), `CfgRemoteExec` (`mode = 2` o `Commands` sin `mode = 1;` explícito, `remoteExec` con o sin corchetes) y lectura robusta UTF-8/UTF-16 BOM/Windows-1252.
- **Códigos de salida deterministas**:
  - `sqf_orchestrator.py`: `0` (`PASA` / análisis ejecutado sin `NO_VERIFICADO`), `1` (`FALLIDO` / error de ruta o estado corrupto), `10` (`NO_VERIFICADO`), `20` (`EN_PROGRESO` con bloqueantes pendientes e iteraciones restantes).
  - `run_sqflint.py`: `0` (sin errores), `1` (errores sintácticos o del analizador), `2` (argumentos o ruta inválida), `3` (`SQFLINT_NO_DISPONIBLE`), `4` (inventario vacío sin archivos `.sqf`).

---

## 📦 Instalación y Requisitos

### Requisitos Previos
- **Python**: 3.11 o superior.
- **Antigravity** o **Gemini CLI**.
- *(Opcional pero muy recomendado)* **`sqflint`**: Linter nativo de SQF en Python. Puede instalarse como extra del paquete mediante `pip install .[linter]` (o directamente con `pip install "sqflint>=0.3.2"`).

### Instalación en Antigravity
Clona o copia el repositorio dentro del directorio de plugins de Antigravity:

```bash
git clone https://github.com/TouristicAsp44/Arma3-SQF-review.git ~/.gemini/config/plugins/arma3-sqf-review
```

### Configuración de la Réplica Offline BIKI (Opcional)
Para validar comandos y funciones offline con exactitud criptográfica, el plugin soporta tanto los datos JSON de un catálogo `a3ref` como un índice compilado **SQLite/FTS5** de consulta rápida:

```bash
# Variables de entorno opcionales para localizar la réplica offline:
export SQF_WIKI_DB_PATH="<ruta/hacia/arma3_wiki.db>"      # Índice SQLite/FTS5 (prioritario)
export SQF_WIKI_DATA_PATH="<ruta/hacia/a3ref/data>"       # Directorio JSON de a3ref
export A3REF_WIKI_PATH="<ruta/hacia/a3ref/data>"          # Alias compatible con sincronización
export A3REF_DATA_DIR="<ruta/hacia/a3ref/data>"           # Alias retrocompatible
export SQF_WIKI_DATA_DIR="<ruta/hacia/a3ref/data>"        # Alias retrocompatible
```

Para construir el índice SQLite/FTS5 a partir de los JSON de `a3ref` (sin dependencias externas, solo `stdlib`):
```bash
python skills/arma3-sqf-review/scripts/wiki_db_builder.py build --data <ruta/hacia/a3ref/data> --out <ruta/hacia/arma3_wiki.db>
```

*Si la réplica SQLite/JSON no está presente en ninguna ruta configurada ni descubierta automáticamente, `sqf_wiki_reader.py` entra en modo degradado explícito **`SIN_REPLICA`** con fallback controlado a [`skills/arma3-sqf-review/references/wiki-cache.md`](skills/arma3-sqf-review/references/wiki-cache.md), marcando como `NO VERIFICADO` cualquier comando fuera de la caché con honestidad técnica.*

---

## 🧪 Arnés de Pruebas

El repositorio cuenta con **146 pruebas automatizadas** (unitarias, de integración, gates estructurales y 13 escenarios golden P0 en `evals/goldens/`) cubriendo los **6 módulos productivos** (`sqf_models`, `sqf_orchestrator`, `sqf_wiki_reader`, `sync_wiki_cache`, `run_sqflint`, `wiki_db_builder`):

```bash
python -m pytest tests/ -v
ruff check .
mypy skills/arma3-sqf-review/scripts
```

Consulta el historial detallado en [CHANGELOG.md](CHANGELOG.md) y los artefactos publicados en [GitHub Releases](https://github.com/TouristicAsp44/Arma3-SQF-review/releases).

---

## 📄 Autor y Licencia

Desarrollado y mantenido por **TouristicAsp44** ([@TouristicAsp44](https://github.com/TouristicAsp44)).

Este proyecto está distribuido bajo los términos de la Licencia **MIT**. Consulta el archivo [LICENSE](LICENSE) para más detalles.
