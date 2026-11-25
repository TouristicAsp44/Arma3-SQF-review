params [["_unit", objNull, [objNull]]];

// Fuga de scope: variable local asignada sin private ni declarada en params
_leaked = getPosATL _unit;

_leaked
