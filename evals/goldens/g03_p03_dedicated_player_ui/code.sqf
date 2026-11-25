params [["_msg", "", [""]]];

// Uso de player en servidor dedicado y UI mezclada tras if (hasInterface)
if (isDedicated) then {
    private _pos = getPosATL player;
    diag_log format ["Server player pos: %1", _pos];
};

if (hasInterface) then {
    hint _msg;
    titleText [_msg, "PLAIN"];
};
