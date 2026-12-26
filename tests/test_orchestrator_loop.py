import json
from pathlib import Path

import pytest
from sqf_orchestrator import run_orchestrator


def test_mock_agent_never_returns_clean_pass(tmp_path: Path):
    """Demuestra que el modo dry-run devuelve código 10 (NO VERIFICADO), nunca 0."""
    rc = run_orchestrator(
        work_dir=str(tmp_path),
        dry_run=True,
    )
    assert rc == 10


def test_missing_agent_raises(tmp_path: Path):
    """Demuestra que sin agent_func y sin dry-run se lanza ValueError."""
    with pytest.raises(ValueError, match="run_orchestrator exige agent_func"):
        run_orchestrator(
            work_dir=str(tmp_path),
            agent_func=None,
            dry_run=False,
        )


def test_input_file_populates_state(tmp_path: Path):
    """Demuestra que el parámetro input_file carga el código real y se lo entrega al agente en el prompt."""
    input_sqf = tmp_path / "custom_sample.sqf"
    secret_code = "private _token_identificador_12345 = 999;"
    input_sqf.write_text(secret_code, encoding="utf-8")

    captured_prompts = []

    def capturing_agent(prompt: str) -> str:
        captured_prompts.append(prompt)
        return "private _ok = true;"

    rc = run_orchestrator(
        work_dir=str(tmp_path),
        input_file=str(input_sqf),
        agent_func=capturing_agent,
        dry_run=False,
    )
    assert rc in (0, 10)
    assert len(captured_prompts) == 1
    assert secret_code in captured_prompts[0]


def test_t09_abort_writes_failed_state(tmp_path: Path):
    """Demuestra que 3 iteraciones consecutivas con bloqueante escriben estado fallido y retornan código 1."""
    plugin_root = Path(__file__).resolve().parent.parent
    fake_linter = plugin_root / "tests" / "fixtures" / "fake_linter.py"

    def agent_always_errors(prompt: str) -> str:
        # Devuelve código que el fake_linter detecta como SYNTAX_ERROR
        return "SYNTAX_ERROR // invalid sqf code"

    # Iteración 1: falla y guarda estado para iteración 2
    rc1 = run_orchestrator(
        work_dir=str(tmp_path),
        linter_executable=str(fake_linter),
        agent_func=agent_always_errors,
        dry_run=False,
        max_iterations=3,
    )
    assert rc1 == 20

    # Iteración 2: continúa, falla y guarda estado para iteración 3
    rc2 = run_orchestrator(
        work_dir=str(tmp_path),
        linter_executable=str(fake_linter),
        agent_func=agent_always_errors,
        dry_run=False,
        continuar=True,
        max_iterations=3,
    )
    assert rc2 == 20

    # Iteración 3: alcanza límite máximo de 3 iteraciones, escribe estado fallido y retorna código 1
    rc3 = run_orchestrator(
        work_dir=str(tmp_path),
        linter_executable=str(fake_linter),
        agent_func=agent_always_errors,
        dry_run=False,
        continuar=True,
        max_iterations=3,
    )

    assert rc3 == 1
    failed_state_file = tmp_path / "orchestrator_state.fallido.json"
    assert failed_state_file.exists()
    state_data = json.loads(failed_state_file.read_text(encoding="utf-8"))
    assert state_data.get("status") == "FALLIDO"
    assert state_data.get("iteration") == 3


def test_missing_linter_returns_no_verificado(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    """Un linter ausente debe emitir ESTADO: NO VERIFICADO, estado NO_VERIFICADO y rc=10 (nunca EXITOSO/0)."""
    missing_linter = tmp_path / "nonexistent_linter.py"

    rc = run_orchestrator(
        work_dir=str(tmp_path),
        linter_executable=str(missing_linter),
        agent_func=lambda _prompt: "private _ok = true;\n",
        dry_run=False,
    )

    captured = capsys.readouterr().out
    assert rc == 10
    assert "ESTADO: NO VERIFICADO" in captured
    state_file = tmp_path / "orchestrator_state.json"
    assert state_file.exists()
    state_data = json.loads(state_file.read_text(encoding="utf-8"))
    assert state_data.get("status") == "NO_VERIFICADO"
    assert any(f.get("severity") == "NO_VERIFICADO" for f in state_data.get("findings", []))


def test_linter_timeout_returns_no_verificado(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    """Un timeout del linter debe emitir ESTADO: NO VERIFICADO, estado NO_VERIFICADO y rc=10 (nunca EXITOSO/0)."""
    slow_linter = tmp_path / "slow_linter.py"
    slow_linter.write_text("import time\ntime.sleep(5)\n", encoding="utf-8")

    rc = run_orchestrator(
        work_dir=str(tmp_path),
        linter_executable=str(slow_linter),
        agent_func=lambda _prompt: "private _ok = true;\n",
        dry_run=False,
        timeout=1,
    )

    captured = capsys.readouterr().out
    assert rc == 10
    assert "ESTADO: NO VERIFICADO" in captured
    state_file = tmp_path / "orchestrator_state.json"
    assert state_file.exists()
    state_data = json.loads(state_file.read_text(encoding="utf-8"))
    assert state_data.get("status") == "NO_VERIFICADO"
    assert any(f.get("severity") == "NO_VERIFICADO" for f in state_data.get("findings", []))


def test_continuar_delivers_previous_notes_and_archives_uniquely(tmp_path: Path):
    """--continuar lee notas_revision.txt antes de archivarla y los archivos archivados no se sobrescriben."""
    plugin_root = Path(__file__).resolve().parent.parent
    fake_linter = plugin_root / "tests" / "fixtures" / "fake_linter.py"
    prompts: list[str] = []

    def agent(prompt: str) -> str:
        prompts.append(prompt)
        return "SYNTAX_ERROR // still broken"

    rc1 = run_orchestrator(
        work_dir=str(tmp_path),
        linter_executable=str(fake_linter),
        agent_func=agent,
        dry_run=False,
        max_iterations=3,
    )
    assert rc1 == 20
    notes_path = tmp_path / "notas_revision.txt"
    assert notes_path.exists()
    notes_marker = "MARCA_UNICA_NOTA_ITER_1"
    notes_path.write_text(notes_path.read_text(encoding="utf-8") + f"\n{notes_marker}\n", encoding="utf-8")

    rc2 = run_orchestrator(
        work_dir=str(tmp_path),
        linter_executable=str(fake_linter),
        agent_func=agent,
        dry_run=False,
        continuar=True,
        max_iterations=3,
    )
    assert rc2 == 20
    assert notes_marker in prompts[1]

    rc3 = run_orchestrator(
        work_dir=str(tmp_path),
        linter_executable=str(fake_linter),
        agent_func=agent,
        dry_run=False,
        continuar=True,
        max_iterations=3,
    )
    assert rc3 == 1
    archived_dir = tmp_path / "archived_notes"
    archived_files = list(archived_dir.glob("notas_revision_*.txt"))
    assert len(archived_files) == 2


def test_corrupt_or_non_dict_state_json_returns_error(tmp_path: Path):
    """Un estado corrupto o JSON no-objeto debe fallar explícitamente con código 1."""
    state_file = tmp_path / "orchestrator_state.json"
    state_file.write_text("{json invalido", encoding="utf-8")
    rc_bad = run_orchestrator(
        work_dir=str(tmp_path),
        continuar=True,
        agent_func=lambda _p: "private _ok = true;",
    )
    assert rc_bad == 1

    state_file.write_text('["lista", "invalida"]', encoding="utf-8")
    rc_list = run_orchestrator(
        work_dir=str(tmp_path),
        continuar=True,
        agent_func=lambda _p: "private _ok = true;",
    )
    assert rc_list == 1


def test_mode_none_triage_escalates_instead_of_defaulting_to_micro(tmp_path: Path):
    """Con mode=None, el orquestador aplica triage real y escala a Estándar cuando hay señales MP."""
    captured_prompts: list[str] = []
    plugin_root = Path(__file__).resolve().parent.parent
    fake_linter = plugin_root / "tests" / "fixtures" / "fake_linter.py"

    rc = run_orchestrator(
        work_dir=str(tmp_path),
        linter_executable=str(fake_linter),
        input_code='[] remoteExec ["hint", 0];\n',
        mode=None,
        agent_func=lambda p: (captured_prompts.append(p) or "private _ok = true;"),
    )
    assert rc == 0
    assert captured_prompts
    assert "Estándar" in captured_prompts[0]
