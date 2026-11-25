params [["_target", objNull, [objNull]], ["_payload", "", [""]]];

// remoteExec hacia función NO declarada en CfgRemoteExec >> Functions (mode = 1)
[_payload] remoteExec ["TAG_fnc_unauthorizedBroadcast", _target];
