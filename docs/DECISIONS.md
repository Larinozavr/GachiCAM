# GachiCAM Architecture Decisions

Status: living document.

## ADR-001 — Rebuild cleanly, no legacy semantics in the core

**Decision:** GachiCAM DXF semantics and domain architecture are designed from scratch. Legacy layer formats and Tkinter compatibility are not part of the new core.

**Reason:** The new system is intended to scale to W1-W6 and future machine families. Carrying old naming/GUI assumptions into the domain would hard-code accidental constraints.

## ADR-002 — Canonical GachiCAM Z uses workpiece bottom as Z0

**Decision:** Internally, workpiece bottom is Z0 and workpiece top is Z=thickness.

**Reason:** Provides one consistent domain coordinate system independent of machine conventions.

**Consequence:** W3/W6, whose machine Z0 is at the top of the material, require a machine coordinate transform before postprocessing.

## ADR-003 — LEFT/RIGHT/CENTER are geometric only

**Decision:** DXF `L/R/C` describes tool-axis offset relative to source path geometry only.

**Reason:** Machine compensation mappings differ. W5 is known to map geometric LEFT to G42 and RIGHT to G41.

**Consequence:** Controller codes belong to machine profile/postprocessor, never DXF semantics.

## ADR-004 — Tool number is never authored in DXF

**Decision:** DXF specifies a tool requirement, not a physical slot/tool number.

**Reason:** One DXF must generate programs for several machines whose equivalent tools occupy different positions. Tool selection may also depend on material.

## ADR-005 — Material and thickness are encoded by Workpiece layer

**Decision:** Workpiece naming uses `Workpiece_<MATERIAL>_<THICKNESS>`.

**Reason:** Tool choice and through-processing depend on material/thickness.

## ADR-006 — BLIND and THROUGH drills are distinct requirements

**Decision:** Through/blind drilling intent is part of the operation semantics.

**Reason:** On pod machines the same diameter may exist as physically different blind and through drills.

## ADR-007 — Process technology is separate from machine identity

**Decision:** Values such as MDF spoilboard breakthrough allowance or milling overcut are process-preset data, not hard-coded machine properties.

**Reason:** These are technological standards chosen by the technologist and may change without changing the machine.

## ADR-008 — Profile cutter placement uses calibrated geometry references

**Decision:** Profile cutters expose explicit XY and Z references (e.g. `xy_reference_radius`, `z_reference_offset`).

**Reason:** A profile cutter cannot always be placed from `diameter / 2`; bottom cutters may also contain a lower boss/complex geometry.

**Consequence:** DXF describes the desired R/profile/edge, not the physical axis placement.

## ADR-009 — Native PyQt6 only

**Decision:** New UI and preview graphics are implemented directly with PyQt6/Qt graphics. No Tkinter Canvas compatibility adapter in the new application.

**Reason:** The compatibility adapter was a transition aid and creates unnecessary long-term coupling.

## ADR-010 — Modular monolith

**Decision:** GachiCAM is a modular monolith with strong package boundaries.

**Reason:** Provides extensibility without unnecessary deployment/distributed-system complexity.

