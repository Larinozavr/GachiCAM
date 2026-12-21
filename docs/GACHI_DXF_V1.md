# Gachi DXF Schema — working draft v0.2

Этот файл фиксирует текущий контракт прототипа. Legacy naming намеренно не поддерживается.

## Workpiece

```text
Workpiece_<MATERIAL>_<THICKNESS>
```

Пример:

```text
Workpiece_DSP_16
```

Канонический Z GachiCAM:

- bottom = 0;
- top = material thickness;
- below bottom = negative Z.

## Cylindrical milling

```text
F_<SIDE>_D<DIAMETER>_Z<PASS>[_Z<PASS>...]
```

Examples:

```text
F_R_D12_Z10_Z5_Z-0.3
F_L_D12_Z10.5_Z5.25_Z-0.3
F_C_D6_Z8
```

`SIDE`:

- `L` = geometric LEFT;
- `R` = geometric RIGHT;
- `C` = centerline.

It does not mean G41/G42/WRKL/WRKR.

## Vertical drilling

Through:

```text
VD_T
VD_T_SF
VD_T_SFS
VD_T_FFF
```

Blind depth from material TOP:

```text
VD_B10
VD_B7.5
VD_B10_SF
VD_B10_SFS
VD_B10_FFF
```

Diameter comes only from CIRCLE geometry.

Current human drill modes:

- `SF`
- `SFS`
- `FFF`

W1 WoodWOP prototype mapping:

- `SF -> LS`
- `SFS -> LSL`
- `FFF -> SSS`

## Profile milling — reserved, not implemented in v0.2

Planned forms:

```text
F_R_R10-_T
F_R_R10-_B
F_R_R10-_B_OZ2
```

The physical XY reference radius and Z calibration belong to the selected tool, not to the DXF layer.

## Horizontal drilling — reserved

Planned native block: `GC_HDRILL`. Contract is not frozen yet.

## AutoCAD character rule

Comma is not used as a list delimiter. Repeated tokens are used instead:

```text
F_R_D12_Z10_Z5_Z-0.3
```
