import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import run_sqflint
from run_sqflint import main as run_sqflint_main
from run_sqflint import parse_error_line


def test_empty_dir_exits_3(tmp_path: Path):
    """Demuestra que un directorio sin archivos .sqf produce código de salida 3."""
    empty_dir = tmp_path / "empty_folder"
    empty_dir.mkdir()

    # Ejecución vía función main (captura SystemExit 3)
    with pytest.raises(SystemExit) as excinfo:
        run_sqflint_main([str(empty_dir)])
    assert excinfo.value.code == 3

    # Ejecución vía subprocess
    run_sqflint_script = Path(__file__).resolve().parent.parent / "skills" / "arma3-sqf-review" / "scripts" / "run_sqflint.py"
    proc = subprocess.run(
        [sys.executable, str(run_sqflint_script), str(empty_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 3
    assert "NO SE ENCONTRARON ARCHIVOS" in proc.stdout or "Directorio vacío" in proc.stdout


def test_warning_line_is_normalized():
    """Demuestra que la advertencia se normaliza al formato archivo:línea: warning: mensaje."""
    sample_raw_warning = '[42, 1]:warning:Local variable "_temp" is not private'
    normalized = parse_error_line("scripts/test.sqf", sample_raw_warning)
    assert normalized == 'scripts/test.sqf:42: warning: Local variable "_temp" is not private'


def test_sqf_warning_in_process_emits_warning_without_error_or_exit_1(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """Comprueba que SQFWarning en modo in-process emite nivel warning sin error ni exit 1."""
    sqf_file = tmp_path / "sample_warning.sqf"
    sqf_file.write_text("_temp = 1;\n", encoding="utf-8")

    class FakeSQFParserError(Exception):
        pass

    class FakeSQFWarning(Exception):
        def __init__(self, position: tuple[int, int], message: str):
            super().__init__(message)
            self.position = position
            self.message = message

    fake_warning = FakeSQFWarning((1, 2), 'Local variable "_temp" is not private')
    fake_analyzer = SimpleNamespace(
        analyze=lambda _ast: SimpleNamespace(exceptions=[fake_warning])
    )

    monkeypatch.setattr(run_sqflint, "HAS_SQF_ENGINE", True)
    monkeypatch.setattr(run_sqflint, "SQFWarning", FakeSQFWarning)
    monkeypatch.setattr(run_sqflint, "SQFParserError", FakeSQFParserError)
    monkeypatch.setattr(run_sqflint, "sqf_parse", lambda _code: object())
    monkeypatch.setattr(run_sqflint, "sqf_analyzer", fake_analyzer)

    status_tag, file_lines, file_errors, has_error = run_sqflint._lint_single_file(
        str(sqf_file), [sys.executable, "-m", "sqflint"]
    )
    assert status_tag == "OK"
    assert has_error is False
    assert file_lines == [f'{sqf_file}:1: warning: Local variable "_temp" is not private']
    assert file_errors == file_lines
    assert all(": error:" not in line for line in file_lines)

    with pytest.raises(SystemExit) as excinfo:
        run_sqflint_main([str(sqf_file)])
    assert excinfo.value.code == 0

    captured = capsys.readouterr()
    assert "ESTADO: SIN ERRORES" in captured.out
    assert "warning:" in captured.out
    assert ": error:" not in captured.out
    assert "ARCHIVOS_CON_PROBLEMAS=0 DE 1 (advertencias: 1)" in captured.out
