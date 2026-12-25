"""Persistent technology library: portable YAML, safe validation and backups.

Physical tools live in tools.yaml. Machining parameters live in presets.yaml.
Machine geometry, coordinate systems and controller quirks stay in machines.yaml.
The shipped defaults are copied to the *user* directory only on first use.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import math
import os
import shutil
import tempfile

import yaml

DEFAULT_DIR = Path(__file__).resolve().parent / "defaults"
FILES = ("tools.yaml", "presets.yaml", "materials.yaml")
MACHINES = ("W1", "W3", "W4", "W5", "W6")
STRATEGIES = ("contour_extension", "side", "vertical")


class LibraryError(ValueError):
    pass


def library_dir() -> Path:
    override = os.environ.get("GACHICAM_LIBRARY_DIR")
    if override:
        return Path(override).expanduser().resolve()
    if os.name == "nt":
        parent = os.environ.get("APPDATA")
        if parent:
            return Path(parent) / "GachiCAM" / "library"
    return Path.home() / ".config" / "GachiCAM" / "library"


@dataclass
class TechnologyLibrary:
    tools: dict
    presets: dict
    directory: Path
    materials: dict

    def copy(self) -> 'TechnologyLibrary':
        return TechnologyLibrary(deepcopy(self.tools), deepcopy(self.presets), self.directory, deepcopy(self.materials))


def _load_yaml(path: Path) -> dict:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise LibraryError(f"Не удалось прочитать {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise LibraryError(f"{path}: ожидался YAML-словарь")
    return data


def _positive(value, context, *, integer=False) -> float | int:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise LibraryError(f"{context}: требуется положительное число") from exc
    if not math.isfinite(number) or number <= 0:
        raise LibraryError(f"{context}: должно быть конечное число > 0")
    if integer and (number != int(number)):
        raise LibraryError(f"{context}: требуется целое число")
    return int(number) if integer else number


def _machine_section(data, name: str, mid: str) -> dict:
    if data.get("schema_version") != 1:
        raise LibraryError(f"{name}: неподдерживаемая schema_version (ожидается 1)")
    machines = data.get("machines")
    if not isinstance(machines, dict) or mid not in machines or not isinstance(machines[mid], dict):
        raise LibraryError(f"{name}: нет профиля {mid}")
    return machines[mid]


def validate_library(lib: TechnologyLibrary) -> None:
    """Fail closed on bad tool mappings, missing feeds or ambiguous material presets."""
    if lib.materials.get('schema_version') != 1 or not isinstance(lib.materials.get('materials'),list):
        raise LibraryError('materials.yaml: неверная схема материалов')
    material_codes=set()
    for material in lib.materials['materials']:
        if not isinstance(material,dict): raise LibraryError('materials.yaml: неверная запись')
        code=material.get('code')
        if not isinstance(code,str) or not code.isidentifier() or code != code.upper() or code == 'ANY' or code in material_codes:
            raise LibraryError(f'materials.yaml: неверный/дублирующийся код {code!r}')
        if not isinstance(material.get('name'),str) or not material['name'].strip():
            raise LibraryError(f'materials.yaml: требуется название материала {code}')
        material_codes.add(code)
    if not material_codes:raise LibraryError('materials.yaml: пустой каталог')
    for mid in MACHINES:
        tools = _machine_section(lib.tools, "tools.yaml", mid)
        presets = _machine_section(lib.presets, "presets.yaml", mid)
        mills = tools.get('mills', [])
        drills = tools.get('drills', [])
        mp = presets.get('milling', [])
        dp = presets.get('drilling', [])
        if not all(isinstance(v,list) for v in (mills,drills,mp,dp)):
            raise LibraryError(f"{mid}: tools/presets должны быть списками")
        seen_slots = set()
        for t in mills:
            if not isinstance(t,dict): raise LibraryError(f"{mid}: неверная запись фрезы")
            slot = _positive(t.get('slot'),f'{mid} фреза slot',integer=True)
            _positive(t.get('diameter'),f'{mid} T{slot} диаметр')
            materials=t.get('materials')
            if not isinstance(materials,list) or not materials or any(not isinstance(m,str) or not m.strip() or m != m.upper() for m in materials) or len(set(materials))!=len(materials):
                raise LibraryError(f"{mid} T{slot}: материалы — непустой список уникальных верхнерегистровых имён")
            if any(m!='ANY' and m not in material_codes for m in materials):
                raise LibraryError(f'{mid} T{slot}: материал отсутствует в materials.yaml')
            if slot in seen_slots: raise LibraryError(f"{mid}: дубликат фрезерного T{slot}")
            seen_slots.add(slot)
        # Overlapping physical tool assignments must not depend on YAML order.
        by_diameter={}
        for t in mills:
            by_diameter.setdefault(float(t['diameter']), []).append(t)
        for diameter, variants in by_diameter.items():
            seen_materials=set()
            for tool in variants:
                for material in tool['materials']:
                    if material in seen_materials:
                        raise LibraryError(f'{mid}: Ø{diameter:g} материал {material} назначен разным фрезам')
                    seen_materials.add(material)
        drill_diameters=set(); drill_slots=set()
        for t in drills:
            if not isinstance(t,dict): raise LibraryError(f"{mid}: неверная запись сверла")
            dia=_positive(t.get('diameter'), f'{mid} сверло диаметр')
            slot=_positive(t.get('slot'),f'{mid} сверло T',integer=True)
            if dia in drill_diameters or slot in drill_slots:
                raise LibraryError(f"{mid}: дубликат диаметра/номера сверла Ø{dia:g} T{slot}")
            if slot in seen_slots:
                raise LibraryError(f'{mid}: T{slot} одновременно назначен фрезе и сверлу')
            drill_diameters.add(dia); drill_slots.add(slot)
        preset_keys=set()
        for p in mp:
            if not isinstance(p,dict): raise LibraryError(f"{mid}: неверный фрезерный пресет")
            slot=_positive(p.get('slot'),f'{mid} пресет T',integer=True)
            material=p.get('material')
            if slot not in seen_slots or not isinstance(material,str) or not material or material != material.upper():
                raise LibraryError(f"{mid}: неизвестный T{slot} либо материал пресета")
            if material != 'ANY' and material not in material_codes:
                raise LibraryError(f'{mid} T{slot}: неизвестный материал пресета {material}')
            key=(slot,material)
            if key in preset_keys: raise LibraryError(f"{mid}: дубликат пресета T{slot} {material}")
            preset_keys.add(key)
            required=('feed_first','feed_finish') if mid=='W1' else ('speed','feed','plunge')
            for field in required:
                _positive(p.get(field),f'{mid} T{slot}/{material} {field}',integer=(mid!='W1'))
        for t in mills:
            for material in t['materials']:
                if (int(t['slot']),material) not in preset_keys and (int(t['slot']),'ANY') not in preset_keys:
                    raise LibraryError(f"{mid} T{t['slot']} {material}: нет параметров резания")
        seen_drill_presets=set()
        for p in dp:
            if not isinstance(p,dict): raise LibraryError(f"{mid}: неверный пресет сверления")
            dia=_positive(p.get('diameter'),f'{mid} сверление Ø')
            if dia not in drill_diameters or dia in seen_drill_presets:
                raise LibraryError(f"{mid}: отсутствует инструмент или повтор Ø{dia:g} в пресетах")
            seen_drill_presets.add(dia)
            for field in ('speed','feed'):
                _positive(p.get(field),f'{mid} Ø{dia:g} {field}',integer=True)
        if seen_drill_presets != drill_diameters:
            raise LibraryError(f"{mid}: сверла без режимов: {sorted(drill_diameters-seen_drill_presets)}")
        for end in ('lead_in','lead_out'):
            settings=presets.get(end)
            if not isinstance(settings,dict) or settings.get('strategy') not in STRATEGIES:
                raise LibraryError(f"{mid}: неизвестная стратегия {end}")
            _positive(settings.get('length_factor'),f'{mid}: {end} ×D')


def load_library(directory: Path | None = None) -> TechnologyLibrary:
    directory = Path(directory) if directory is not None else library_dir()
    directory.mkdir(parents=True,exist_ok=True)
    for name in FILES:
        target = directory / name
        if not target.exists():
            # Existing files are never overwritten during app updates.
            shutil.copyfile(DEFAULT_DIR / name,target)
    lib = TechnologyLibrary(_load_yaml(directory/'tools.yaml'),_load_yaml(directory/'presets.yaml'),directory,_load_yaml(directory/'materials.yaml'))
    # Migration from v0.8: append ONLY missing new machine sections. Never
    # overwrite W1/W5 user values or silently recover broken existing YAML.
    defaults = None
    changed = False
    for name in ('tools','presets'):
        mapping = getattr(lib,name).get('machines')
        if not isinstance(mapping,dict):
            raise LibraryError(f'{name}.yaml: ожидался раздел machines')
        missing = [mid for mid in MACHINES if mid not in mapping]
        if missing:
            if defaults is None: defaults = default_library()
            for mid in missing:
                mapping[mid] = deepcopy(getattr(defaults,name)['machines'][mid])
            changed = True
    validate_library(lib)
    if changed:
        save_library(lib)  # .bak of user files, same validation as regular saves
    return lib


def save_library(lib: TechnologyLibrary) -> None:
    """Validate all edits before writing; back up older revisions with timestamps.

    If replacement of the second file fails, rollback from the original bytes.
    For cross-file power-loss atomicity a future single-file transaction manifest
    would be needed; no such guarantee is claimed here.
    """
    validate_library(lib)
    lib.directory.mkdir(parents=True,exist_ok=True)
    outputs={name: yaml.safe_dump(getattr(lib,name.split('.')[0]),allow_unicode=True,sort_keys=False).encode('utf-8') for name in FILES}
    old={name:(lib.directory/name).read_bytes() if (lib.directory/name).exists() else None for name in FILES}
    tmp={}
    try:
        for name in FILES:
            fd,path=tempfile.mkstemp(prefix=f'.{name}.',suffix='.tmp',dir=lib.directory)
            with os.fdopen(fd,'wb') as f:
                f.write(outputs[name]); f.flush(); os.fsync(f.fileno())
            tmp[name]=Path(path)
        stamp=datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        for name in FILES:
            if old[name] is not None and old[name] != outputs[name]:
                backup=lib.directory / f'{name}.{stamp}.bak'
                backup.write_bytes(old[name])
        replaced=[]
        try:
            for name in FILES:
                os.replace(tmp[name],lib.directory/name)
                replaced.append(name)
        except OSError:
            for name in replaced:
                previous=old[name]
                if previous is not None:
                    (lib.directory/name).write_bytes(previous)
            raise
    finally:
        for path in tmp.values():
            path.unlink(missing_ok=True)


def default_library() -> TechnologyLibrary:
    lib=TechnologyLibrary(_load_yaml(DEFAULT_DIR/'tools.yaml'),_load_yaml(DEFAULT_DIR/'presets.yaml'),DEFAULT_DIR,_load_yaml(DEFAULT_DIR/'materials.yaml'))
    validate_library(lib)
    return lib


def effective_machine_tools(lib: TechnologyLibrary, mid: str) -> tuple[list[dict],dict[float,dict]]:
    """Join physical tools and material-specific presets for legacy postprocessors.

    Material variants are expanded into separate logical candidates with the
    same physical slot, giving resolve_mill_tool an exact-material match.
    """
    td=lib.tools['machines'][mid]
    pr=lib.presets['machines'][mid]
    presets={(int(p['slot']),p['material']):p for p in pr['milling']}
    mills=[]
    for tool in td['mills']:
        for material in tool['materials']:
            p=presets.get((int(tool['slot']),material)) or presets.get((int(tool['slot']),'ANY'))
            record=dict(tool)
            record.update({k:v for k,v in p.items() if k not in ('slot','material')})
            record['materials']=[material]
            mills.append(record)
    drill_presets={float(p['diameter']):p for p in pr['drilling']}
    drills={float(t['diameter']): {'slot':int(t['slot']), 'speed':drill_presets[float(t['diameter'])]['speed'], 'feed':drill_presets[float(t['diameter'])]['feed']} for t in td['drills']}
    return mills,drills
