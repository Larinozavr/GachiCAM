"""Neutral panel and KDT operation model. No CNC-specific tool numbers here."""
from dataclasses import dataclass, field
from typing import Dict, List

TYPES = {1: 'Vertical Hole', 8: 'Back Vertical Hole',
         2: 'Horizontal Hole', 4: 'Arc', 14: 'Back Arc',
         5: 'Circle', 15: 'Back Circle'}

@dataclass
class Panel:
    length: float
    width: float
    thickness: float
    name: str = 'Panel'
    material: str = ''
    quantity: int = 1
    coordinate_system: int = 3
    texture: int = 0
    inch: int = 0
    order_name: str = ''
    def __post_init__(self):
        if not (0 < self.length <= 100000 and 0 < self.width <= 100000 and 0 < self.thickness <= 10000):
            raise ValueError('Invalid panel dimensions')

@dataclass
class Operation:
    type_no: int
    fields: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        if self.type_no not in TYPES:
            raise ValueError(f'Unsupported KDT type: {self.type_no}')

    @property
    def kind(self):
        return TYPES[self.type_no]

@dataclass
class Program:
    panel: Panel
    operations: List[Operation] = field(default_factory=list)
