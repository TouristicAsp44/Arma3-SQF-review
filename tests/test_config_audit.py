"""Tests unitarios e integración para auditoría determinista de description.ext/config.cpp."""

from __future__ import annotations

from pathlib import Path

import pytest
from sqf_models import audit_config_file, audit_project_configs
from sqf_orchestrator import run_lint

VALID_OGG_VORBIS = b"OggS" + (b"\x00" * 24) + b"\x01vorbis" + (b"\x00" * 29)
INVALID_OGG_MP3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + (b"\x00" * 54)


def test_non_ascii_path_detected_without_duplicate_missing(tmp_path: Path) -> None:
    """Ruta con tilde EXISTENTE en disco emite solo 1 BLOQUEANTE (Regla A), sin duplicar B."""
    ogg_file = tmp_path / "Música" / "Intro" / "tema.ogg"
    ogg_file.parent.mkdir(parents=True)
    ogg_file.write_bytes(VALID_OGG_VORBIS)

    desc = tmp_path / "description.ext"
    desc.write_text(
        'class CfgMusic {\n'
        '    class TAG_Intro {\n'
        '        name = "Intro";\n'
        '        sound[] = {"Música\\Intro\\tema.ogg", 1, 1.0};\n'
        '    };\n'
        '};\n',
        encoding="utf-8",
    )

    findings = audit_config_file(desc, project_root=tmp_path)
    assert len(findings) == 1
    assert findings[0].severity == "BLOQUEANTE"
    assert findings[0].discipline == "Config"
    assert "no-ASCII" in findings[0].description


def test_non_ascii_path_missing_reports_both_a_and_b(tmp_path: Path) -> None:
    """Ruta con tilde INEXISTENTE en disco emite ambos BLOQUEANTE: no-ASCII (A) e inexistente (B)."""
    desc = tmp_path / "description.ext"
    desc.write_text(
        'class CfgMusic {\n'
        '    class TAG_Intro {\n'
        '        name = "Intro";\n'
        '        sound[] = {"Música\\Intro\\falta.ogg", 1, 1.0};\n'
        '    };\n'
        '};\n',
        encoding="utf-8",
    )

    findings = audit_config_file(desc, project_root=tmp_path)
    assert len(findings) == 2
    assert all(f.severity == "BLOQUEANTE" and f.discipline == "Config" for f in findings)
    descs = "\n".join(f.description for f in findings)
    assert "no-ASCII" in descs
    assert "inexistente" in descs


def test_missing_cfgfunctions_dir_and_asset_file_blocked(tmp_path: Path) -> None:
    """Detecta carpetas CfgFunctions, imágenes picture* y recursos faltantes, eximiendo motor."""
    desc = tmp_path / "description.ext"
    desc.write_text(
        'loadScreen = "Imagenes\\missing.paa";\n'
        'overviewPicture = "a3\\ui_f\\data\\logo.paa";\n'
        'picture = "#(argb,8,8,3)color(0,0,0,1)";\n'
        'pictureButton = "Imagenes\\btn.paa";\n'
        'pictureSelect = "Imagenes\\sel.paa";\n'
        'pictureSelectAdd = "Imagenes\\sel_add.paa";\n'
        'pictureShadow = "Imagenes\\shadow.paa";\n'
        'class CfgFunctions {\n'
        '    class TAG {\n'
        '        class Outro {\n'
        '            file = "Scripts\\outro";\n'
        '            class runOutro {};\n'
        '        };\n'
        '    };\n'
        '};\n',
        encoding="utf-8",
    )

    findings = audit_config_file(desc, project_root=tmp_path)
    assert len(findings) == 6
    assert all(f.severity == "BLOQUEANTE" and f.discipline == "Config" for f in findings)
    descs = "\n".join(f.description for f in findings)
    for expected in (
        "Imagenes\\missing.paa",
        "Imagenes\\btn.paa",
        "Imagenes\\sel.paa",
        "Imagenes\\sel_add.paa",
        "Imagenes\\shadow.paa",
        "Scripts\\outro",
    ):
        assert expected in descs


def test_invalid_ogg_header_blocked_and_valid_ogg_clean(tmp_path: Path) -> None:
    """Un .ogg sin cabecera OggS/vorbis produce BLOQUEANTE (Audio); uno válido pasa limpio."""
    music_dir = tmp_path / "Music"
    music_dir.mkdir()
    (music_dir / "bad.ogg").write_bytes(INVALID_OGG_MP3)
    (music_dir / "good.ogg").write_bytes(VALID_OGG_VORBIS)

    desc = tmp_path / "description.ext"
    desc.write_text(
        'class CfgMusic {\n'
        '    class TAG_Bad { sound[] = {"Music\\bad.ogg", 1, 1.0}; };\n'
        '    class TAG_Good { sound[] = {"Music\\good.ogg", 1, 1.0}; };\n'
        '};\n',
        encoding="utf-8",
    )

    findings = audit_config_file(desc, project_root=tmp_path)
    assert len(findings) == 1
    assert findings[0].severity == "BLOQUEANTE"
    assert findings[0].discipline == "Audio"
    assert "bad.ogg" in findings[0].description


def test_db_volume_spaces_suggestion_only(tmp_path: Path) -> None:
    """'db + 0' con espacios produce SUGERENCIA; '1' y 'db+0' producen 0 hallazgos."""
    music_dir = tmp_path / "Music"
    music_dir.mkdir()
    (music_dir / "track.ogg").write_bytes(VALID_OGG_VORBIS)

    desc = tmp_path / "description.ext"
    desc.write_text(
        'class CfgMusic {\n'
        '    class TAG_Spaced { sound[] = {"Music\\track.ogg", db + 0, 1.0}; };\n'
        '    class TAG_Compact { sound[] = {"Music\\track.ogg", db+0, 1.0}; };\n'
        '    class TAG_Float { sound[] = {"Music\\track.ogg", 1, 1.0}; };\n'
        '};\n',
        encoding="utf-8",
    )

    findings = audit_config_file(desc, project_root=tmp_path)
    assert len(findings) == 1
    assert findings[0].severity == "SUGERENCIA"
    assert findings[0].line == 2
    assert findings[0].discipline == "Config"


def test_cfgremoteexec_omitted_commands_conditional_severity(tmp_path: Path) -> None:
    """Regla E: SUGERENCIA sin comandos remotos; BLOQUEANTE si se invoca un comando remoto."""
    # 1. Sin .sqf (no se puede probar ausencia) -> SUGERENCIA
    no_sqf = tmp_path / "no_sqf"
    no_sqf.mkdir()
    desc_no_sqf = no_sqf / "description.ext"
    desc_no_sqf.write_text(
        "class CfgRemoteExec {\n"
        "    class Functions {\n"
        "        mode = 1;\n"
        "        class TAG_fnc_test { allowedTargets = 0; };\n"
        "    };\n"
        "};\n",
        encoding="utf-8",
    )
    f_no_sqf = audit_config_file(desc_no_sqf, project_root=no_sqf)
    assert len(f_no_sqf) == 1
    assert f_no_sqf[0].severity == "SUGERENCIA"
    assert f_no_sqf[0].discipline == "CfgRemoteExec"

    # 2. Solo remoteExecCall a función registrada en Functions -> SUGERENCIA
    fn_only = tmp_path / "fn_only"
    fn_only.mkdir()
    (fn_only / "description.ext").write_text(desc_no_sqf.read_text(encoding="utf-8"), encoding="utf-8")
    (fn_only / "client.sqf").write_text('[] remoteExecCall ["TAG_fnc_test", 2];\n', encoding="utf-8")
    f_fn_only = audit_config_file(fn_only / "description.ext", project_root=fn_only)
    assert len(f_fn_only) == 1
    assert f_fn_only[0].severity == "SUGERENCIA"
    assert f_fn_only[0].discipline == "CfgRemoteExec"

    # 3. Comando remoto invocado (playMusic no está en Functions) -> BLOQUEANTE
    with_cmd = tmp_path / "with_remote_cmd"
    with_cmd.mkdir()
    (with_cmd / "description.ext").write_text(desc_no_sqf.read_text(encoding="utf-8"), encoding="utf-8")
    (with_cmd / "server.sqf").write_text('"TAG_Intro" remoteExec ["playMusic", 0];\n', encoding="utf-8")
    f_with_cmd = audit_config_file(with_cmd / "description.ext", project_root=with_cmd)
    assert len(f_with_cmd) == 1
    assert f_with_cmd[0].severity == "BLOQUEANTE"
    assert f_with_cmd[0].discipline == "CfgRemoteExec"
    assert "playMusic" in f_with_cmd[0].description

    # 4. Con class Commands { mode = 1; } -> 0 hallazgos
    desc_ok = tmp_path / "with_cmd" / "description.ext"
    desc_ok.parent.mkdir()
    desc_ok.write_text(
        "class CfgRemoteExec {\n"
        "    class Functions { mode = 1; };\n"
        "    class Commands { mode = 1; class playMusic { allowedTargets = 0; jip = 0; }; };\n"
        "};\n",
        encoding="utf-8",
    )
    assert audit_config_file(desc_ok, project_root=desc_ok.parent) == []

    # 5. mode = 1 anidado dentro de una subclase no dispara Regla E (L2)
    desc_nested = tmp_path / "nested_mode1" / "description.ext"
    desc_nested.parent.mkdir()
    desc_nested.write_text(
        "class CfgRemoteExec {\n"
        "    class Functions {\n"
        "        class TAG_fnc_inner { mode = 1; allowedTargets = 0; };\n"
        "    };\n"
        "};\n",
        encoding="utf-8",
    )
    assert audit_config_file(desc_nested, project_root=desc_nested.parent) == []


def test_cfgremoteexec_explicit_mode_2_blocked(tmp_path: Path) -> None:
    """Regla F: mode = 2 explícito en Functions o Commands produce BLOQUEANTE (P0 #5)."""
    # 1. Functions mode = 2
    fn2 = tmp_path / "fn2" / "description.ext"
    fn2.parent.mkdir()
    fn2.write_text(
        "class CfgRemoteExec {\n"
        "    class Functions { mode = 2; };\n"
        "    class Commands { mode = 1; };\n"
        "};\n",
        encoding="utf-8",
    )
    f_fn2 = audit_config_file(fn2, project_root=fn2.parent)
    assert len(f_fn2) == 1
    assert f_fn2[0].severity == "BLOQUEANTE"
    assert f_fn2[0].discipline == "CfgRemoteExec"
    assert "Functions" in f_fn2[0].description

    # 2. Commands mode = 2
    cmd2 = tmp_path / "cmd2" / "description.ext"
    cmd2.parent.mkdir()
    cmd2.write_text(
        "class CfgRemoteExec {\n"
        "    class Functions { mode = 1; };\n"
        "    class Commands { mode = 2; };\n"
        "};\n",
        encoding="utf-8",
    )
    f_cmd2 = audit_config_file(cmd2, project_root=cmd2.parent)
    assert len(f_cmd2) == 1
    assert f_cmd2[0].severity == "BLOQUEANTE"
    assert f_cmd2[0].discipline == "CfgRemoteExec"
    assert "Commands" in f_cmd2[0].description

    # 3. Ambos mode = 2 -> 2 BLOQUEANTE
    both2 = tmp_path / "both2" / "description.ext"
    both2.parent.mkdir()
    both2.write_text(
        "class CfgRemoteExec {\n"
        "    class Functions { mode = 2; };\n"
        "    class Commands { mode = 2; };\n"
        "};\n",
        encoding="utf-8",
    )
    f_both2 = audit_config_file(both2, project_root=both2.parent)
    assert len(f_both2) == 2
    assert all(f.severity == "BLOQUEANTE" and f.discipline == "CfgRemoteExec" for f in f_both2)

    # 4. mode = 2 anidado en una subclase o mode ausente -> 0 hallazgos
    nested2 = tmp_path / "nested2" / "description.ext"
    nested2.parent.mkdir()
    nested2.write_text(
        "class CfgRemoteExec {\n"
        "    class Functions { class TAG_fnc_x { mode = 2; }; };\n"
        "    class Commands { mode = 1; };\n"
        "};\n",
        encoding="utf-8",
    )
    assert audit_config_file(nested2, project_root=nested2.parent) == []


def test_addon_config_cpp_resolution_and_degradation(tmp_path: Path) -> None:
    """En config.cpp de addon resuelve contra su propia raíz y degrada a SUGERENCIA / NO_VERIFICADO."""
    # 1. Recurso existente dentro de la raíz del addon -> 0 hallazgos
    addon_dir = tmp_path / "mod_root" / "addons" / "my_addon"
    (addon_dir / "scripts").mkdir(parents=True)
    (addon_dir / "scripts" / "fn_tarea.sqf").write_text("private _ok = true;\n", encoding="utf-8")
    cfg = addon_dir / "config.cpp"
    cfg.write_text(
        'class CfgFunctions {\n'
        '    class TAG {\n'
        '        class Core {\n'
        '            file = "scripts\\fn_tarea.sqf";\n'
        '        };\n'
        '    };\n'
        '};\n',
        encoding="utf-8",
    )
    assert audit_config_file(cfg, project_root=tmp_path / "mod_root") == []

    # 2. Recurso no encontrado en addon sin PBO -> SUGERENCIA (nunca BLOQUEANTE)
    cfg_missing = addon_dir / "config.cpp"
    cfg_missing.write_text(
        'class CfgFunctions {\n'
        '    class TAG {\n'
        '        class Core {\n'
        '            file = "scripts\\no_existe.sqf";\n'
        '        };\n'
        '    };\n'
        '};\n',
        encoding="utf-8",
    )
    f_addon_missing = audit_config_file(cfg_missing, project_root=tmp_path / "mod_root")
    assert len(f_addon_missing) == 1
    assert f_addon_missing[0].severity == "SUGERENCIA"
    assert "no verificable desde la raiz del proyecto" in f_addon_missing[0].description

    # 3. Proyecto empaquetado en PBO -> NO_VERIFICADO (nunca BLOQUEANTE)
    pbo_root = tmp_path / "pbo_mod"
    (pbo_root / "addons").mkdir(parents=True)
    (pbo_root / "addons" / "my_addon.pbo").write_bytes(b"PBO")
    cfg_pbo = pbo_root / "config.cpp"
    cfg_pbo.write_text(
        'loadScreen = "data\\load.paa";\n',
        encoding="utf-8",
    )
    f_pbo = audit_config_file(cfg_pbo, project_root=pbo_root)
    assert len(f_pbo) == 1
    assert f_pbo[0].severity == "NO_VERIFICADO"
    assert "PBO" in f_pbo[0].description


def test_clean_description_ext_zero_findings(tmp_path: Path) -> None:
    """Un proyecto con rutas ASCII, recursos válidos, OGG Vorbis y Commands explícito da 0 hallazgos."""
    (tmp_path / "Music").mkdir()
    (tmp_path / "Music" / "intro.ogg").write_bytes(VALID_OGG_VORBIS)
    (tmp_path / "Imagenes").mkdir()
    (tmp_path / "Imagenes" / "load.paa").write_bytes(b"\x00" * 16)
    (tmp_path / "Scripts" / "barricada").mkdir(parents=True)

    desc = tmp_path / "description.ext"
    desc.write_text(
        'loadScreen = "Imagenes\\load.paa";\n'
        'class CfgFunctions {\n'
        '    class TAG {\n'
        '        class Barricada {\n'
        '            file = "Scripts\\barricada";\n'
        '            class init {};\n'
        '        };\n'
        '    };\n'
        '};\n'
        'class CfgMusic {\n'
        '    tracks[] = {};\n'
        '    class TAG_Intro { sound[] = {"Music\\intro.ogg", 1, 1.0}; };\n'
        '};\n'
        'class CfgRemoteExec {\n'
        '    class Functions { mode = 1; };\n'
        '    class Commands { mode = 1; class playMusic { allowedTargets = 0; jip = 0; }; };\n'
        '};\n',
        encoding="utf-8",
    )

    assert audit_project_configs(tmp_path) == []


def test_run_lint_integration_mixed_and_config_only(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """run_lint audita archivo único, solo-config y mixto preservando siempre Ítem 9."""
    # 1. Archivo único description.ext (no-ASCII ausente = A+B, db+0 = D)
    cfg_only = tmp_path / "single"
    cfg_only.mkdir()
    desc_single = cfg_only / "description.ext"
    desc_single.write_text(
        'class CfgMusic { class T { sound[] = {"Música\\a.ogg", db + 0, 1.0}; }; };\n',
        encoding="utf-8",
    )
    assert run_lint(target=str(desc_single)) == 0
    out_single = capsys.readouterr().out
    assert "[BLOQUEANTE]" in out_single
    assert "[SUGERENCIA]" in out_single
    assert "RESUMEN: bloqueantes=2; sugerencias=1; no_verificado=1" in out_single
    assert "| 9. Verificación de Comandos en Wiki / Biki |" in out_single

    # 2. Directorio solo con description.ext (sin .sqf)
    assert run_lint(target=str(cfg_only)) == 0
    out_dir = capsys.readouterr().out
    assert "RESUMEN: bloqueantes=2; sugerencias=1; no_verificado=1" in out_dir
    assert "| 9. Verificación de Comandos en Wiki / Biki |" in out_dir

    # 3. Directorio mixto (.sqf con comando remoto + description.ext sin Commands)
    mixed = tmp_path / "mixed"
    mixed.mkdir()
    (mixed / "client.sqf").write_text('"TAG_Intro" remoteExec ["playMusic", 0];\n', encoding="utf-8")
    (mixed / "description.ext").write_text(
        'class CfgRemoteExec { class Functions { mode = 1; }; };\n',
        encoding="utf-8",
    )
    rc_mixed = run_lint(target=str(mixed))
    out_mixed = capsys.readouterr().out
    assert rc_mixed == 0
    assert "[BLOQUEANTE]" in out_mixed
    assert "(CfgRemoteExec)" in out_mixed
    assert "bloqueantes=1" in out_mixed
    assert "| 9. Verificación de Comandos en Wiki / Biki |" in out_mixed


def test_recursive_include_and_cycle_guard(tmp_path: Path) -> None:
    """#include resuelve CfgRemoteExec en .hpp anidados y corta ciclos sin RecursionError."""
    cfg_dir = tmp_path / "cfg"
    cfg_dir.mkdir()
    desc = tmp_path / "description.ext"
    remote_hpp = cfg_dir / "remote.hpp"
    desc.write_text('#include "cfg\\remote.hpp"\n', encoding="utf-8")
    remote_hpp.write_text(
        '#include "..\\description.ext"\n'
        "class CfgRemoteExec {\n"
        "    class Functions { mode = 2; };\n"
        "};\n",
        encoding="utf-8",
    )

    findings = audit_config_file(desc, project_root=tmp_path)
    assert any(f.severity == "BLOQUEANTE" and f.discipline == "CfgRemoteExec" for f in findings)


def test_commands_class_missing_mode_and_remote_exec_without_brackets(tmp_path: Path) -> None:
    """Detecta class Commands {} sin mode explícito y remoteExec 'cmd' sin corchetes."""
    (tmp_path / "init.sqf").write_text('"TAG_x" remoteExec "hint";\n', encoding="utf-8")
    desc = tmp_path / "description.ext"
    desc.write_text(
        "class CfgRemoteExec {\n"
        "    class Functions { mode = 1; };\n"
        "    class Commands {};\n"
        "};\n",
        encoding="utf-8",
    )

    findings = audit_config_file(desc, project_root=tmp_path)
    assert any(
        f.severity == "BLOQUEANTE" and f.discipline == "CfgRemoteExec"
        for f in findings
    )


def test_description_ext_utf16_le_bom(tmp_path: Path) -> None:
    """description.ext codificado en UTF-16 LE con BOM se decodifica y audita correctamente."""
    desc = tmp_path / "description.ext"
    content = 'class CfgRemoteExec { class Functions { mode = 2; }; };\n'
    desc.write_bytes(b"\xff\xfe" + content.encode("utf-16-le"))

    findings = audit_config_file(desc, project_root=tmp_path)
    assert any(f.severity == "BLOQUEANTE" and f.discipline == "CfgRemoteExec" for f in findings)


def test_virtual_mod_paths_not_flagged(tmp_path: Path) -> None:
    """Rutas virtuales de mods (\\z\\ace\\, \\x\\cba\\, \\rhsusf\\) no generan falsos positivos."""
    desc = tmp_path / "description.ext"
    desc.write_text(
        'loadScreen = "\\z\\ace\\addons\\ui\\icon.paa";\n'
        'overviewPicture = "\\x\\cba\\addons\\main\\logo.paa";\n'
        'pictureLogo = "\\rhsusf\\addons\\ui\\pic.paa";\n',
        encoding="utf-8",
    )
    assert audit_config_file(desc, project_root=tmp_path) == []


def test_cfgfunctions_nested_relative_file(tmp_path: Path) -> None:
    """CfgFunctions resuelve file en función relativo al file de su categoría padre."""
    fn_dir = tmp_path / "fn"
    fn_dir.mkdir()
    (fn_dir / "custom_init.sqf").write_text("private _ok = true;\n", encoding="utf-8")
    desc = tmp_path / "description.ext"
    desc.write_text(
        "class CfgFunctions {\n"
        "    class TAG {\n"
        "        class Core {\n"
        '            file = "fn";\n'
        '            class Init { file = "custom_init.sqf"; };\n'
        "        };\n"
        "    };\n"
        "};\n",
        encoding="utf-8",
    )
    assert audit_config_file(desc, project_root=tmp_path) == []


def test_unreadable_config_and_ogg_emit_no_verificado(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Archivos de configuración u .ogg ilegibles reportan NO_VERIFICADO en lugar de []."""
    import sqf_models

    desc = tmp_path / "description.ext"
    desc.write_text("class CfgMusic {};\n", encoding="utf-8")

    monkeypatch.setattr(sqf_models, "read_text_robust", lambda _p: ("", "Permission denied"))
    cfg_findings = audit_config_file(desc, project_root=tmp_path)
    assert any(f.severity == "NO_VERIFICADO" for f in cfg_findings)

    monkeypatch.undo()
    music_dir = tmp_path / "Music"
    music_dir.mkdir()
    ogg = music_dir / "track.ogg"
    ogg.write_bytes(b"OggS" + b"\x00" * 40 + b"\x01vorbis")
    desc.write_text(
        'class CfgMusic { class T { sound[] = {"Music\\track.ogg", 1, 1.0}; }; };\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(sqf_models, "_check_ogg_vorbis_header", lambda _p: "unreadable")
    ogg_findings = audit_config_file(desc, project_root=tmp_path)
    assert any(f.severity == "NO_VERIFICADO" and f.discipline == "Audio" for f in ogg_findings)


def test_run_lint_pbo_only_config_exits_10_with_real_reason(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """run_lint sobre config en proyecto empaquetado (PBO) devuelve 10 sin culpar falsamente al linter."""
    (tmp_path / "mission.pbo").write_bytes(b"PBO")
    desc = tmp_path / "description.ext"
    desc.write_text(
        'class CfgMusic { class T { sound[] = {"Music\\missing.ogg", 1, 1.0}; }; };\n',
        encoding="utf-8",
    )
    rc = run_lint(target=str(desc))
    out = capsys.readouterr().out
    assert rc == 10
    assert "NO_VERIFICADO" in out or "NO VERIFICADO" in out
    assert "el linter no está disponible" not in out.lower()
