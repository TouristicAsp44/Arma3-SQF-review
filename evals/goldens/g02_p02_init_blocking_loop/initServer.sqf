// Bloqueo del hilo principal de initServer.sqf con espera indefinida y bucle sin cadencia
private _ready = false;

waitUntil { missionNamespace getVariable ["TAG_missionReady", false] };

while { !_ready } do {
    private _count = count allUnits;
    if (_count > 100) then {
        _ready = true;
    };
};
