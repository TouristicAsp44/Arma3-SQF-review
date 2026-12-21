"""Suite golden determinista SQF para CI (Fase 3 — T3.5 / M7).

Valida de forma 100% determinista y sin dependencia de red externa:
1. Integridad de la suite `evals/goldens/`: cobertura de las 7 categorías
   Bloqueantes P0, `CfgRemoteExec`/`description.ext` y controles limpios.
2. Detección determinista mediante `sqf_models.py` y `sqf_orchestrator.py`:
   - Triage y escalado automático Micro -> Estándar (`--mode-query`).
   - Detección de `description.ext` como archivo de configuración/ciclo de vida.
   - Evaluación de scope en `params`/`private` (`evaluate_token_scope`).
   - Detección de P0 #1 (sintaxis y fugas de scope) vía `run_lint`.
   - Cero falsos positivos en controles limpios.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from sqf_models import (
    ScopeStatus,
    check_escalation_needed_for_files,
    determine_escalation_reason,
    evaluate_token_scope,
)
from sqf_orchestrator import mode_query, run_lint

REPO_ROOT = Path(__file__).resolve().parent.parent
GOLDENS_DIR = REPO_ROOT / "evals" / "goldens"

REPORT_FINDING_RE = re.compile(
    r"^\[(?P<severity>BLOQUEANTE|SUGERENCIA|NO_VERIFICADO)\]\s+"
    r"(?P<file>.+?):(?P<line>\d+)\s+\((?P<discipline>.+?)\):\s*(?P<desc>.*)$",
    re.MULTILINE,
)
RESUMEN_RE = re.compile(
    r"^RESUMEN:\s*bloqueantes=(?P<bloqueantes>\d+);\s*"
    r"sugerencias=(?P<sugerencias>\d+);\s*no_verificado=(?P<no_verificado>\d+)$",
    re.MULTILINE,
)

REQUIRED_EXPECTED_KEYS = {
    "golden_id",
    "descripcion",
    "categoria_principal",
    "determinista",
    "modo_esperado",
    "bloqueantes_esperados",
    "sugerencias_esperadas",
    "archivo_principal",
    "hallazgos",
}


def _load_goldens() -> dict[str, dict[str, Any]]:
    goldens: dict[str, dict[str, Any]] = {}
    if not GOLDENS_DIR.is_dir():
        return goldens
    for entry in sorted(GOLDENS_DIR.iterdir()):
        if not entry.is_dir():
            continue
        expected_file = entry / "expected.json"
        if expected_file.is_file():
            goldens[entry.name] = json.loads(expected_file.read_text(encoding="utf-8"))
    return goldens


ALL_GOLDENS = _load_goldens()
ALL_GOLDEN_IDS = sorted(ALL_GOLDENS.keys())
DETERMINISTIC_P01_IDS = [
    gid
    for gid, data in sorted(ALL_GOLDENS.items())
    if data.get("determinista") and data.get("categoria_principal") == 1
]
DETERMINISTIC_CONFIG_IDS = [
    gid
    for gid, data in sorted(ALL_GOLDENS.items())
    if data.get("determinista")
    and data.get("archivo_principal", "").lower() in {"description.ext", "config.cpp"}
]
CLEAN_CONTROL_IDS = [
    gid
    for gid, data in sorted(ALL_GOLDENS.items())
    if data.get("categoria_principal") == 0 and data.get("bloqueantes_esperados") == 0
]


# ==============================================================================
# 1. Integridad de la suite golden
# ==============================================================================


def test_goldens_directory_structure_and_schema() -> None:
    """Cada golden en evals/goldens/ tiene esquema válido y archivos existentes."""
    assert GOLDENS_DIR.is_dir(), f"Directorio de goldens inexistente: {GOLDENS_DIR}"
    assert ALL_GOLDENS, "La suite evals/goldens/ no contiene casos golden"

    for gid, data in ALL_GOLDENS.items():
        missing = REQUIRED_EXPECTED_KEYS - set(data.keys())
        assert not missing, f"Golden '{gid}' omite claves requeridas: {sorted(missing)}"
        assert data["golden_id"] == gid, f"golden_id '{data['golden_id']}' != directorio '{gid}'"
        assert data["modo_esperado"] in {"Micro", "Estándar", "Completo"}

        gdir = GOLDENS_DIR / gid
        main_file = gdir / data["archivo_principal"]
        assert main_file.is_file(), f"Golden '{gid}' carece de archivo_principal: {main_file}"

        for cfg_name in data.get("archivos_config", []):
            cfg_file = gdir / cfg_name
            assert cfg_file.is_file(), f"Golden '{gid}' carece de archivo de config: {cfg_file}"

        hallazgos = data["hallazgos"]
        assert isinstance(hallazgos, list)
        expected_blockers = sum(1 for h in hallazgos if h.get("severidad") == "BLOQUEANTE")
        expected_suggestions = sum(1 for h in hallazgos if h.get("severidad") == "SUGERENCIA")
        assert expected_blockers == data["bloqueantes_esperados"], (
            f"Golden '{gid}': bloqueantes_esperados={data['bloqueantes_esperados']} != {expected_blockers}"
        )
        assert expected_suggestions == data["sugerencias_esperadas"], (
            f"Golden '{gid}': sugerencias_esperadas={data['sugerencias_esperadas']} != {expected_suggestions}"
        )


def test_all_seven_p0_categories_covered() -> None:
    """La suite golden cubre explícitamente las 7 categorías Bloqueantes P0."""
    covered = {
        data["categoria_principal"]
        for data in ALL_GOLDENS.values()
        if isinstance(data.get("categoria_principal"), int) and data["categoria_principal"] > 0
    }
    expected_p0 = {1, 2, 3, 4, 5, 6, 7}
    missing = expected_p0 - covered
    assert not missing, f"Categorías P0 sin cobertura en evals/goldens/: {sorted(missing)}"


def test_cfgremoteexec_and_description_ext_covered() -> None:
    """Existen goldens dedicados a remoteExec/CfgRemoteExec y description.ext."""
    with_desc = [
        gid for gid in ALL_GOLDEN_IDS if (GOLDENS_DIR / gid / "description.ext").is_file()
    ]
    assert len(with_desc) >= 3, (
        f"Se esperan >=3 goldens con description.ext (whitelist, inseguro, limpio); encontrados: {with_desc}"
    )

    desc_texts = [
        (GOLDENS_DIR / gid / "description.ext").read_text(encoding="utf-8") for gid in with_desc
    ]
    assert any("CfgRemoteExec" in txt and "mode = 1" in txt for txt in desc_texts)
    assert any("CfgRemoteExec" in txt and "mode = 2" in txt for txt in desc_texts)


def test_clean_controls_present() -> None:
    """Existen controles limpios tanto para modo Micro como Estándar."""
    assert len(CLEAN_CONTROL_IDS) >= 2, f"Se requieren >=2 controles limpios; encontrados: {CLEAN_CONTROL_IDS}"
    clean_modes = {ALL_GOLDENS[gid]["modo_esperado"] for gid in CLEAN_CONTROL_IDS}
    assert "Micro" in clean_modes, "Falta al menos un control limpio en modo Micro"
    assert "Estándar" in clean_modes, "Falta al menos un control limpio en modo Estándar"


# ==============================================================================
# 2. Triage determinista: escalado Micro -> Estándar y detección de description.ext
# ==============================================================================


@pytest.mark.parametrize("golden_id", ALL_GOLDEN_IDS)
def test_mode_query_matches_expected_mode_for_every_golden(
    golden_id: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """sqf_orchestrator.mode_query decide el modo esperado en cada caso golden."""
    golden_dir = GOLDENS_DIR / golden_id
    expected_mode = ALL_GOLDENS[golden_id]["modo_esperado"]

    rc = mode_query(root=str(golden_dir))
    out = capsys.readouterr().out

    assert rc == 0, f"mode_query devolvió rc={rc} para {golden_id}:\n{out}"
    assert f"MODO: {expected_mode}" in out, (
        f"Golden '{golden_id}': se esperaba 'MODO: {expected_mode}', obtenido:\n{out}"
    )


def test_description_ext_detection_and_escalation_reason() -> None:
    """description.ext por sí solo y junto a SQF dispara escalado Micro -> Estándar."""
    config_only = GOLDENS_DIR / "g05_p05_remoteexec_whitelist" / "description.ext"
    mode_single = check_escalation_needed_for_files([config_only], current_mode="Micro")
    assert mode_single == "Estándar"
    reason_single = determine_escalation_reason([config_only], mode_single)
    assert "configuración" in reason_single.lower() or "ciclo de vida" in reason_single.lower()

    insecure_only = GOLDENS_DIR / "g05b_p05_cfgremoteexec_insecure" / "description.ext"
    assert check_escalation_needed_for_files([insecure_only], current_mode="Micro") == "Estándar"

    whitelist_dir = GOLDENS_DIR / "g05_p05_remoteexec_whitelist"
    pair = [whitelist_dir / "code.sqf", whitelist_dir / "description.ext"]
    mode_pair = check_escalation_needed_for_files(pair, current_mode="Micro")
    assert mode_pair == "Estándar"
    reason_pair = determine_escalation_reason(pair, mode_pair)
    assert "configuración" in reason_pair.lower() or "ciclo de vida" in reason_pair.lower()


# ==============================================================================
# 3. Scope determinista en params / private (sqf_models.evaluate_token_scope)
# ==============================================================================


def test_evaluate_token_scope_on_clean_goldens() -> None:
    """evaluate_token_scope reconoce variables de params/private y comandos no locales."""
    local_statuses = {ScopeStatus.LOCAL, ScopeStatus.MIXED}

    micro_code = (GOLDENS_DIR / "g08_clean_micro" / "code.sqf").read_text(encoding="utf-8")
    for var in ("_radius", "_dx", "_dy"):
        assert evaluate_token_scope(var, micro_code) == ScopeStatus.LOCAL, (
            f"Se esperaba LOCAL para {var} en g08_clean_micro"
        )
    for var in ("_basePos", "_targetPos"):
        assert evaluate_token_scope(var, micro_code) in local_statuses, (
            f"Se esperaba LOCAL/MIXED para {var} en g08_clean_micro"
        )
    assert evaluate_token_scope("random", micro_code) == ScopeStatus.NOT_LOCAL

    modern_code = (GOLDENS_DIR / "g09_clean_modern_commands" / "code.sqf").read_text(encoding="utf-8")
    for var in ("_units", "_origin", "_maxDistSqr", "_positions"):
        assert evaluate_token_scope(var, modern_code) == ScopeStatus.LOCAL, (
            f"Se esperaba LOCAL para {var} en g09_clean_modern_commands"
        )
    assert evaluate_token_scope("_nearby", modern_code) in local_statuses
    assert evaluate_token_scope("getPosATL", modern_code) == ScopeStatus.NOT_LOCAL
    assert evaluate_token_scope("distanceSqr", modern_code) == ScopeStatus.NOT_LOCAL


def test_evaluate_token_scope_on_interface_contract_golden() -> None:
    """evaluate_token_scope distingue parámetros locales de comandos del motor."""
    code = (GOLDENS_DIR / "g06_p06_broken_interface_params" / "code.sqf").read_text(encoding="utf-8")
    for var in ("_fnApplyLoadout", "_loadout"):
        assert evaluate_token_scope(var, code) == ScopeStatus.LOCAL
    for var in ("_unit", "_force", "_ok"):
        assert evaluate_token_scope(var, code) in {ScopeStatus.LOCAL, ScopeStatus.MIXED}
    assert evaluate_token_scope("setUnitLoadout", code) == ScopeStatus.NOT_LOCAL


# ==============================================================================
# 4. Detección determinista con sqf_orchestrator.run_lint y cero falsos positivos
# ==============================================================================


@pytest.mark.parametrize("golden_id", DETERMINISTIC_P01_IDS)
def test_deterministic_p01_goldens_detected_as_bloqueante(
    golden_id: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """sqf_orchestrator.run_lint detecta P0 #1 (sintaxis/scope) como BLOQUEANTE."""
    data = ALL_GOLDENS[golden_id]
    target = GOLDENS_DIR / golden_id / data["archivo_principal"]

    rc = run_lint(target=str(target))
    out = capsys.readouterr().out

    assert rc == 0, f"run_lint falló (rc={rc}) en {golden_id}; salida:\n{out}"

    findings = [m.groupdict() for m in REPORT_FINDING_RE.finditer(out)]
    blockers = [f for f in findings if f["severity"] == "BLOQUEANTE"]
    assert blockers, f"Se esperaba al menos 1 BLOQUEANTE en {golden_id}, salida:\n{out}"

    resumen = RESUMEN_RE.search(out)
    assert resumen is not None, f"Falta línea RESUMEN en salida de {golden_id}:\n{out}"
    assert int(resumen.group("bloqueantes")) >= data["bloqueantes_esperados"]

    for expected_h in data["hallazgos"]:
        exp_line = expected_h["linea"]
        exp_disc = expected_h["disciplina"].lower()
        matched = any(
            abs(int(f["line"]) - exp_line) <= 2 and exp_disc in f["discipline"].lower()
            for f in blockers
        )
        assert matched, (
            f"Golden '{golden_id}': no se encontró BLOQUEANTE en línea ~{exp_line} "
            f"con disciplina '{expected_h['disciplina']}'. Hallazgos: {blockers}"
        )


@pytest.mark.parametrize("golden_id", CLEAN_CONTROL_IDS)
def test_clean_controls_have_zero_false_positives(
    golden_id: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Los controles limpios producen 0 bloqueantes y 0 sugerencias en run_lint."""
    data = ALL_GOLDENS[golden_id]
    target = GOLDENS_DIR / golden_id / data["archivo_principal"]

    rc = run_lint(target=str(target))
    out = capsys.readouterr().out

    assert rc == 0, f"run_lint devolvió rc={rc} para control limpio {golden_id}:\n{out}"

    findings = [m.groupdict() for m in REPORT_FINDING_RE.finditer(out)]
    blockers = [f for f in findings if f["severity"] == "BLOQUEANTE"]
    suggestions = [f for f in findings if f["severity"] == "SUGERENCIA"]

    assert not blockers, f"Falso positivo BLOQUEANTE en control limpio '{golden_id}': {blockers}"
    assert not suggestions, f"Falso positivo SUGERENCIA en control limpio '{golden_id}': {suggestions}"

    resumen = RESUMEN_RE.search(out)
    assert resumen is not None, f"Falta línea RESUMEN en salida de {golden_id}:\n{out}"
    assert int(resumen.group("bloqueantes")) == 0
    assert int(resumen.group("sugerencias")) == 0


@pytest.mark.parametrize("golden_id", DETERMINISTIC_CONFIG_IDS)
def test_deterministic_config_goldens_detected_as_bloqueante(
    golden_id: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """sqf_orchestrator.run_lint detecta hallazgos deterministas en description.ext/config.cpp."""
    data = ALL_GOLDENS[golden_id]
    target = GOLDENS_DIR / golden_id / data["archivo_principal"]

    rc = run_lint(target=str(target))
    out = capsys.readouterr().out

    assert rc == 0, f"run_lint falló (rc={rc}) en {golden_id}; salida:\n{out}"

    findings = [m.groupdict() for m in REPORT_FINDING_RE.finditer(out)]
    resumen = RESUMEN_RE.search(out)
    assert resumen is not None, f"Falta línea RESUMEN en salida de {golden_id}:\n{out}"
    assert int(resumen.group("bloqueantes")) == data["bloqueantes_esperados"]
    assert int(resumen.group("sugerencias")) == data["sugerencias_esperadas"]
    assert "| 9. Verificación de Comandos en Wiki / Biki |" in out

    for expected_h in data["hallazgos"]:
        exp_sev = expected_h["severidad"]
        exp_line = expected_h["linea"]
        exp_disc = expected_h["disciplina"].lower()
        matched = any(
            f["severity"] == exp_sev
            and abs(int(f["line"]) - exp_line) <= 1
            and exp_disc in f["discipline"].lower()
            for f in findings
        )
        assert matched, (
            f"Golden '{golden_id}': no se encontró {exp_sev} en línea ~{exp_line} "
            f"con disciplina '{expected_h['disciplina']}'. Hallazgos: {findings}"
        )
