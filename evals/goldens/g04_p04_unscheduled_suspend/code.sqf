// Event Handler de motor se ejecuta en entorno unscheduled (canSuspend == false)
addMissionEventHandler ["EntityKilled", {
    params ["_unit"];
    sleep 2;
    waitUntil { isNull _unit };
}];
