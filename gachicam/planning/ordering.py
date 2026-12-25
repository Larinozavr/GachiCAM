"""Stable, machine-neutral operation scheduling for the operator's queue.

The grouping only changes the *order* of operations, never the geometry,
cutting parameters, tool choice, or an operation's internal Z-pass order.
"""
from __future__ import annotations

from collections import OrderedDict
from typing import Iterable

from gachicam.domain.model import ContourMill, Operation, VerticalDrill


def operation_group_key(op: Operation) -> tuple:
    """Conservatively identify operations suitable for one tool/mode group.

    Through and blind drill bits may have the SAME diameter but be DIFFERENT
    physical tools. Therefore mode MUST be part of the drill key. The
    plunge strategy is kept too, since it can impose a different cycle.
    Every W1/W5 mill with the same nominal diameter uses the same resolved
    physical end mill for one Job's material; cutting side / Z do not alter
    physical tool identity.
    """
    if isinstance(op, VerticalDrill):
        return ("DRILL", round(op.diameter, 5), op.mode.value,
                op.plunge_mode.value if op.plunge_mode else "AUTO",
                round(float(op.depth), 5) if op.depth is not None else None)
    if isinstance(op, ContourMill):
        return ("MILL", round(op.diameter, 5))
    # Future operation types: never coalesce unfamiliar processing operations.
    return (type(op).__name__, id(op))


def group_by_tool(operations: Iterable[Operation]) -> tuple[Operation, ...]:
    """Group by operation/tool requirement, preserving each group's DXF order.

    Groups themselves follow FIRST APPEARANCE order (not numeric diameter),
    so grouping is predictable and doesn't silently pick a new starting tool.
    """
    groups: OrderedDict[tuple, list[Operation]] = OrderedDict()
    for op in operations:
        groups.setdefault(operation_group_key(op), []).append(op)
    return tuple(op for group in groups.values() for op in group)


def operation_groups(operations: Iterable[Operation]) -> OrderedDict[tuple, tuple[Operation, ...]]:
    """All groups in first-appearance order, preserving members' current order.

    This is an editor projection; it does not mutate the actual job.
    """
    groups: OrderedDict[tuple, list[Operation]] = OrderedDict()
    for op in operations:
        groups.setdefault(operation_group_key(op), []).append(op)
    return OrderedDict((key, tuple(group)) for key, group in groups.items())


def reorder_operation_groups(operations: Iterable[Operation], keys: Iterable[tuple]) -> tuple[Operation, ...]:
    """Apply user-defined group order to the execution queue without losing members.

    Group keys must be an exact permutation. Invalid UI updates raise ValueError
    instead of silently losing a potentially dangerous machining operation.
    """
    groups = operation_groups(operations)
    ordered_keys = list(keys)
    if (len(ordered_keys) != len(groups)
            or len(set(ordered_keys)) != len(ordered_keys)
            or set(ordered_keys) != set(groups)):
        raise ValueError("Недопустимый порядок групп: дублирующиеся или потерянные группы")
    return tuple(op for key in ordered_keys for op in groups[key])


def group_switch_count(operations: Iterable[Operation]) -> int:
    """Count transitions in requested operation groups (not machine T calls)."""
    previous = object()
    count = 0
    for op in operations:
        key = operation_group_key(op)
        if key != previous:
            count += 1
            previous = key
    return count
