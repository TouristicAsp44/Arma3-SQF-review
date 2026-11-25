params [
    ["_basePos", [0, 0, 0], [[]], [3]],
    ["_radius", 100, [0]]
];

private _dx = random [-_radius, 0, _radius];
private _dy = random [-_radius, 0, _radius];

private _targetPos = [
    (_basePos select 0) + _dx,
    (_basePos select 1) + _dy,
    _basePos select 2
];

_targetPos
