params [
    ["_units", [], [[]]],
    ["_origin", [0, 0, 0], [[]], [3]],
    ["_maxDistSqr", 2500, [0]]
];

private _positions = _units apply { getPosATL _x };
private _nearby = _positions select { (_x distanceSqr _origin) <= _maxDistSqr };

_nearby
