params [["_unit", objNull, [objNull]]];

// Perfil del proyecto: CBA: no | ACE3: no (dependencias silenciosas no declaradas)
private _pfhId = [{
    params ["_args"];
    _args params ["_target"];
    if (!alive _target) exitWith {};
}, 1, [_unit]] call CBA_fnc_addPerFrameHandler;

[_unit, 0.5, "body", "bullet"] call ace_medical_fnc_addDamageToUnit;

_pfhId
