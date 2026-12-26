import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import run_sqflint
from run_sqflint import main as run_sqflint_main
from run_sqflint import parse_error_line


def test_empty_dir_exits_4(tmp_path: Path):
    """Demuestra que un directorio sin archivos .sqf produce código de salida 4 (separado de exit 3)."""
    empty_dir = tmp_path / "empty_folder"
    empty_dir.mkdir()

    # Ejecución vía función main (captura SystemExit 4)
    with pytest.raises(SystemExit) as excinfo:
        run_sqflint_main([str(empty_dir)])
    assert excinfo.value.code == 4

    # Ejecución vía subprocess
    run_sqflint_script = Path(__file__).resolve().parent.parent / "skills" / "arma3-sqf-review" / "scripts" / "run_sqflint.py"
    proc = subprocess.run(
        [sys.executable, str(run_sqflint_script), str(empty_dir)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 4
    assert "NO SE ENCONTRARON ARCHIVOS" in proc.stdout or "Directorio vacío" in proc.stdout


def test_no_args_and_missing_path_exit_2(tmp_path: Path):
    """Argumentos faltantes o ruta inexistente devuelven código de salida 2."""
    with pytest.raises(SystemExit) as exc_empty:
        run_sqflint_main([])
    assert exc_empty.value.code == 2

    missing = tmp_path / "does_not_exist.sqf"
    with pytest.raises(SystemExit) as exc_missing:
        run_sqflint_main([str(missing)])
    assert exc_missing.value.code == 2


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


def test_in_process_non_warning_analyzer_exception_sets_error_and_exit_1(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """Cualquier excepción no-SQFWarning del analizador in-process marca has_error=True y exit 1."""
    sqf_file = tmp_path / "analyzer_err.sqf"
    sqf_file.write_text("private _a = 1;\n", encoding="utf-8")

    class FakeSQFParserError(Exception):
        pass

    class FakeSQFWarning(Exception):
        pass

    class FakeSQFSemanticError(Exception):
        def __init__(self, position: tuple[int, int], message: str):
            super().__init__(message)
            self.position = position
            self.message = message

    fake_analyzer = SimpleNamespace(
        analyze=lambda _ast: SimpleNamespace(exceptions=[FakeSQFSemanticError((1, 1), "Invalid operand")])
    )

    monkeypatch.setattr(run_sqflint, "HAS_SQF_ENGINE", True)
    monkeypatch.setattr(run_sqflint, "SQFWarning", FakeSQFWarning)
    monkeypatch.setattr(run_sqflint, "SQFParserError", FakeSQFParserError)
    monkeypatch.setattr(run_sqflint, "sqf_parse", lambda _code: object())
    monkeypatch.setattr(run_sqflint, "sqf_analyzer", fake_analyzer)

    status_tag, file_lines, _file_errors, has_error = run_sqflint._lint_single_file(
        str(sqf_file), [sys.executable, "-m", "sqflint"]
    )
    assert status_tag == "ERRORES (exit 1)"
    assert has_error is True
    assert any(": error: Invalid operand" in line for line in file_lines)

    with pytest.raises(SystemExit) as excinfo:
        run_sqflint_main([str(sqf_file)])
    assert excinfo.value.code == 1
    assert "ESTADO: ERRORES" in capsys.readouterr().out


def test_per_file_exception_does_not_wipe_other_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
):
    """Una excepción al analizar un archivo no borra los hallazgos de otros archivos."""
    f_bad = tmp_path / "a_boom.sqf"
    f_err = tmp_path / "b_real_err.sqf"
    f_bad.write_text("private _x = 1;\n", encoding="utf-8")
    f_err.write_text("private _y = ;\n", encoding="utf-8")

    class FakeSQFParserError(Exception):
        pass

    class FakeSQFWarning(Exception):
        pass

    def fake_parse(code: str):
        if "_x" in code:
            raise RuntimeError("boom interno")
        raise FakeSQFParserError("error real de sintaxis")

    monkeypatch.setattr(run_sqflint, "HAS_SQF_ENGINE", True)
    monkeypatch.setattr(run_sqflint, "SQFWarning", FakeSQFWarning)
    monkeypatch.setattr(run_sqflint, "SQFParserError", FakeSQFParserError)
    monkeypatch.setattr(run_sqflint, "sqf_parse", fake_parse)
    monkeypatch.setattr(run_sqflint, "sqf_analyzer", SimpleNamespace(analyze=lambda _ast: SimpleNamespace(exceptions=[])))

    with pytest.raises(SystemExit) as excinfo:
        run_sqflint_main([str(tmp_path)])
    assert excinfo.value.code == 1

    out = capsys.readouterr().out
    assert "Excepción al ejecutar sqflint: boom interno" in out
    assert "error real de sintaxis" in out


def test_lint_single_file_utf16_and_windows1252(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    """_lint_single_file decodifica UTF-16 LE BOM y Windows-1252 sin fallar."""
    seen: list[str] = []

    def fake_parse(code: str):
        seen.append(code)
        return object()

    monkeypatch.setattr(run_sqflint, "HAS_SQF_ENGINE", True)
    monkeypatch.setattr(run_sqflint, "SQFWarning", type("FakeW", (Exception,), {}))
    monkeypatch.setattr(run_sqflint, "SQFParserError", type("FakeP", (Exception,), {}))
    monkeypatch.setattr(run_sqflint, "sqf_parse", fake_parse)
    monkeypatch.setattr(run_sqflint, "sqf_analyzer", SimpleNamespace(analyze=lambda _ast: SimpleNamespace(exceptions=[])))

    f_u16 = tmp_path / "u16.sqf"
    f_u16.write_bytes(b"\xff\xfe" + "private _a = 1; // áéíóú\n".encode("utf-16-le"))
    f_cp = tmp_path / "cp1252.sqf"
    f_cp.write_bytes("// Misión ñandú\nprivate _b = 2;\n".encode("windows-1252"))

    for f in (f_u16, f_cp):
        status_tag, _lines, _errs, has_error = run_sqflint._lint_single_file(
            str(f), [sys.executable, "-m", "sqflint"]
        )
        assert status_tag == "OK"
        assert has_error is False

    assert any("áéíóú" in c for c in seen)
    assert any("ñandú" in c for c in seen)
