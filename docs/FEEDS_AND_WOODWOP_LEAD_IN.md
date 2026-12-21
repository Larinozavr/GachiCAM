# GachiCAM: speed/feed ownership and WoodWOP contour lead-in/out (design)

## Confirmed current behaviour in v0.7.1

- W5: nominal feeds/speeds and plunge speeds come from the configured physical tool.
- W5: `M03 S...`, `G1 Z... F<plunge>` and `G1 XY... F<contour>`;
  subsequent G1/G02/G03 omit unchanged F words; feed is modal.
- W1: tool has `feed_first`, `feed_finish` values which become `F_` inside
  each WoodWOP `<105 \Konturfraesen\` macro; macro owns its feed, so
  `F_` belongs once per operation/macro, not once per contour entity.
- W1 currently emits `S_="STANDARD"`, `SM="0"` and `MDA="TAN"` /
  `MDE="TAN_AB"` for all contour milling passes. These are **not yet
  user-configurable**.

## Important units

woodWOP MPR v5 documentation, section 9.3.1, pages 36–37/70:
`F_` represents feed in **m/min**, or `STANDARD` to take feed from tool data.
`SM=0` means spindle speed specified as percentage, `SM=1` as RPM.
For GachiCAM domain/planner use a single explicit feed unit: mm/min;
WoodWOP adapter converts mm/min -> m/min if feed is numeric.

## Verified WoodWOP macro 105 options

- `MDA`: start mode: `TAN` tangential, `SEI` from side, `SEN` vertical,
  or self-defined mode.
- `MDE`: end mode: `TAN_AB` tangential, `SEI_AB` from side,
  `SEN_AB` vertical, or self-defined mode.
- `EM=0`: vertical dive; `EM=1`: insertion during motion.
- `AF`: approach distance.
- `VLS`, `VLE`: extension of the beginning/end of the contour.
- `RI`: direction of traversal of the contour elements.
- `AB`: contour offset distance, NOT an approach distance.

The supplied W1 and W2 real MPR samples confirm `MDA="TAN"`,
`MDE="TAN_AB"`, `EM="0"`, `AF="0"`, `VLS="0"`, `VLE="0"`.

## Proposed new model (NOT YET IMPLEMENTED)

1. `ToolCuttingPreset` keyed by machine, tool, material, operation type:
   rpm / XY feed / plunge feed; optional multi-pass variations.
2. `OperationCuttingOverrides`: overrides on single operation, optionally
   from Gachi DXF tokens `F<mm_min>` and `S<rpm>`; if absent use defaults.
3. `LeadIn` and `LeadOut` as **independent** operation properties:
   modes tangential / side / vertical / custom, with distances and any
   other supported parameters, validated against machine/postprocessor.
4. Never embed controller-specific WoodWOP keys into the neutral domain
   operation or mandatory DXF layer name.

Before enabling multiple lead-in modes, verify actual W1/W2 WoodWOP
visualization and safe machine entry/exit on representative contours,
including G41-like tool compensation and collision clearance.
