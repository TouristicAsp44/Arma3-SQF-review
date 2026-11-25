"""Tests estructurales de la skill, subagentes y contratos SSOT (M7 - CI).

Valida:
- Frontmatter YAML de `SKILL.md` y `agents/*.md`.
- Existencia de los documentos SSOT (`invariants.md`, `rubrica.md`, `report_format.md`, `agents/README.md`).
- Contrato obligatorio `RESUMEN: bloqueantes=N; sugerencias=M; no_verificado=K` en revisores y `sqf-test-plan-generator.md`.
- Presupuesto de tamaño (`SKILL.md <= 100` líneas, `rules/AGENTS.md <= 1434` bytes, `AGENTS.md + SKILL.md <= 7680` bytes).
- Ausencia de `fake_linter.py` dentro de `skills/arma3-sqf-review/scripts/`.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "skills" / "arma3-sqf-review"
SKILL_FILE = SKILL_DIR / "SKILL.md"
AGENTS_DIR = REPO_ROOT / "agents"
REFERENCES_DIR = SKILL_DIR / "references"
SCRIPTS_DIR = SKILL_DIR / "scripts"
RULES_AGENTS_FILE = REPO_ROOT / "rules" / "AGENTS.md"

FRONTMATTER_RE = re.compile(r"^---\r?\n(.*?)\r?\n---", re.DOTALL)
RESUMEN_CONTRACT = "RESUMEN: bloqueantes=N; sugerencias=M; no_verificado=K"

REQUIRED_AGENT_KEYS = (
    "name",
    "description",
    "tools",
    "subagent",
    "mainAgent",
    "model",
    "commandExecutionPolicy",
)

REVIEWER_AND_TEST_PLAN_AGENTS = (
    "sqf-static-analyzer.md",
    "sqf-mission-config-auditor.md",
    "sqf-best-practices-reviewer.md",
    "sqf-locality-auditor.md",
    "sqf-performance-auditor.md",
    "sqf-test-plan-generator.md",
    "sqf-claim-verifier.md",
)

SSOT_DOCUMENTS = (
    SKILL_FILE,
    REFERENCES_DIR / "invariants.md",
    REFERENCES_DIR / "rubrica.md",
    REFERENCES_DIR / "report_format.md",
    AGENTS_DIR / "README.md",
    RULES_AGENTS_FILE,
)

PRODUCTIVE_SCRIPTS = (
    "run_sqflint.py",
    "sqf_models.py",
    "sqf_orchestrator.py",
    "sqf_wiki_reader.py",
    "sync_wiki_cache.py",
    "wiki_db_builder.py",
)

MAX_SKILL_LINES = 100
MAX_AGENTS_RULE_BYTES = 1434
MAX_COMBINED_BYTES = 7680


def _parse_frontmatter(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    match = FRONTMATTER_RE.match(text)
    assert match is not None, f"{path.relative_to(REPO_ROOT).as_posix()} carece de frontmatter YAML válido"

    fields: dict[str, str] = {}
    for line in match.group(1).splitlines():
        key_match = re.match(r"^([A-Za-z0-9_-]+)\s*:\s*(.*)$", line)
        if key_match:
            fields[key_match.group(1)] = key_match.group(2).strip()
    return fields


def test_skill_frontmatter_valid() -> None:
    """`SKILL.md` declara frontmatter YAML con `name: arma3-sqf-review` y `description`."""
    fields = _parse_frontmatter(SKILL_FILE)
    assert fields.get("name") == "arma3-sqf-review", f"name inesperado en SKILL.md: {fields.get('name')!r}"
    assert "description" in fields, "SKILL.md no declara 'description' en frontmatter"


def test_agents_frontmatter_valid() -> None:
    """Cada subagente en `agents/*.md` (excepto `README.md`) declara frontmatter completo y nombre consistente."""
    agent_files = sorted(p for p in AGENTS_DIR.glob("*.md") if p.name != "README.md")
    assert agent_files, "No se encontraron archivos de subagentes en agents/"

    for agent_path in agent_files:
        fields = _parse_frontmatter(agent_path)
        rel = agent_path.relative_to(REPO_ROOT).as_posix()
        missing = [k for k in REQUIRED_AGENT_KEYS if k not in fields]
        assert not missing, f"{rel} omite claves obligatorias de frontmatter: {missing}"
        assert fields["name"] == agent_path.stem, (
            f"{rel} declara name={fields['name']!r}, esperado {agent_path.stem!r}"
        )


def test_ssot_documents_exist() -> None:
    """Todos los documentos SSOT obligatorios existen en disco."""
    missing = [p.relative_to(REPO_ROOT).as_posix() for p in SSOT_DOCUMENTS if not p.is_file()]
    assert not missing, f"Documentos SSOT faltantes: {missing}"


def test_reviewers_and_test_plan_declare_resumen_contract() -> None:
    """Los revisores y `sqf-test-plan-generator.md` declaran el contrato `RESUMEN:`."""
    missing: list[str] = []
    for filename in REVIEWER_AND_TEST_PLAN_AGENTS:
        agent_path = AGENTS_DIR / filename
        assert agent_path.is_file(), f"Subagente faltante: agents/{filename}"
        text = agent_path.read_text(encoding="utf-8")
        if RESUMEN_CONTRACT not in text:
            missing.append(f"agents/{filename}")

    assert not missing, (
        f"Subagentes sin contrato obligatorio {RESUMEN_CONTRACT!r}: {missing}"
    )


def test_prompt_size_budgets() -> None:
    """Se respetan los límites de tamaño de `SKILL.md` y `rules/AGENTS.md`."""
    skill_lines = len(SKILL_FILE.read_text(encoding="utf-8").splitlines())
    skill_bytes = SKILL_FILE.stat().st_size
    agents_rule_bytes = RULES_AGENTS_FILE.stat().st_size
    combined_bytes = skill_bytes + agents_rule_bytes

    assert skill_lines <= MAX_SKILL_LINES, (
        f"SKILL.md supera el límite de {MAX_SKILL_LINES} líneas: {skill_lines}"
    )
    assert agents_rule_bytes <= MAX_AGENTS_RULE_BYTES, (
        f"rules/AGENTS.md supera el límite de {MAX_AGENTS_RULE_BYTES} bytes: {agents_rule_bytes}"
    )
    assert combined_bytes <= MAX_COMBINED_BYTES, (
        f"AGENTS.md + SKILL.md supera el límite de {MAX_COMBINED_BYTES} bytes: {combined_bytes}"
    )


def test_no_fake_linter_in_productive_scripts() -> None:
    """`fake_linter.py` no debe existir en `skills/arma3-sqf-review/scripts/` y los módulos productivos sí."""
    assert not (SCRIPTS_DIR / "fake_linter.py").exists(), (
        "fake_linter.py es un helper de pruebas y no debe residir en skills/arma3-sqf-review/scripts/"
    )
    missing = [name for name in PRODUCTIVE_SCRIPTS if not (SCRIPTS_DIR / name).is_file()]
    assert not missing, f"Scripts productivos faltantes en skills/arma3-sqf-review/scripts/: {missing}"
