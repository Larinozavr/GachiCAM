from __future__ import annotations
from collections import defaultdict
from pathlib import Path

from gachicam.domain.model import Job, ContourMill, VerticalDrill, DrillMode, OffsetSide
from gachicam.geometry.primitives import Line, Arc, Point
from gachicam.geometry.offset import build_offset_path, arc_signed_sweep
from gachicam.geometry.transforms import transform_from_profile
from gachicam.planning.profiles import MachineProfile, resolve_mill_tool
from .common import fmt

HEADER=["G90","G40","G80","M709","G53 Z0","M621","G80",""]
FOOTER=["","M502","M621","G53 Z0","G0 X2000.0 Y2500.0","M30","%"]


def _comment(profile: MachineProfile, text: str) -> str:
    """Emit a controller-safe W5 comment.

    IMPORTANT: W5 must use // comments. A semicolon-prefixed comment can
    stop/hang the controller, so the syntax lives in the machine profile and
    is covered by a regression test.
    """
    prefix=str(profile.data.get("comment_prefix", "//"))
    return f"{prefix} {text}"


class _ModalFeed:
    """Track modal CNC feedrate within one milling operation.

    Emit F only when the commanded feed changes. Never suppress the first F
    after a tool change; the previous tool's modal state is not trusted.
    """

    def __init__(self) -> None:
        self.current: int | None = None

    def word(self, feed: int) -> str:
        feed = int(feed)
        if self.current == feed:
            return ""
        self.current = feed
        return f" F{feed}"


def _emit_segment(seg, feed_word: str = "") -> str:
    if isinstance(seg, Line):
        return f"G1 X{fmt(seg.end.x)} Y{fmt(seg.end.y)}{feed_word}"
    sw = arc_signed_sweep(seg)
    r = -seg.radius if abs(sw) > 3.141592653589793 + 1e-8 else seg.radius
    g = "G03" if seg.ccw else "G02"
    return f"{g} X{fmt(seg.end.x)} Y{fmt(seg.end.y)} R{fmt(r)}{feed_word}"


def _wear_comp(profile: MachineProfile, side: OffsetSide, slot: int) -> str:
    mapping=profile.data.get("wear_compensation", {"L":"G42","R":"G41","C":"G40"})
    code=str(mapping.get(side.value,"G40")).upper()
    return f"{code} D{slot}" if code in {"G41","G42"} else "G40"


def _drill_params(job: Job, profile: MachineProfile, drill: VerticalDrill) -> tuple:
    """Return exact physical tool, feeds and canonical cutting Z, or fail closed."""
    diam = round(drill.diameter, 2)
    dt = profile.data.get("drill_tools", {})
    info = dt.get(diam) or dt.get(str(diam)) or dt.get(f"{diam:.1f}")
    if not info:
        raise ValueError(f"W5: нет сверла Ø{diam:g}")
    extra = float(profile.data.get("through_drill_extra", 1.0))
    z = -extra if drill.mode is DrillMode.THROUGH else job.workpiece.thickness - float(drill.depth)
    return (int(info["slot"]), int(info["speed"]), int(info["feed"]),
            float(z), drill.mode.value,
            drill.plunge_mode.value if drill.plunge_mode else "AUTO")


def _emit_drill_run(lines: list[str], job: Job, profile: MachineProfile,
                    xy, drills: list[VerticalDrill]) -> None:
    """Emit consecutive compatible drills under ONE actual tool selection.

    A G81 cycle with multiple XY locations matches the known W5 legacy syntax.
    Differing depths are separate G81/G80 cycles, but the same tool/spindle
    stay active until the contiguous run finishes. Never silently mix
    physical tools, THROUGH/BLIND modes or distinct plunge strategies.
    """
    first = _drill_params(job, profile, drills[0])
    slot, speed, feed, _, mode, plunge = first
    lines += [
        _comment(profile, f"---- Drill T{slot} Ø{drills[0].diameter:g} "
                          f"{mode} / {plunge} / holes={len(drills)} ----"),
        f"T{slot}", f"M13 S{speed}", "G0 Z50", "G80",
    ]
    active_z = None
    for d in drills:
        other_slot, other_speed, other_feed, z, other_mode, other_plunge = _drill_params(job, profile, d)
        if (other_slot, other_speed, other_feed, other_mode, other_plunge) != (slot, speed, feed, mode, plunge):
            raise ValueError("W5: несовместимые сверления внутри одного цикла")
        p = xy.point(Point(d.x, d.y))
        if active_z is None or abs(z - active_z) > 1e-7:
            if active_z is not None:
                lines += ["G80", "G0 Z50"]
            lines.append(f"G81 X{fmt(p.x)} Y{fmt(p.y)} Z{fmt(z)} R20 F{feed}")
            active_z = z
        else:
            lines.append(f"X{fmt(p.x)} Y{fmt(p.y)}")
    lines += ["G80", "G0 Z50", "M15", ""]


def _emit_mill(lines: list[str], job: Job, profile: MachineProfile, xy, op: ContourMill) -> None:
    tool = resolve_mill_tool(profile, job.workpiece.material, op.diameter)
    radius = op.diameter / 2.0
    if op.side is OffsetSide.LEFT:
        offset = radius
    elif op.side is OffsetSide.RIGHT:
        offset = -radius
    else:
        offset = 0.0
    comp = _wear_comp(profile, op.side, int(tool["slot"]))

    # Nominal offset is always built in canonical Gachi coordinates.
    canonical_path = build_offset_path(list(op.geometry), offset, op.closed)
    if not canonical_path:
        raise ValueError(f"W5: после эквидистанты слой {op.layer} не содержит траектории")
    path = xy.segments(canonical_path)
    first = path[0].start
    lines += [
        _comment(profile, f"---- {op.layer} / T{tool['slot']} / XY={profile.data.get('coordinates', {}).get('xy', 'identity')} ----"),
        f"M06 T{tool['slot']}", f"M03 S{tool['speed']}", "G17",
    ]
    modal_feed = _ModalFeed()
    for z in op.passes_z:
        # The first linear plunge and contour travel use distinct feed rates.
        # Only emit a modal F word when the required feed changes.
        lines += [
            "G0 Z50",
            f"G0 X{fmt(first.x)} Y{fmt(first.y)}",
            "G0 Z30",
            f"G1 Z{fmt(z)}{modal_feed.word(int(tool['plunge']))}",
            comp,
        ]
        for seg in path:
            lines.append(_emit_segment(seg, modal_feed.word(int(tool["feed"]))))
        if comp != "G40":
            lines.append("G40")
    lines += ["G0 Z50", "G80", "M05", "M15", ""]


def write_w5(job: Job, profile: MachineProfile, output: str|Path) -> Path:
    lines=list(HEADER)
    xy=transform_from_profile(profile.data, job.workpiece.geometry)

    # Never reorder: only fuse ADJACENT compatible drill operations. The UI
    # controls the execution order, and grouping is an explicit user action.
    i = 0
    while i < len(job.operations):
        op = job.operations[i]
        if isinstance(op, VerticalDrill):
            key = _drill_params(job, profile, op)
            # Z may vary; tools + controller cycle/mode must be identical.
            compatibility = key[:3] + key[4:]
            run = [op]
            j = i + 1
            while j < len(job.operations) and isinstance(job.operations[j], VerticalDrill):
                test = _drill_params(job, profile, job.operations[j])
                if test[:3] + test[4:] != compatibility:
                    break
                run.append(job.operations[j])
                j += 1
            _emit_drill_run(lines, job, profile, xy, run)
            i = j
        elif isinstance(op, ContourMill):
            _emit_mill(lines, job, profile, xy, op)
            i += 1
        else:
            raise ValueError(f"W5: неподдерживаемый тип операции: {type(op).__name__}")

    lines += FOOTER
    out=Path(output); out.write_text("\n".join(lines),encoding="utf-8")
    return out
