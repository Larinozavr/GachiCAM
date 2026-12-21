# GachiCAM Architecture

Status: **Architecture Draft 0.1**

## 1. Product vision

GachiCAM is an extensible CAM platform whose primary workflow is:

```text
one machine-independent DXF
        ↓
semantic CAM model
        ↓
validation + process planning
        ↓
multiple target machines
        ↓
one program per machine
```

Initial woodworking targets:
- W1 — Weeke Vantage
- W2 — Weeke Venture
- W3 — Beaver Optimal Maxi
- W4 — Beaver Nest
- W5 — Beaver iNest
- W6 — Beaver family machine with different axis/coordinate conventions

Future machine families must be possible without redesigning the core, e.g. a PPU/foam contour-cutting machine with a tangential/rotary knife axis.

The carton machine currently present in the predecessor project is not a design priority and should remain isolated while GachiCAM is rebuilt cleanly.

## 2. Architectural style

Use a **modular monolith**.

Do not introduce microservices or distributed infrastructure. Keep strong internal boundaries between domain, geometry, planning, machine configuration, postprocessors and UI.

Primary dependency direction:

```text
UI / importers / postprocessors
            ↓
application services / planning
            ↓
        domain model
            ↓
      geometry primitives
```

Machine-specific modules may depend on stable domain contracts but domain/geometry must not depend on machine implementations.

## 3. Fundamental rule

> If adding a new machine requires changing generic geometry or domain semantics, first ask why.

Most new machines should require only:

```text
machine profile
+ tool library
+ process/toolpath strategy when necessary
+ postprocessor
```

## 4. Proposed package structure

```text
GachiCAM/
│
├── app/
│   ├── application.py
│   └── services.py
│
├── domain/
│   ├── geometry.py
│   ├── operations.py
│   ├── job.py
│   ├── process_plan.py
│   ├── machine.py
│   ├── tools.py
│   └── diagnostics.py
│
├── geometry/
│   ├── primitives.py
│   ├── intersections.py
│   ├── offset.py
│   ├── transforms.py
│   └── validation.py
│
├── importers/
│   └── dxf/
│       ├── reader.py
│       ├── schema_v1.py
│       ├── parser.py
│       └── errors.py
│
├── planning/
│   ├── planner.py
│   ├── tool_selector.py
│   ├── technology.py
│   └── compatibility.py
│
├── strategies/
│   ├── router/
│   │   └── toolpath.py
│   └── knife/
│       └── kinematics.py
│
├── postprocessors/
│   ├── woodwop/
│   ├── beaver/
│   └── knife_gcode/
│
├── machines/
│   ├── W1.yaml
│   ├── W2.yaml
│   ├── W3.yaml
│   ├── W4.yaml
│   ├── W5.yaml
│   └── W6.yaml
│
├── technology/
│   ├── mdf_spoilboard.yaml
│   └── vacuum_pods.yaml
│
├── materials/
│   └── materials.yaml
│
├── ui/
│   ├── main_window.py
│   ├── widgets/
│   ├── models/
│   ├── dialogs/
│   ├── rendering/
│   └── themes/
│
├── tests/
│   ├── geometry/
│   ├── semantics/
│   ├── planning/
│   ├── postprocessors/
│   └── golden/
│
└── main.py
```

## 5. Domain model

The domain model describes technological intent, not machine commands.

Core entities should include:

```text
Job
Workpiece
Material
Operation
ToolRequirement
MachineProfile
ToolInstance
ProcessPreset
ProcessPlan
MachineResult
Diagnostic
```

Initial operation types:

```text
VerticalDrill
HorizontalDrill
ContourMill
ProfileMill
```

Future operations can include:

```text
KnifeCut
PocketMill
SawCut
Engrave
```

No operation should contain `G41`, `G42`, `WRKR`, `T4`, `M03`, etc.

## 6. Job and multi-machine generation

A `Job` represents one source DXF plus interpreted workpiece and operations.

Conceptually:

```python
Job(
    source=...,
    workpiece=...,
    operations=[...],
    process_preset=...,
)
```

One Job can produce multiple machine results:

```text
1 Job
 ↓
W1 MachineResult
W2 MachineResult
W3 MachineResult
W4 MachineResult
W5 MachineResult
W6 MachineResult
```

Each `MachineResult` contains:
- compatibility/validation result;
- selected physical tools;
- executable process plan/toolpaths;
- generated output program;
- diagnostics/warnings/errors.

The UI should eventually support:

```text
[✓] W1
[✓] W2
[✓] W3
[✓] W4
[✓] W5
[✓] W6

[ CHECK COMPATIBILITY ]
[ GENERATE SELECTED MACHINES ]
```

## 7. Geometry core

The existing exact offset work is preserved conceptually as a pure geometry subsystem.

It handles only mathematical primitives and operations such as:

```text
Point
Line
Arc
Path
Transform
intersections
trim/join
offset
round/tangent joins
validation
```

It must not know about:
- DXF;
- tools;
- materials;
- machines;
- compensation commands;
- G-code;
- WoodWOP;
- PyQt.

### 7.1 Router toolpaths

For cylindrical routing:

```text
source geometry
    ↓
nominal tool-axis offset
    ↓
exact LINE/ARC toolpath
```

The current proven logic includes exact arcs and tangent circular joins instead of approximation/flattening.

### 7.2 Profile cutters

Profile cutters may not use `diameter / 2` as the tool-axis offset.

The selected physical tool/tool instance must expose calibrated geometry references such as:

```text
xy_reference_radius
z_reference_offset
```

These are used to place the spindle/tool axis relative to the required profile edge.

## 8. Canonical coordinates and machine transforms

Internal GachiCAM coordinate convention:

```text
bottom of material = Z0
 top of material   = Z thickness
 below material    = negative Z
```

Machine coordinate systems are transformed only after planning/tool geometry placement.

Example for W3/W6, where machine Z0 is at material top:

```text
canonical Z16  -> machine Z0    (16 mm workpiece)
canonical Z10  -> machine Z-6
canonical Z0   -> machine Z-16
canonical Z-0.3 -> machine Z-16.3
```

Machine profile should describe coordinate conventions, for example:

```yaml
coordinates:
  z_zero: workpiece_top
  z_positive: up
```

A future machine can use other axis directions/origins without contaminating domain geometry.

XY transformations must also support, when needed:
- X/Y swap;
- X mirror;
- Y mirror;
- rotation;
- origin offsets.

Arc CW/CCW orientation must be transformed correctly when reflections change handedness.

## 9. Machine profile vs postprocessor

These are different concepts.

### Machine profile

Describes physical/capability configuration:
- identity/name;
- machine family;
- supported operations;
- coordinate system;
- work area;
- compensation mapping;
- available tool instances/tool library;
- default process preset (optional);
- limits/capabilities.

Example W5-specific compensation mapping:

```yaml
compensation:
  left: G42
  right: G41
```

This reflects the known W5 reversed G41/G42 behavior while preserving universal LEFT/RIGHT geometry semantics.

### Postprocessor

Describes how an already planned operation/toolpath is serialized for a controller/file format.

Examples:
- WoodWOP `.mpr` for W1/W2;
- Beaver-flavored G-code for W3-W6;
- future tangential knife G-code.

W1 and W2 can share a WoodWOP postprocessor while having distinct machine profiles.

## 10. Process presets

Technology choices are distinct from machine identity.

Examples:
- MDF spoilboard;
- vacuum pods.

A process preset can define defaults such as:

```yaml
through_drilling:
  breakthrough_extra: 1.0

through_milling:
  extra_depth: 0.3
```

These values are technological standards chosen by users/technologists, not immutable machine properties.

A machine may have a preferred/default preset without owning the preset semantics.

## 11. Tools and tool selection

Physical tools of the same diameter may have different applications.

Example:

```yaml
- slot: ...
  type: drill
  diameter: 5.0
  application: blind

- slot: ...
  type: drill
  diameter: 5.0
  application: through
```

Therefore tool selection must use a `ToolRequirement`, not diameter alone.

Possible requirements:

```python
ToolRequirement(
    kind="end_mill",
    diameter=12.0,
    material="DSP",
)
```

or:

```python
ToolRequirement(
    kind="profile_mill",
    profile_radius=10.0,
    profile_shape="concave",
    profile_side="bottom",
    material="MDF",
)
```

### Material-aware selection

Example W5 behavior to support:
- one Ø12 cutter for DSP;
- another Ø12 cutter for MDF/HDF.

The DXF requests Ø12; the resolver chooses the physical tool using workpiece material and machine tool library.

### Tool definition vs machine tool instance

Architecture should allow separation between nominal tool type and machine-specific calibration.

Potential model:

```text
ToolDefinition
  nominal geometry/capability

MachineToolInstance
  machine slot/id
  calibration
  feeds/speeds
  availability
```

This supports the observed possibility that tool files contain actual/calibrated diameters and lengths and allows different calibrations of equivalent tools on different machines.

Do not blindly trust imported `.blt` metadata until its operational meaning is verified.

## 12. Planning pipeline

Recommended pipeline:

```text
DXF
 ↓
DXF reader
 ↓
Gachi DXF semantic parser
 ↓
Job + universal Operations
 ↓
validate workpiece/schema
 ↓
for each selected MachineProfile:
    compatibility check
    ↓
    ToolRequirement generation
    ↓
    tool resolution
    ↓
    process preset application
    ↓
    toolpath/kinematics strategy
    ↓
    coordinate transformation
    ↓
    ProcessPlan
    ↓
    postprocessor
    ↓
    machine program
```

## 13. Machine families and strategies

Do not encode all machines as one giant `if machine == ...` tree.

Use capabilities and strategies.

### Router family

Typical pipeline:

```text
ContourMill
 ↓
select tool
 ↓
nominal offset / profile placement
 ↓
LINE/ARC toolpath
 ↓
postprocessor
```

### Future knife/PPU family

Knife cutting should reuse universal source geometry but use a separate kinematic strategy:

```text
KnifeCut
 ↓
no cutter-radius offset
 ↓
knife angle from path tangent
 ↓
corner strategy (rotate/lift/loop/etc.)
 ↓
XY + knife-angle moves
 ↓
knife G-code postprocessor
```

The existence of such a machine must not require changes to router offset mathematics.

## 14. UI architecture

GachiCAM UI must be native PyQt6.

The previous Tkinter-canvas compatibility adapter is considered transitional and must not be part of the new architecture.

Recommended Qt graphics foundation:

```text
QGraphicsScene
+
QGraphicsView
+
QPainterPath / native QGraphicsItems
```

Renderer consumes GachiCAM domain/toolpath geometry, not raw DXF.

This allows preview modes such as:
- source geometry;
- semantic operations;
- W1 planned toolpath;
- W5 planned toolpath;
- future knife toolpath.

Recommended UI package:

```text
ui/
├── main_window.py
├── widgets/
│   ├── cam_view.py
│   ├── operation_tree.py
│   ├── machine_panel.py
│   ├── tool_table.py
│   └── log_panel.py
├── models/
├── dialogs/
├── rendering/
└── themes/
```

Avoid monolithic multi-thousand-line `MainWindow` classes.

Use Qt model/view patterns (`QAbstractTableModel`, etc.) for editable machine/tool data rather than filling widgets manually.

## 15. Themes

Initial themes:
- Gachi Dark (JetBrains/PyCharm-inspired);
- Light;
- System.

Theme choice stored with `QSettings`.

Styles live in dedicated QSS/resources and must not be mixed with CAM/domain code.

## 16. Diagnostics and compatibility

Validation is a first-class subsystem.

Before program generation GachiCAM should be able to report per-machine compatibility:

```text
W1  ✓
W2  ✓
W3  ✗ THROUGH Ø7 tool unavailable
W4  ✓
W5  ✓
W6  ✗ bottom profile R10 unsupported
```

Never silently replace a required tool with the nearest diameter in production planning.

Errors should identify:
- source DXF entity/layer/block where possible;
- interpreted operation;
- machine;
- missing capability/tool/reason.

## 17. Testing strategy

### Geometry unit tests

Preserve and expand tests for:
- line-line offset;
- line-arc joins;
- arc-line joins;
- arc-arc joins;
- tangent round join when offset supports do not intersect;
- CW/CCW arcs;
- arcs >180°;
- closed/open paths;
- LEFT/RIGHT/CENTER;
- transforms/reflections.

### Semantic/parser tests

Each valid layer/block grammar needs positive tests and malformed-input tests.

### Planning tests

Test:
- material-specific tool selection;
- BLIND vs THROUGH drill selection;
- unsupported operation diagnostics;
- process preset values;
- profile cutter calibration placement;
- coordinate transforms.

### Golden tests

Use known DXF -> known working machine-program pairs where available.

Current valuable reference material includes real W1/W2 DXF/MPR pairs and working W5 behavior.

Golden tests must compare meaningful output structures/coordinates and, where stable, full generated files.

## 18. Known machine facts already established

### W1 — Weeke Vantage
- WoodWOP/MPR family.
- Common production use includes MDF/spoilboard setup.
- Technological overcut values are process choices, not immutable machine properties.

### W2 — Weeke Venture
- WoodWOP/MPR family.
- Vacuum pod usage.
- Dedicated BLIND/THROUGH drills of the same diameter can exist as different tools.

### W3 / W6
- Z0 is at the **top of the material**.
- Must use coordinate transform from canonical GachiCAM Z.
- Additional real controller/postprocessor details remain under investigation.

### W5 — Beaver iNest
- Proven exact LINE/ARC offset geometry.
- Uses G02/G03 in `X Y R` form.
- Nominal geometric offset is built by GachiCAM; controller compensation is retained for actual/wear correction.
- Known compensation mapping is reversed:
  - geometric LEFT -> G42
  - geometric RIGHT -> G41
- CENTER -> no nominal offset / G40.

### W4
- Beaver Nest; real requirements still to be studied.

## 19. Documentation/checkpoint policy

Because project context is valuable, architectural decisions must live in the repository rather than only in chat history.

Recommended docs:

```text
docs/
├── GACHICAM_ARCHITECTURE.md
├── GACHI_DXF_V1.md
├── DECISIONS.md
├── ROADMAP.md
├── HANDOFF.md
├── MACHINE_W1.md
├── MACHINE_W2.md
├── MACHINE_W3.md
├── MACHINE_W4.md
├── MACHINE_W5.md
└── MACHINE_W6.md
```

`DECISIONS.md` should record important Architecture Decision Records (ADRs), including the reason behind the decision.

`HANDOFF.md` should stay concise and describe current state, what works, what is under investigation and the next action. It is the primary context checkpoint for moving development between chats/sessions.

