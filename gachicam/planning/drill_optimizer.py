"""Deterministic nearest-neighbour route optimization for compatible drill runs.

This is a *planning* transformation. It never changes drilling geometry, depths,
plunge modes, tool assignment, milling geometry, or manually established group
order. Euclidean distances are invariant under the W5 rigid XY rotation.
"""
from __future__ import annotations

from math import hypot, isfinite
from typing import Iterable

from gachicam.domain.model import ContourMill, Operation, VerticalDrill
from gachicam.planning.ordering import group_by_tool, operation_group_key


def nearest_neighbor_drills(
    drills: Iterable[VerticalDrill],
    start: tuple[float, float] = (0.0, 0.0),
) -> tuple[VerticalDrill, ...]:
    """Visit every drill exactly once, greedily choosing the nearest XY point.

    Ties retain original order; no global optimum is claimed. The caller must
    supply a homogeneous drill group (tool + depth + mode + plunge strategy).
    """
    remaining = list(drills)
    if any(not isinstance(d, VerticalDrill) for d in remaining):
        raise TypeError("nearest_neighbor_drills accepts only VerticalDrill")
    if any(operation_group_key(d) != operation_group_key(remaining[0]) for d in remaining[1:]):
        raise ValueError("Нельзя оптимизировать вместе разные группы сверления")
    if not all(isfinite(v) for d in remaining for v in (d.x, d.y)):
        raise ValueError("Некорректные координаты сверления: NaN/inf")
    if not all(isfinite(v) for v in start):
        raise ValueError("Некорректная начальная точка")

    initial = tuple(remaining)
    ordered: list[VerticalDrill] = []
    current = start
    while remaining:
        # `min` is stable on ties, so exact duplicates stay in source order.
        index = min(range(len(remaining)), key=lambda i: (
            (remaining[i].x-current[0])**2 + (remaining[i].y-current[1])**2
        ))
        chosen = remaining.pop(index)
        ordered.append(chosen)
        current = (chosen.x, chosen.y)
    def distance(points: Iterable[VerticalDrill]) -> float:
        position = start
        total = 0.0
        for drill in points:
            total += hypot(drill.x - position[0], drill.y - position[1])
            position = (drill.x, drill.y)
        return total

    # NN is a heuristic, NOT an exact shortest-path solver. Keep the original
    # order if it already has a shorter route from the same starting position.
    # This ensures a click cannot make this drill run's XY travel longer.
    if distance(ordered) > distance(initial) + 1e-9:
        return initial
    return tuple(ordered)


def optimize_drill_runs(
    operations: Iterable[Operation],
    start: tuple[float, float] = (0.0, 0.0),
) -> tuple[Operation, ...]:
    """Optimize only contiguous groups, preserving the operator's group order.

    Each run uses the previous operation's end XY as its starting position.
    Milling and incompatible drilling operations act as *barriers*; this never
    moves drills across those barriers. Unknown future operation types also
    act as barriers and cannot silently be regrouped.
    """
    source = tuple(operations)
    result: list[Operation] = []
    pos = start
    i = 0
    while i < len(source):
        op = source[i]
        if isinstance(op, VerticalDrill):
            key = operation_group_key(op)
            j = i + 1
            while (j < len(source) and isinstance(source[j], VerticalDrill)
                   and operation_group_key(source[j]) == key):
                j += 1
            route = nearest_neighbor_drills(source[i:j], pos)
            result.extend(route)
            if route:
                pos = (route[-1].x, route[-1].y)
            i = j
        else:
            result.append(op)
            if isinstance(op, ContourMill) and op.geometry:
                # Conservative end-position estimate (actual cutter offset can
                # differ; it only seeds the next approximate rapid route).
                end = op.geometry[0].start if op.closed else op.geometry[-1].end
                pos = (end.x, end.y)
            i += 1
    return tuple(result)


def group_and_optimize_drills(operations: Iterable[Operation]) -> tuple[Operation, ...]:
    """One-click grouping, then nearest-neighbour optimization inside runs."""
    return optimize_drill_runs(group_by_tool(operations))


def drill_travel_length(
    operations: Iterable[Operation], start: tuple[float, float] = (0., 0.)
) -> float:
    """Diagnostic straight-line travel between consecutive drill points.

    This is NOT full CNC rapid distance: it excludes clearance moves and
    milling. Useful for before/after comparisons of identical drill groups.
    """
    pos = start
    length = 0.0
    for op in operations:
        if isinstance(op, VerticalDrill):
            length += hypot(op.x-pos[0], op.y-pos[1])
            pos = (op.x, op.y)
        elif isinstance(op, ContourMill) and op.geometry:
            p = op.geometry[0].start if op.closed else op.geometry[-1].end
            pos = (p.x,p.y)
    return length
