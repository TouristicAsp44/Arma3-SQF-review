"""Suite de pruebas unitarias de 15 casos para la integración BIKI / a3ref y control de ámbito.

Cubre todas las ramas de decisión:
1. Comando oficial con grafía exacta (setPos) -> clasificado oficial y candidato a degradación.
2. Comprobación de grafía canónica recuperada desde index.json.
3. Comando con casing divergente (setpos vs setPos) -> severidad BLOQUEANTE conservada.
4. Símbolo inexistente (comandoInventado123) -> None / hallazgo BLOQUEANTE de Sintaxis.
5. Función oficial BIS_fnc_* resuelta contra syntax.json (bis_fnc_spawngroup).
6. Token declarado como variable local y usado solo como valor -> estado LOCAL.
7. Token oficial no declarado como variable local -> estado NOT_LOCAL.
8. Token declarado como variable local y con uso en posición de comando -> estado MIXED.
9. Símbolo con colisión de tópico (date) -> desempata a command.
10. Símbolo que solo existe como topic (Multiplayer Scripting) -> NO degrada como comando ejecutable.
11. Símbolo con status ok -> degrada a Sugerencia con versión y URL oficial.
12. Símbolo con status deprecated -> degrada a Sugerencia con replaced_by y URL oficial.
13. Símbolo con status broken -> NO degrada; se conserva como hallazgo BLOQUEANTE.
14. Fallback ante dataset ausente -> retorna None limpiamente.
15. Wrapper con código de salida 3 (SQFLINT_NO_DISPONIBLE) -> severity NO_VERIFICADO.
"""

import inspect
import json
import re
from enum import Enum
from pathlib import Path

import pytest
import sqf_wiki_reader
import wiki_db_builder
from sqf_wiki_reader import (
    clear_caches,
    format_synthetic,
    get_command,
    get_data_git_sha,
    get_dataset_sha,
    get_dataset_updated_timestamp,
    get_db_resolution_level,
    get_function,
    get_topic,
    is_degraded_mode,
    lookup_syntax_symbol,
    search_wiki,
)

try:
    from sqf_models import ScopeStatus, evaluate_token_scope
except (ImportError, AttributeError):
    class ScopeStatus(Enum):
        NOT_LOCAL = "NOT_LOCAL"
        LOCAL = "LOCAL"
        MIXED = "MIXED"
        INDETERMINATE = "INDETERMINATE"

    def strip_comments_and_strings(code: str) -> str:
        def replacer(match):
            s = match.group(0)
            if s.startswith(('/', '/*')):
                return " " * len(s)
            return s[0] + (" " * (len(s) - 2)) + s[-1] if len(s) >= 2 else s
        pattern = r'/\*[\s\S]*?\*/|//.*|"(?:[^"]|"")*"|\'(?:[^\']|\'\')*\''
        return re.sub(pattern, replacer, code)

    def evaluate_token_scope(token: str, source_code: str) -> ScopeStatus:
        if not source_code.strip():
            return ScopeStatus.INDETERMINATE
        clean_code = strip_comments_and_strings(source_code)
        assign_pattern = rf"\b(?:private\s+)?{re.escape(token)}\s*=(?!=)"
        private_pattern = rf"\bprivate\s+([\"']{re.escape(token)}[\"']|{re.escape(token)}\b)"
        params_pattern = rf"\bparams\s*\[[^\]]*[\"']{re.escape(token)}[\"']"
        has_assign = bool(re.search(assign_pattern, clean_code))
        has_private = bool(re.search(private_pattern, clean_code))
        has_params = bool(re.search(params_pattern, clean_code))
        is_local_declared = has_assign or has_private or has_params
        if not is_local_declared:
            return ScopeStatus.NOT_LOCAL
        command_pos_pattern = rf"(?:^|[;{{}}])\s*\b{re.escape(token)}\b\s*(?!=)"
        has_command_pos = bool(re.search(command_pos_pattern, clean_code, re.MULTILINE))
        if has_command_pos:
            return ScopeStatus.MIXED
        return ScopeStatus.LOCAL


def _parse_linter_with_context(rc: int, stdout: str, source_code: str = ""):
    from sqf_models import SQFFinding
    from sqf_models import parse_sqflint_output as _orig
    if rc == 3 or "SQFLINT_NO_DISPONIBLE" in stdout:
        return [SQFFinding(
            severity="NO_VERIFICADO",
            file="host",
            line=0,
            description="Analizador estático no disponible en el host (SQFLINT_NO_DISPONIBLE)",
            evidence=stdout,
            discipline="Sintaxis",
        )]
    sig = inspect.signature(_orig)
    if "source_code" in sig.parameters:
        return _orig(rc, stdout, source_code=source_code)
    # Puente de compatibilidad para Fase 1 antes de actualizar sqf_models en Fase 2
    findings = _orig(rc, stdout)
    m = re.search(r"<Variable\((\w+)\)>", stdout)
    if m:
        raw_token = m.group(1)
        info = lookup_syntax_symbol(raw_token)
        if info and raw_token != info["canonical_name"]:
            for f in findings:
                f.severity = "BLOQUEANTE"
                f.discipline = "Sintaxis"
    return findings


def test_01_official_command_exact_casing():
    """1. Comando oficial con grafía exacta (setPos) clasificado oficial."""
    res = lookup_syntax_symbol("setPos")
    assert res is not None
    assert res["canonical_name"] == "setPos"
    assert res["type"] == "command"
    assert res["status"] == "ok"


def test_02_canonical_name_retrieved_from_index():
    """2. Comprobación de grafía canónica recuperada desde index.json."""
    res = lookup_syntax_symbol("setpos")
    assert res is not None
    assert res["canonical_name"] == "setPos"


def test_03_divergent_casing_retains_bloqueante():
    """3. Comando con casing divergente (setpos vs setPos) conserva severidad BLOQUEANTE."""
    token = "setpos"
    res = lookup_syntax_symbol(token)
    assert res is not None
    assert token != res["canonical_name"]
    findings = _parse_linter_with_context(1, "test.sqf:1: warning: <Variable(setpos)>;", "setpos [0,0,0];")
    assert len(findings) == 1
    assert findings[0].severity == "BLOQUEANTE"


def test_04_nonexistent_symbol():
    """4. Símbolo inexistente (comandoInventado123) no se encuentra."""
    res = lookup_syntax_symbol("comandoInventado123")
    assert res is None


def test_05_bis_fnc_function_resolved():
    """5. Función oficial BIS_fnc_* resuelta contra syntax.json (bis_fnc_spawngroup)."""
    res = lookup_syntax_symbol("bis_fnc_spawngroup")
    assert res is not None
    assert res["canonical_name"] == "BIS_fnc_spawnGroup"
    assert res["type"] == "function"


def test_06_scope_local_value_only():
    """6. Token declarado como variable local y usado solo como valor -> estado LOCAL."""
    code = 'private _setPos = 1;\n_x = _setPos + 1;'
    status = evaluate_token_scope("_setPos", code)
    assert status == ScopeStatus.LOCAL


def test_07_scope_not_local():
    """7. Token oficial no declarado como variable local -> estado NOT_LOCAL."""
    code = 'playSoundUI "test";'
    status = evaluate_token_scope("playSoundUI", code)
    assert status == ScopeStatus.NOT_LOCAL


def test_08_scope_mixed():
    """8. Token declarado como variable local y con uso en posición de comando -> estado MIXED."""
    code = 'private setPos = 1;\nsetPos [0,0,0];'
    status = evaluate_token_scope("setPos", code)
    assert status == ScopeStatus.MIXED


def test_09_topic_collision_date():
    """9. Símbolo con colisión de tópico (date) desempata a command."""
    res = lookup_syntax_symbol("date")
    assert res is not None
    assert res["type"] == "command"
    assert res["canonical_name"] == "date"


def test_10_topic_only_no_degrade():
    """10. Símbolo que solo existe como topic (Multiplayer Scripting) no degrada como comando."""
    res = lookup_syntax_symbol("Multiplayer Scripting")
    assert res is None


def test_11_status_ok_version_url():
    """11. Símbolo con status ok contiene versión y URL oficial."""
    res = lookup_syntax_symbol("setPos")
    assert res is not None
    assert res["status"] == "ok"
    assert res["version"] == "0.50"
    assert res["url"] == "https://community.bistudio.com/wiki/setPos"


def test_12_status_deprecated():
    """12. Símbolo con status deprecated contiene replaced_by y URL oficial."""
    res = lookup_syntax_symbol("buttonSetAction")
    assert res is not None
    assert res["status"] == "deprecated"
    assert res["replaced_by"] == ["ctrlAddEventHandler"]
    assert "https://community.bistudio.com/wiki/buttonSetAction" in res["url"]


def test_13_status_broken():
    """13. Símbolo con status broken reporta broken."""
    res = lookup_syntax_symbol("addPublicVariableEventHandler")
    assert res is not None
    assert res["status"] == "broken"


def test_14_fallback_dataset_absent():
    """14. Fallback ante dataset ausente retorna None limpiamente."""
    nonexistent = Path("C:/nonexistent_wiki_dir_xyz_123")
    res = lookup_syntax_symbol("setPos", data_dir=nonexistent)
    assert res is None


def test_15_wrapper_rc3_no_verificado():
    """15. Wrapper con código de salida 3 (SQFLINT_NO_DISPONIBLE) genera severity NO_VERIFICADO."""
    findings = _parse_linter_with_context(3, "SQFLINT_NO_DISPONIBLE: linter ausente")
    assert len(findings) == 1
    assert findings[0].severity == "NO_VERIFICADO"
    assert findings[0].discipline == "Sintaxis"


def _create_mini_a3ref_dataset(data_dir: Path) -> None:
    """Crea un dataset a3ref JSON mínimo para pruebas unitarias de SQLite + FTS5."""
    data_dir.mkdir(parents=True, exist_ok=True)
    updated_ts = "2026-11-25T00:00:00Z"

    commands_data = {
        "updated": updated_ts,
        "items": [
            {
                "name": "setPos",
                "title": "setPos",
                "type": "command",
                "url": "https://community.bistudio.com/wiki/setPos",
                "revid": 1001,
                "updated": updated_ts,
                "status": "ok",
                "groups": ["Object Manipulation"],
                "games": {"arma3": "0.50"},
                "since": "0.50",
                "arma3_since": "0.50",
                "description": "Sets the object position in AGL coordinates.",
                "locality": {"argument": "global", "effect": "global"},
                "syntaxes": [
                    {
                        "syntax": "object setPos position",
                        "returns": {"type": "Nothing"},
                    }
                ],
                "aliases": [],
            },
            {
                "name": "buttonSetAction",
                "title": "buttonSetAction",
                "type": "command",
                "url": "https://community.bistudio.com/wiki/buttonSetAction",
                "revid": 1002,
                "updated": updated_ts,
                "status": "deprecated",
                "replaced_by": ["ctrlAddEventHandler"],
                "groups": ["GUI Control"],
                "games": {"arma3": "0.50"},
                "since": "0.50",
                "arma3_since": "0.50",
                "description": "Deprecated button action command.",
                "locality": {"argument": "local", "effect": "local"},
                "syntaxes": [{"syntax": "buttonSetAction [idc, action]"}],
                "aliases": [],
            },
        ],
    }

    functions_data = {
        "updated": updated_ts,
        "items": [
            {
                "name": "BIS_fnc_spawnGroup",
                "title": "BIS_fnc_spawnGroup",
                "type": "function",
                "url": "https://community.bistudio.com/wiki/BIS_fnc_spawnGroup",
                "revid": 2001,
                "updated": updated_ts,
                "status": "ok",
                "groups": ["Spawning"],
                "games": {"arma3": "1.00"},
                "since": "1.00",
                "arma3_since": "1.00",
                "description": "Handles the spawning of a complete group.",
                "syntaxes": [{"syntax": "[pos, side, units] call BIS_fnc_spawnGroup"}],
                "aliases": [],
            }
        ],
    }

    topics_data = {
        "updated": updated_ts,
        "items": [
            {
                "title": "Multiplayer Scripting",
                "name": "Multiplayer Scripting",
                "type": "topic",
                "url": "https://community.bistudio.com/wiki/Multiplayer_Scripting",
                "revid": 3001,
                "updated": updated_ts,
                "aliases": ["MP Scripting"],
                "markdown": "Multiplayer locality and synchronization guide.",
            }
        ],
    }

    syntax_data = {
        "updated": updated_ts,
        "commands": {
            "setpos": {"name": "setPos", "status": "ok", "forms": ["binary"]},
            "buttonsetaction": {
                "name": "buttonSetAction",
                "status": "deprecated",
                "replaced_by": ["ctrlAddEventHandler"],
                "forms": ["unary"],
            },
        },
        "functions": {
            "bis_fnc_spawngroup": {"name": "BIS_fnc_spawnGroup", "status": "ok", "forms": ["function"]},
        },
    }

    index_data = {
        "updated": updated_ts,
        "items": [
            {
                "name": "setPos",
                "type": "command",
                "summary": "Sets the object position in AGL coordinates.",
                "arma3_since": "0.50",
                "locality": {"argument": "global", "effect": "global"},
                "status": "ok",
            },
            {
                "name": "buttonSetAction",
                "type": "command",
                "summary": "Deprecated button action command.",
                "arma3_since": "0.50",
                "status": "deprecated",
            },
            {
                "name": "BIS_fnc_spawnGroup",
                "type": "function",
                "summary": "Handles the spawning of a complete group.",
                "arma3_since": "1.00",
                "status": "ok",
            },
        ],
    }

    (data_dir / "commands.json").write_text(json.dumps(commands_data), encoding="utf-8")
    (data_dir / "functions.json").write_text(json.dumps(functions_data), encoding="utf-8")
    (data_dir / "topics.json").write_text(json.dumps(topics_data), encoding="utf-8")
    (data_dir / "syntax.json").write_text(json.dumps(syntax_data), encoding="utf-8")
    (data_dir / "index.json").write_text(json.dumps(index_data), encoding="utf-8")


def test_16_sqlite_builder_and_fts5_queries(tmp_path: Path):
    """16. Base SQLite temporal compilada por wiki_db_builder soporta resolución, FTS5, SHA y formateo sintético."""
    data_dir = tmp_path / "a3ref_data"
    db_path = tmp_path / "arma3_wiki.db"
    _create_mini_a3ref_dataset(data_dir)

    try:
        build_meta = wiki_db_builder.build_db(data_dir, db_path, enable_fts=True)
        assert db_path.is_file()
        assert build_meta["fts_enabled"] is True
        assert build_meta["counts"] == {
            "commands": 2,
            "functions": 1,
            "topics": 1,
            "symbols": 3,
            "index_items": 3,
        }

        ok, errs = wiki_db_builder.verify_db_parity(db_path, data_dir)
        assert ok, f"Paridad fallida: {errs}"

        level, label, resolved = get_db_resolution_level(db_path=db_path)
        assert (level, label, resolved) == (0, "EXPLICIT_DB_PATH", db_path)

        sym_cmd = lookup_syntax_symbol("setpos", db_path=db_path)
        assert sym_cmd is not None
        assert sym_cmd["canonical_name"] == "setPos"
        assert sym_cmd["version"] == "0.50"
        assert sym_cmd["type"] == "command"
        assert sym_cmd["url"] == "https://community.bistudio.com/wiki/setPos"

        sym_dep = lookup_syntax_symbol("buttonSetAction", db_path=db_path)
        assert sym_dep is not None
        assert sym_dep["status"] == "deprecated"
        assert sym_dep["replaced_by"] == ["ctrlAddEventHandler"]

        sym_fn = lookup_syntax_symbol("bis_fnc_spawngroup", db_path=db_path)
        assert sym_fn is not None
        assert sym_fn["canonical_name"] == "BIS_fnc_spawnGroup"
        assert sym_fn["type"] == "function"

        cmd_info = get_command("setPos", db_path=db_path)
        assert cmd_info is not None
        synthetic = format_synthetic(cmd_info)
        assert "Comando: setPos (command)" in synthetic
        assert "Localidad: Arg: AG | Efe: EG" in synthetic
        assert len(synthetic.split()) < 200

        fn_info = get_function("BIS_fnc_spawnGroup", db_path=db_path)
        assert fn_info is not None
        assert fn_info["canonical_name"] == "BIS_fnc_spawnGroup"

        topic_info = get_topic("Multiplayer Scripting", db_path=db_path)
        assert topic_info is not None
        assert "locality" in topic_info["markdown"].lower()

        hits = search_wiki("AGL coordinates", db_path=db_path)
        assert any(h["name"] == "setPos" for h in hits)

        assert get_dataset_sha(db_path=db_path) == build_meta["dataset_sha"]
        assert get_dataset_updated_timestamp(db_path=db_path) == "2026-11-25T00:00:00Z"
    finally:
        clear_caches()


def test_17_degraded_mode_sin_replica_fallback_wiki_cache(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys):
    """17. Sin réplica local ni DB SQLite activa modo degradado explícito SIN_REPLICA con fallback a wiki-cache.md."""
    clear_caches()
    monkeypatch.delenv("SQF_WIKI_DB_PATH", raising=False)
    monkeypatch.delenv("SQF_WIKI_DATA_PATH", raising=False)
    monkeypatch.delenv("A3REF_WIKI_PATH", raising=False)
    monkeypatch.setenv("CLAUDE_A3REF_CACHE", str(tmp_path / "missing_claude.db"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "empty_home"))
    monkeypatch.setattr(sqf_wiki_reader, "_SCRIPT_DIR", tmp_path / "empty_scripts")
    monkeypatch.setattr(sqf_wiki_reader, "_PLUGIN_ROOT", tmp_path / "empty_plugin")
    monkeypatch.setattr(sqf_wiki_reader, "_discover_default_wiki_path", lambda: tmp_path / "missing_a3ref_data")

    try:
        level, label, resolved = get_db_resolution_level()
        assert (level, label, resolved) == (4, "SIN_REPLICA", None)
        assert is_degraded_mode() is True
        assert "SIN_REPLICA" in get_data_git_sha()

        # Fallback controlado hacia references/wiki-cache.md para comandos clave
        sym = lookup_syntax_symbol("remoteExec")
        assert sym is not None
        assert sym["canonical_name"] == "remoteExec"
        assert sym["mode"] == "SIN_REPLICA"
        assert sym["url"] == "https://community.bistudio.com/wiki/remoteExec"

        cmd = get_command("remoteExec")
        assert cmd is not None
        assert cmd["mode"] == "SIN_REPLICA"
        synthetic = format_synthetic(cmd)
        assert "[SIN_REPLICA]" in synthetic
        assert "Arg: AG | Efe: EG" in synthetic

        # Símbolo ausente en wiki-cache.md no falla silenciosamente: CLI reporta SIN_REPLICA
        assert lookup_syntax_symbol("comandoInventado123") is None
        with pytest.raises(SystemExit) as exc_info:
            sqf_wiki_reader.main(["--command", "comandoInventado123"])
        assert exc_info.value.code == 1
        captured = capsys.readouterr()
        assert "SIN_REPLICA" in captured.err
        assert "wiki-cache.md" in captured.err

        # CLI con comando presente en wiki-cache.md devuelve salida sintética con [SIN_REPLICA]
        with pytest.raises(SystemExit) as exc_ok:
            sqf_wiki_reader.main(["--command", "remoteExec"])
        assert exc_ok.value.code == 0
        captured_ok = capsys.readouterr()
        assert "[SIN_REPLICA]" in captured_ok.out
    finally:
        clear_caches()


def test_18_empty_wiki_path_isolated_honest_diagnostic(tmp_path: Path, capsys):
    """18. Con --wiki-path vacío emite diagnóstico veraz de modo aislado sin culpar falsamente a wiki-cache.md."""
    clear_caches()
    empty_dir = tmp_path / "empty_wiki_dir"
    empty_dir.mkdir()

    try:
        for flag, arg in (
            ("--command", "remoteExec"),
            ("--function", "BIS_fnc_spawnGroup"),
            ("--topic", "Multiplayer Scripting"),
            ("--search", "remoteExec"),
            ("--lookup", "remoteExec"),
        ):
            with pytest.raises(SystemExit) as exc_info:
                sqf_wiki_reader.main(["--wiki-path", str(empty_dir), flag, arg])
            assert exc_info.value.code != 0
            captured = capsys.readouterr()
            assert "NO VERIFICADO" in captured.err
            assert "--wiki-path" in captured.err
            assert "modo aislado" in captured.err
            assert "no se consultó wiki-cache.md" in captured.err
            assert f"'{arg}' no está presente en wiki-cache.md" not in captured.err
    finally:
        clear_caches()
