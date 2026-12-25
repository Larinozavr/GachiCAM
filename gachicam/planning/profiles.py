from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import yaml
from gachicam.library.store import load_library, effective_machine_tools


@dataclass(frozen=True)
class MachineProfile:
    id: str
    data: dict

    @property
    def name(self): return self.data.get("name", self.id)
    @property
    def extension(self): return self.data.get("extension", ".txt")


def load_profiles() -> dict[str, MachineProfile]:
    path = Path(__file__).resolve().parents[1] / "config" / "machines.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))["machines"]
    library = load_library()
    for mid, values in data.items():
        mills, drills = effective_machine_tools(library, mid)
        values['milling_tools'] = mills
        values['drill_tools'] = drills
        # Machine kinematics/controller parameters still come from config.
        # The lead settings are stored for the v0.9 strategy planner,
        # and deliberately NOT applied to v0.8 production output.
    return {k: MachineProfile(k,v) for k,v in data.items()}


def resolve_mill_tool(profile: MachineProfile, material: str, diameter: float) -> dict:
    material = material.upper()
    candidates = []
    for tool in profile.data.get("milling_tools", []):
        if abs(float(tool["diameter"])-diameter) > 1e-6:
            continue
        mats = [str(m).upper() for m in tool.get("materials", ["ANY"])]
        if material in mats:
            candidates.insert(0,tool)
        elif "ANY" in mats:
            candidates.append(tool)
    if not candidates:
        raise ValueError(f"{profile.id}: нет фрезы Ø{diameter:g} для материала {material}")
    return candidates[0]
