from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from gachicam.geometry.primitives import Segment


class OffsetSide(str, Enum):
    LEFT = "L"
    RIGHT = "R"
    CENTER = "C"


class DrillMode(str, Enum):
    BLIND = "B"
    THROUGH = "T"


class DrillPlungeMode(str, Enum):
    """Human-facing Gachi drilling modes.

    W1 WoodWOP mapping in v0.2:
      SF  -> LS
      SFS -> LSL
      FFF -> SSS
    """
    SF = "SF"
    SFS = "SFS"
    FFF = "FFF"


@dataclass(frozen=True)
class Workpiece:
    material: str
    thickness: float
    geometry: tuple[Segment, ...]
    closed: bool = True


@dataclass(frozen=True)
class ContourMill:
    layer: str
    geometry: tuple[Segment, ...]
    closed: bool
    side: OffsetSide
    diameter: float
    passes_z: tuple[float, ...]


@dataclass(frozen=True)
class VerticalDrill:
    layer: str
    x: float
    y: float
    diameter: float
    mode: DrillMode
    # Blind depth measured from the TOP surface. None for THROUGH.
    depth: float | None = None
    plunge_mode: DrillPlungeMode | None = None


Operation = ContourMill | VerticalDrill


@dataclass(frozen=True)
class Job:
    source: Path
    workpiece: Workpiece
    operations: tuple[Operation, ...]
    diagnostics: tuple[str, ...] = field(default_factory=tuple)
