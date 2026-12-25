# v0.8.6 — KDT XML integration

- В главном окне добавлена кнопка `🔩 KDT XML`, открывающая dock-панель.
- Импорт XML, анализ архива, диагностический XML→DXF, DXF→KDT XML.
- Экспорт **текущего упорядоченного Job** в KDT XML: сохраняет ручную последовательность сверлений.
- Поддержка TOP/BACK, безопасное предупреждение по сквозной глубине.
- Горизонтальное сверление через `GC_HDRILL` в прямом DXF→KDT импорте.
- Неизвестные операции блокируются, XML пока помечен как НЕПРОВЕРЕННЫЙ на станке.
- Постпроцессоры W1/W3/W4/W5/W6 и геометрия без изменений.

---
# GachiCAM — CHANGELOG

## v0.8.5 — W3/W4/W6 experimental integration, W5 CW rotation

- W5: XY transform changed from `rotate_90_ccw_fit` to `rotate_90_cw_fit` per technologist request. **No mirror**; arcs keep G2/G3. W5 // comment-only invariant preserved.
- W3, W4: same CW -90° fitted orientation. W6: original identity orientation.
- W3/W6 experimental ExciCAM/OSAI CNC wrappers from field `.cnc` samples; W4 different OSAI E4 wrapper.
- W3/W6 Z=0 at **panel top**; W4 at **panel bottom** based on samples. W5 kept existing origin.
- New drill/milling library sections for W3/W4/W6; unknown drills fail closed. Provisional T1 Ø12 to *inspect output only*, verify physical tooling before machining.
- Automatic non-destructive YAML migration for v0.8 saved user libraries, with backups.
- UI five machine checkboxes, machine preview, source-related tooltips, experimental safety confirmation before output.
- No changes to canonical offset geometry, W1 postprocessor, W5 comment and modal-feed postprocessor, drilling optimizer or group planner.
- Regression suite includes dialect headers/footers, transforms, Z origins, library migration and fail-closed drills.

See `docs/W346_EVIDENCE_AND_LIMITS.md` for evidence and limits. **Do not run experimental W3/W4/W6 CNC on production equipment without controller verification.**
