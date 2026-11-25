// Contrato de interfaz roto: fn espera [_unit, _loadout, _force] pero se invoca con tipos y aridad incompatibles
private _fnApplyLoadout = {
    params [
        ["_unit", objNull, [objNull]],
        ["_loadout", [], [[]]],
        ["_force", false, [false]]
    ];
    if (isNull _unit) exitWith { false };
    _unit setUnitLoadout _loadout;
    _force
};

// Llamada incompatible: pasa cadena en lugar de objeto y omite parámetros obligatorios del contrato
private _ok = ["rifleman_preset"] call _fnApplyLoadout;
_ok
