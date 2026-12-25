# GachiCAM v0.8.6 — W1/W3/W4/W5/W6 + KDT XML

**Новый модуль KDT встроен в главное окно.** Нажми `🔩 KDT XML` и выбери: экспорт текущей упорядоченной очереди в XML (вертикальные отверстия) или прямой DXF→KDT XML (включая горизонтальные GC_HDRILL и VD_BACK), просмотр XML и отчёт по архиву. KDT экспериментален; обязательно проверяй XML в ПО KDT. Полное описание: [docs/KDT_INTEGRATION.md](docs/KDT_INTEGRATION.md), короткая инструкция: [docs/QUICK_GUIDE_RU.md](docs/QUICK_GUIDE_RU.md).

**Установка:** `RUN_GUI.bat`. В отличие от архива v0.8.5, `.venv` не включено: скрипт установит зависимости. `RUN_TESTS.bat` запускает регрессионные проверки.

---
# GachiCAM v0.8 — W1/W5 + Technology Library

**Новое в v0.8:** редактор «⚙ Технологическая библиотека» в верхней панели.
Можно редактировать T/Ø инструментов, материалозависимые обороты и подачи,
режимы сверления W5 и каталог материалов. После сохранения и повторной генерации
станочные файлы получают новые технологические значения. DXF не изменяется.

Физические инструменты и технологии сохранены раздельно, в пользовательских
`tools.yaml`, `presets.yaml`, `materials.yaml`. При обновлении программы они не
перезаписываются. Автоматические копии изменений имеют суффикс `.bak`.

**Важно:** редактор подвода/отвода в v0.8 только сохраняет настройки для будущей
v0.9 — он ещё не меняет станочные траектории. Подробнее:
[docs/TECHNOLOGY_LIBRARY_V08.md](docs/TECHNOLOGY_LIBRARY_V08.md).

Windows: запустить `RUN_GUI.bat` (создаёт виртуальное окружение). Проверка
`RUN_TESTS.bat`. CLI: `python -m gachicam.cli examples/gachicam_example.dxf -m W1 W5`.

---
## v0.7.1 — W5 feed-rate output fix

For W5, `F` is now a modal value in interpolation moves. It is emitted only
when changing between plunge feed and contour feed (or on first use). No
machining parameters were changed. Full details in `CHANGELOG.md`.

As of v0.8, machine-wide S/F and catalog changes are implemented in Technology Library.
Per-operation overrides and WoodWOP entry/exit editing are planned for v0.9;
see `docs/FEEDS_AND_WOODWOP_LEAD_IN.md` for the agreed design.

---

# GachiCAM W1/W5 Prototype v0.6

Experimental native-PyQt6 prototype of the new GachiCAM architecture.

## Current machines

- **W1 — Weeke Vantage** -> WoodWOP `.mpr`
- **W5 — Beaver iNest** -> G-code `.nc`

W5 uses a real **+90° workpiece rotation**, not X/Y mirroring. W5 controller comments are emitted with `//` only.

## Gachi DXF layer syntax used by this prototype

```text
Workpiece_DSP_16
Workpiece_MDF_18
Workpiece_HDF_6

F_R_D12_Z10_Z5_Z-0.3
F_L_D12_Z8_Z3_Z-0.3
F_C_D6_Z5

VD_T
VD_T_SFS
VD_T_FFF
VD_B10
VD_B8_SF
```

`L/R/C` are semantic geometric offset sides, never literal G41/G42 codes.

For drilling, diameter is taken from the DXF `CIRCLE`. `VD_B10` means a physical blind depth of 10 mm measured from the material top. `VD_T` means through drilling.

## v0.6 GUI features

### Batch processing

Use **+ DXF** to add several files or **+ Folder** to enqueue all `*.dxf` files in one folder. Select W1/W5 and press **Generate entire batch**. A failure in one DXF is reported but does not stop other files.

### Operation order and one-click tool grouping

Use **«Группировать»** to put matching drills together (Ø10, Ø25, etc.). BLIND and THROUGH, different blind drilling depths (e.g. Ø25 BLIND 2 mm versus Ø25 BLIND 8 mm), and different plunge modes remain **separate** groups. Mills are grouped by nominal tool diameter. Within each group, original operation order remains stable. The group order follows the original first appearance. This grouping reorders the actual Job passed to W1/W5 generators, not just the visual rows.

There are now **two tabs** in the queue: **«Группы»** for moving complete sets of operations, and **«Операции»** for moving individual elements. Clicking «Группировать» opens the group tab. Select a group, then drag it to a new position or press **«⇧ В начало»** to make it first (the whole group moves, all its members preserved). Up/down arrows work for both group and individual-operation tabs. Any group reordering changes the actual Job used to generate W1/W5 machine files. If you manually scatter a tool's operations in the «Операции» tab, dragging that logical group later collects its members again.

Use **«По DXF»** to restore the original file's operation sequence. Each file in the batch retains its own edited order in memory until removed or the application exits.

For W5, adjacent compatible drill operations now emit one tool select/spindle session and combine identical-depth locations within one G81 cycle; differing depths are separate G81 blocks under that same compatible tool session. W1 emits executable WoodWOP macros in the edited order.

Select a DXF in the batch queue. Its semantic operations appear in the operation list. Drag rows up/down (or use arrow buttons) to choose execution order. The edited order is stored in the in-memory `Job` and is used during generation.

WoodWOP note: W1 contour geometry definitions are a declarative service section and may be written before macros, but executable `BohrVert` / `Konturfraesen` macros follow the chosen operation order.

### Linked selection and group highlighting (v0.6)

Select any entry in **Операции**: only that operation is highlighted on the DXF preview.
Select an entry in **Группы**: **all** operations in that tool/depth/mode group are highlighted at once.
The highlight remains attached to the semantic operation through group reordering, W1/W5
preview changes, and Dark/Light theme changes. The highlight is drawn as a separate
cosmetic QGraphicsScene overlay so it does not touch toolpaths, generated G-code or hit-testing.

The scrollbar thumb/track and hover behavior are now styled for both themes. Action
buttons have deliberate primary/secondary contrast, with visible hover/pressed states;
all text remains readable against the background.

### Graphics navigation

- Mouse wheel: zoom
- Drag in graphics view: pan
- `+` / `-`: zoom buttons
- **Fit**: fit full workpiece to viewport

### Hover context help

Hover near a workpiece edge, milling contour or drilling circle. Hit-testing now uses a **14-pixel screen-space tolerance** independent of zoom, not the narrow rendered line. Even when the display is in DXF / Canonical mode, tooltips include the corresponding W1/W5 tool details when available. If concentric holes or overlapping operations are under the cursor, the tooltip lists multiple operations. Qt tooltips show operation number and context such as:

- source layer
- material / thickness
- milling side and requested diameter
- resolved machine tool (when known)
- spindle/feed data (when present in the machine profile)
- milling Z passes
- blind/through drilling semantics and depth
- W1/W5-specific target information

Switch preview between **Canonical**, **W1 machine XY**, and **W5 machine XY** to see machine orientation and machine-specific tooltip information.

## Safety notes

### W5 comments

Never emit semicolon-prefixed comments for W5. The controller can hang. The machine profile uses:

```yaml
comment_prefix: "//"
```

and regression tests verify that generated W5 files contain no semicolon comment lines.

### W5 grouped drilling cycles

W5 grouping uses the previously established G81 form: the first hole has X/Y/Z on G81; subsequent same-depth holes are successive X/Y lines. A change of drilling depth closes the previous G81 using G80 before starting another. One compatible run uses one `T...`, `M13` and `M15`. Verify the result in the W5 controller's simulator before using it on production material.

### W5 wear compensation

Current confirmed mapping:

```text
semantic LEFT  -> G42
semantic RIGHT -> G41
CENTER         -> G40
```

Nominal cutter-radius offset is calculated by GachiCAM before machine coordinate transformation.

## Run

On Windows:

```text
RUN_GUI.bat
```

The launcher creates/uses the local virtual environment and installs requirements when needed.

Tests:

```text
RUN_TESTS.bat
```

---

### v0.7: маршруты сверления «ближайший сосед»

В GUI доступны:

- **Группы + маршрут** — группировать по Ø, BLIND/THROUGH, глубине и режиму, затем переставить сверления каждой группы по методу ближайшего соседа. Порядок групп остаётся по первому появлению, а затем им можно управлять вручную.
- **Оптимизировать маршрут** — *не перегруппировывать*; оптимизировать только последовательные совместимые отверстия внутри уже установленного вручную порядка.
- **По DXF** — вернуть исходный порядок всех операций.
- **Пакет: авто-группы + ближайший сосед** — включено по умолчанию только для неотредактированных очередей. Если порядок был изменён в GUI, пакетная обработка его сохраняет.

Начальная точка для первой группы — `(0, 0)` DXF. Следующие группы стартуют от последней операции предыдущей группы (после фрезеровки берётся приблизительное окончание её контура). NN — быстрая жадная эвристика, а не глобальное математическое решение задачи коммивояжёра. Исходная последовательность внутри каждой группы сохраняется, если она короче полученного NN-маршрута. Оптимизация не изменяет координаты, Z, инструменты, компенсацию, рабочие режимы или геометрию.

**Важно:** изменения маршрутов влияют на реальный NC/MPR. Проверяйте итоговые программы на станочном симуляторе и выполняйте безопасный холостой прогон перед обработкой материала.

## v0.8.5 — W3 / W4 / W6 experimental posts and W5 -90°

Machine selection in GUI now includes **W1, W3, W4, W5, W6**. W2 remains for a later phase.
Preview DXF and machine-rotated geometry separately. W3/W4/W5 use **clockwise -90° rotation, no mirror**. W6 and W1 are identity. W3/W6 have panel-top Z0; W4 has panel-bottom Z0 based on CNC samples (requires real setup verification).

The W3/W4/W6 posts output their own `.cnc` dialect and are **experimental, NOT machine-certified**. Unknown drill diameters intentionally stop generation: visit *Technology Library*, choose the machine, and enter verified tool diameter/slot and drilling S/F. The preloaded new-machine T1 Ø12 and its S/F are provisional sample-based values, not machine calibration.

A user with an existing `%APPDATA%\\GachiCAM\\library` from v0.8 keeps all W1/W5 edits. On first run missing W3/W4/W6 sections are appended and previous files are backed up. Do not manually delete or overwrite the library to upgrade.

Try milling-only example `examples/gachicam_milling_only.dxf` for postprocessor smoke tests. A DXF with drills requires configured new-machine drill tools. Example CLI:

```bash
python -m gachicam.cli examples/gachicam_milling_only.dxf -o output -m W1 W3 W4 W5 W6
```

Read **`docs/W346_EVIDENCE_AND_LIMITS.md`** before running a new post on any controller. Because the supplied archives are samples, not a controller specification, generated CNC must be inspected in the manufacturer's viewer, and verified via dry run with physical tool setup.
