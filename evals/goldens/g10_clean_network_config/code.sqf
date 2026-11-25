params [
    ["_target", objNull, [objNull]],
    ["_message", "", [""]]
];

if (isNull _target) exitWith { false };

private _ownerId = owner _target;
[_message] remoteExec ["TAG_fnc_safeNotify", _ownerId];

true
