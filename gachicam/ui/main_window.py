from __future__ import annotations

from dataclasses import replace
from functools import lru_cache
from pathlib import Path
import math

from PyQt6.QtCore import Qt, QSettings, QPointF, QTimer
from PyQt6.QtGui import QColor, QPainter, QPen, QPainterPath, QPainterPathStroker
from PyQt6.QtWidgets import (
    QApplication, QAbstractItemView, QCheckBox, QComboBox, QFileDialog,
    QGraphicsView, QGraphicsScene, QHBoxLayout, QLabel, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QProgressDialog, QPushButton,
    QSplitter, QTabWidget, QTextEdit, QToolTip, QVBoxLayout, QWidget
)

from gachicam.ui.library_editor import TechnologyLibraryEditor
from gachicam_kdt.integration import attach_kdt_dock
from gachicam.app import generate_job
from gachicam.domain.model import ContourMill, VerticalDrill, DrillMode
from gachicam.geometry.offset import arc_signed_sweep
from gachicam.geometry.primitives import Arc, Line, Point
from gachicam.geometry.transforms import IDENTITY, transform_from_profile
from gachicam.importers.dxf import load_job
from gachicam.planning.profiles import load_profiles, resolve_mill_tool
from gachicam.planning.ordering import (
    group_by_tool, group_switch_count, operation_groups, reorder_operation_groups,
)
from gachicam.planning.drill_optimizer import (
    group_and_optimize_drills, optimize_drill_runs, drill_travel_length,
)


# Qt-native dark/light palettes. Interactive controls deliberately have explicit
# contrast (including hover, selected, disabled and pressed states).
DARK = """
QWidget { background: #2b2d30; color: #e6e8ed; font-size: 13px; }
QMainWindow { background: #2b2d30; }
QListWidget, QTextEdit, QComboBox, QTableWidget, QDoubleSpinBox {
    background: #1e1f22; color: #e9ecf0; border: 1px solid #50535a;
    border-radius: 6px; padding: 5px;
    selection-background-color: #295ba4; selection-color: #ffffff;
}
QHeaderView::section { background: #41454d; color: #e6e8ed; border: 1px solid #535861; padding: 7px; }
QTableWidget::item:selected { background: #285ba9; color: #ffffff; }
QListWidget::item { padding: 3px 4px; border-radius: 3px; }
QListWidget::item:hover { background: #343d4c; color: #ffffff; }
QListWidget::item:selected, QListWidget::item:selected:!active {
    background: #285ba9; color: #ffffff;
}
QPushButton {
    background: #41454d; color: #f4f6fa; border: 1px solid #646a73;
    border-radius: 6px; padding: 7px 11px; font-weight: 600;
    min-height: 18px;
}
QPushButton:hover { background: #525b68; border-color: #8391a4; color: #ffffff; }
QPushButton:pressed { background: #303b4e; }
QPushButton:disabled { background: #34363a; color: #868a92; border-color: #47494f; }
QPushButton[kind="primary"] {
    background: #2964c6; color: #ffffff; border-color: #3b79dc;
}
QPushButton[kind="primary"]:hover { background: #347ae5; color: #ffffff; }
QPushButton[kind="primary"]:pressed { background: #1b4e9c; }
QGraphicsView { background: #1e1f22; border: 1px solid #50535a; }
QCheckBox { spacing: 6px; }
QSplitter::handle { background: #42464d; }
QTabWidget::pane { border: 1px solid #464b53; border-radius: 5px; }
QTabBar::tab { background: #373a40; color: #d9dee6; padding: 7px 14px;
               border: 1px solid #51565e; border-bottom: 0; }
QTabBar::tab:selected { background: #232a36; color: #ffffff; border-bottom: 2px solid #6fa3ff; }
QTabBar::tab:hover { background: #414a58; color: #ffffff; }
QToolTip { background: #303744; color: #f2f5fc; border: 1px solid #8191a8;
           border-radius: 5px; padding: 6px; }
QScrollBar:vertical { background: #25282d; width: 12px; margin: 2px 1px; border: none; }
QScrollBar::handle:vertical { background: #656d79; min-height: 36px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background: #93a4bc; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QScrollBar:horizontal { background: #25282d; height: 12px; margin: 1px 2px; border: none; }
QScrollBar::handle:horizontal { background: #656d79; min-width: 36px; border-radius: 5px; }
QScrollBar::handle:horizontal:hover { background: #93a4bc; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: none; }
"""
LIGHT = """
QWidget { background: #f4f5f7; color: #202631; font-size: 13px; }
QMainWindow { background: #f4f5f7; }
QListWidget, QTextEdit, QComboBox, QTableWidget, QDoubleSpinBox {
    background: #ffffff; color: #202631; border: 1px solid #b3bcc9;
    border-radius: 6px; padding: 5px;
    selection-background-color: #bad5fd; selection-color: #142238;
}
QHeaderView::section { background: #dbe2ec; color: #283544; border: 1px solid #bac3d0; padding: 7px; }
QTableWidget::item:selected { background: #bad5fd; color: #142238; }
QListWidget::item { padding: 3px 4px; border-radius: 3px; }
QListWidget::item:hover { background: #e4eefa; color: #202631; }
QListWidget::item:selected, QListWidget::item:selected:!active {
    background: #bbd6fa; color: #142238;
}
QPushButton {
    background: #ffffff; color: #172334; border: 1px solid #a4afbe;
    border-radius: 6px; padding: 7px 11px; font-weight: 600;
    min-height: 18px;
}
QPushButton:hover { background: #e0e9f8; color: #10284a; border-color: #637eaa; }
QPushButton:pressed { background: #c8d8ee; }
QPushButton:disabled { background: #e8e9eb; color: #90949b; border-color: #d6d9dd; }
QPushButton[kind="primary"] {
    background: #205cbb; color: #ffffff; border-color: #205cbb;
}
QPushButton[kind="primary"]:hover { background: #3478d6; color: #ffffff; }
QPushButton[kind="primary"]:pressed { background: #184b9b; }
QGraphicsView { background: #ffffff; border: 1px solid #b3bcc9; }
QSplitter::handle { background: #c9cdd4; }
QTabWidget::pane { border: 1px solid #b5bfcb; border-radius: 5px; }
QTabBar::tab { background: #e5e8ee; color: #334155; padding: 7px 14px;
               border: 1px solid #b3bcc9; border-bottom: 0; }
QTabBar::tab:selected { background: #ffffff; color: #163d75; border-bottom: 2px solid #276bc4; }
QTabBar::tab:hover { background: #d9e4f3; }
QToolTip { background: #fbfdff; color: #202631; border: 1px solid #a4afbe;
           border-radius: 5px; padding: 6px; }
QScrollBar:vertical { background: #e5e8ed; width: 12px; margin: 2px 1px; border: none; }
QScrollBar::handle:vertical { background: #a2aebf; min-height: 36px; border-radius: 5px; }
QScrollBar::handle:vertical:hover { background: #6e85a6; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: none; }
QScrollBar:horizontal { background: #e5e8ed; height: 12px; margin: 1px 2px; border: none; }
QScrollBar::handle:horizontal { background: #a2aebf; min-width: 36px; border-radius: 5px; }
QScrollBar::handle:horizontal:hover { background: #6e85a6; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0px; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: none; }
"""


def _fmt(v: float) -> str:
    return f"{v:.3f}".rstrip("0").rstrip(".")


def _op_title(op) -> str:
    if isinstance(op, ContourMill):
        z = " → ".join(_fmt(x) for x in op.passes_z)
        return f"MILL  {op.side.value}  Ø{_fmt(op.diameter)}   Z {z}"
    if isinstance(op, VerticalDrill):
        if op.mode is DrillMode.THROUGH:
            depth = "THROUGH"
        else:
            depth = f"BLIND {_fmt(float(op.depth))} mm"
        suffix = f" / {op.plunge_mode.value}" if op.plunge_mode else ""
        return f"DRILL  Ø{_fmt(op.diameter)}  {depth}{suffix}"
    return type(op).__name__


@lru_cache(maxsize=1)
def _known_profiles_for_tooltips():
    # Cache the machine catalog: one scene may contain hundreds of holes.
    return load_profiles()


def _tool_for_drill(profile, op: VerticalDrill):
    if profile.id in ("W3","W4","W5","W6"):
        dt = profile.data.get("drill_tools", {})
        d = round(op.diameter, 2)
        return dt.get(d) or dt.get(str(d)) or dt.get(f"{d:.1f}")
    return None


def _op_tooltip(op, job, profile=None) -> str:
    machine = profile.id if profile else "Canonical"
    rows = [f"<b>{_op_title(op)}</b>", f"Станок/вид: {machine}", f"Слой: {op.layer}"]
    if isinstance(op, ContourMill):
        rows += [
            f"Материал: {job.workpiece.material}",
            f"Требование инструмента: Ø{_fmt(op.diameter)}",
            f"Эквидистанта: {op.side.name}",
            "Проходы Z: " + " → ".join(_fmt(x) for x in op.passes_z),
        ]
        if profile:
            try:
                tool = resolve_mill_tool(profile, job.workpiece.material, op.diameter)
                slot = tool.get("slot", "?")
                rows.append(f"Инструмент {profile.id}: T{slot}")
                if "speed" in tool:
                    rows.append(f"S={tool['speed']}  F={tool.get('feed','?')}  Fz={tool.get('plunge','?')}")
            except Exception as exc:
                rows.append(f"Инструмент: <b>НЕ НАЙДЕН</b> ({exc})")
    elif isinstance(op, VerticalDrill):
        rows.append(f"Диаметр: Ø{_fmt(op.diameter)}")
        if op.mode is DrillMode.THROUGH:
            rows.append("Тип: сквозное")
            if profile:
                extra = float(profile.data.get("through_drill_extra", 1.0))
                if profile.id == "W1":
                    rows.append(f"W1 TI: {_fmt(job.workpiece.thickness + extra)} mm")
                elif profile.id in ('W3','W4','W5','W6'):
                    bottom = profile.data.get('coordinates',{}).get('z_zero') == 'material_bottom'
                    z = -extra if bottom else -(job.workpiece.thickness + extra)
                    rows.append(f"{profile.id} target Z: {_fmt(z)}")
        else:
            rows.append(f"Тип: глухое, глубина от верха {_fmt(float(op.depth))} mm")
            rows.append(f"Canonical bottom Z: {_fmt(job.workpiece.thickness - float(op.depth))}")
        if op.plunge_mode:
            rows.append(f"Режим: {op.plunge_mode.value}")
        if profile:
            info = _tool_for_drill(profile, op)
            if info:
                rows.append(f"Инструмент {profile.id}: T{info['slot']} / S={info['speed']} / F={info['feed']}")
            elif profile.id == "W1":
                rows.append(f"W1: WoodWOP DU={_fmt(op.diameter)} (TNO пока не привязан)")
    if profile is None:
        # The default view is canonical. It should still answer "which tool?"
        # without forcing the operator to switch into a machine preview.
        for mid, mp in _known_profiles_for_tooltips().items():
            if isinstance(op, ContourMill):
                try:
                    tool = resolve_mill_tool(mp, job.workpiece.material, op.diameter)
                    rows.append(f"{mid}: T{tool['slot']} / Ø{_fmt(op.diameter)}")
                except ValueError:
                    rows.append(f"{mid}: подходящая фреза не найдена")
            elif isinstance(op, VerticalDrill):
                info = _tool_for_drill(mp, op)
                if info:
                    rows.append(f"{mid}: T{info['slot']} / S={info['speed']} / F={info['feed']}")
                elif mid == 'W1':
                    rows.append(f"W1: WoodWOP DU={_fmt(op.diameter)} (номер инструмента не задан)")
                if op.mode is DrillMode.THROUGH:
                    extra = float(mp.data.get('through_drill_extra', 1.0))
                    if mid == 'W1':
                        rows.append(f"W1: TI={_fmt(job.workpiece.thickness + extra)} мм")
                    elif mid in ('W3','W4','W5','W6'):
                        bottom = mp.data.get('coordinates',{}).get('z_zero') == 'material_bottom'
                        z = -extra if bottom else -(job.workpiece.thickness + extra)
                        rows.append(f"{mid}: Z={_fmt(z)}")
    return "<br>".join(rows)


class CamView(QGraphicsView):
    """Native Qt scene with screen-pixel hover picking (not hairline-item hover).

    Rendered strokes can be thinner than a pixel at Fit. QGraphicsItem's
    default shape is therefore unreliable for tooltips. Instead we keep an
    operation-level QPainterPath, map it into viewport coordinates, and test
    a 14-pixel-wide hit region independent of zoom. This does not alter the
    visible geometry or the machine toolpath.
    """

    HOVER_WIDTH_PX = 14.0

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self._dark = True
        self._has_scene = False
        self._hover_sources = []  # [(QPainterPath, html, inside_hit, priority)]
        self._hover_transform = None
        self._hover_regions = []
        self._hover_active = None
        self._operation_paths: dict[int, QPainterPath] = {}
        self._highlight_halo = None
        self._highlight_stroke = None
        self._highlighted_ids: frozenset[int] = frozenset()

    def set_dark(self, dark: bool):
        self._dark = dark

    def _invalidate_hit_cache(self):
        self._hover_transform = None
        self._hover_regions.clear()
        self._hover_active = None
        QToolTip.hideText()

    def fit_all(self):
        if self._has_scene and not self.scene().sceneRect().isEmpty():
            self.resetTransform()
            self.fitInView(self.scene().sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            self._invalidate_hit_cache()

    def zoom_in(self):
        self.scale(1.2, 1.2)
        self._invalidate_hit_cache()

    def zoom_out(self):
        self.scale(1 / 1.2, 1 / 1.2)
        self._invalidate_hit_cache()

    def wheelEvent(self, event):
        factor = 1.18 if event.angleDelta().y() > 0 else 1 / 1.18
        self.scale(factor, factor)
        self._invalidate_hit_cache()
        event.accept()

    @staticmethod
    def _path_from_segments(segs):
        path = QPainterPath()
        for seg in segs:
            path.moveTo(seg.start.x, -seg.start.y)
            if isinstance(seg, Line):
                path.lineTo(seg.end.x, -seg.end.y)
            else:
                # Preview-only discretization (no effect on exact NC arcs).
                sw = arc_signed_sweep(seg)
                n = max(16, int(abs(sw) * 50 / math.pi))
                a0 = math.atan2(seg.start.y - seg.center.y,
                                seg.start.x - seg.center.x)
                for i in range(1, n + 1):
                    a = a0 + sw * i / n
                    path.lineTo(seg.center.x + seg.radius * math.cos(a),
                                -(seg.center.y + seg.radius * math.sin(a)))
        return path

    def _add_path(self, path, pen, tooltip, *, filled_hit=False, priority=10):
        item = self.scene().addPath(path, pen)
        item.setZValue(priority)
        item.setToolTip(tooltip)
        # Cosmetic stroke remains legible at large and small zoom.
        if not path.isEmpty():
            self._hover_sources.append((path, tooltip, filled_hit, priority))
        return item

    def _screen_regions(self):
        transform = self.viewportTransform()
        if self._hover_transform is not None and self._hover_transform == transform:
            return self._hover_regions
        regions = []
        stroker = QPainterPathStroker()
        stroker.setWidth(self.HOVER_WIDTH_PX)
        stroker.setCapStyle(Qt.PenCapStyle.RoundCap)
        stroker.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        # Reverse tie-breaking (later operations win for coinciding contours).
        for number, (path, html, filled, priority) in enumerate(self._hover_sources):
            screen_path = transform.map(path)
            hit = stroker.createStroke(screen_path)
            if filled:
                hit = hit.united(screen_path)
            regions.append((hit, html, priority, number))
        regions.sort(key=lambda part: (part[2], part[3]), reverse=True)
        self._hover_transform = transform
        self._hover_regions = regions
        return regions

    def tooltip_at_viewport(self, pos: QPointF) -> str | None:
        """Pixel-tolerant picking, including concentric/overlapping drill holes."""
        hits = []
        for region, html, priority, _number in self._screen_regions():
            if not region.boundingRect().contains(pos) or not region.contains(pos):
                continue
            if priority == 0 and hits:
                continue  # An operation is more interesting than the stock edge.
            if priority >= 10 and hits and hits[0][0] == 0:
                hits.clear()
            if all(previous != html for _, previous in hits):
                hits.append((priority, html))
        if not hits:
            return None
        if len(hits) == 1:
            return hits[0][1]
        return (f'<b>Под курсором {len(hits)} операций</b><hr>'
                + '<hr>'.join(html for _, html in hits[:4])
                + (f'<br>... и ещё {len(hits)-4}' if len(hits) > 4 else ''))

    def mouseMoveEvent(self, event):
        # Let Qt manage pan gestures, but use our own enlarged hit regions.
        if not (event.buttons() & Qt.MouseButton.LeftButton):
            html = self.tooltip_at_viewport(event.position())
            if html != self._hover_active:
                self._hover_active = html
                if html:
                    QToolTip.showText(event.globalPosition().toPoint(), html, self.viewport())
                else:
                    QToolTip.hideText()
        else:
            if self._hover_active is not None:
                QToolTip.hideText()
                self._hover_active = None
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self._hover_active = None
        QToolTip.hideText()
        super().leaveEvent(event)

    def highlight_operations(self, operation_ids):
        """Highlight operation(s) without regenerating CAM data or resetting zoom.

        An independent overlay is used because changing the item's main pen
        would impact hit-testing and require repainting every CAD object.
        """
        ids = frozenset(operation_ids)
        self._highlighted_ids = ids
        if self._highlight_halo is None or self._highlight_stroke is None:
            return
        path = QPainterPath()
        for op_id in ids:
            geometry = self._operation_paths.get(op_id)
            if geometry is not None:
                path.addPath(geometry)
        visible = not path.isEmpty()
        for item in (self._highlight_halo, self._highlight_stroke):
            item.setPath(path)
            item.setVisible(visible)

    def draw_job(self, job, xy=IDENTITY, profile=None):
        sc = self.scene()
        self._invalidate_hit_cache()
        sc.clear()
        self._hover_sources.clear()
        self._operation_paths.clear()
        self._highlight_halo = None
        self._highlight_stroke = None
        c_work = QColor('#6a737d' if self._dark else '#7a7f87')
        c_mill = QColor('#5c9ded' if self._dark else '#245eb8')
        c_drill = QColor('#e5b566' if self._dark else '#b76b00')

        def cosmetic(color, width):
            pen = QPen(color)
            pen.setWidthF(width)
            pen.setCosmetic(True)
            return pen

        wp_tip = (f'<b>Заготовка</b><br>Материал: {job.workpiece.material}'
                  f'<br>Толщина: {_fmt(job.workpiece.thickness)} мм')
        self._add_path(self._path_from_segments(xy.segments(job.workpiece.geometry)),
                       cosmetic(c_work, 1.8), wp_tip, priority=0)

        for number, op in enumerate(job.operations, 1):
            tip = f'<b>Операция #{number}</b><br>' + _op_tooltip(op, job, profile)
            if isinstance(op, ContourMill):
                path = self._path_from_segments(xy.segments(op.geometry))
                self._add_path(path, cosmetic(c_mill, 1.8), tip)
                self._operation_paths[id(op)] = path
            elif isinstance(op, VerticalDrill):
                center = xy.point(Point(op.x, op.y))
                radius = op.diameter / 2.0
                path = QPainterPath()
                path.addEllipse(QPointF(center.x, -center.y), radius, radius)
                self._add_path(path, cosmetic(c_drill, 1.8), tip, filled_hit=True)
                self._operation_paths[id(op)] = path

        rect = sc.itemsBoundingRect().adjusted(-20, -20, 20, 20)
        sc.setSceneRect(rect)
        self._has_scene = bool(sc.items())
        self.fit_all()

        # Overlays are not CAM geometry and are not added to hover regions.
        # Both pens are cosmetic: 7/3 pixels at ANY zoom, including Fit.
        halo = QColor('#bc60ff' if self._dark else '#e9a2fa')
        halo.setAlpha(150)
        stroke = QColor('#d7ff7d' if self._dark else '#8d19ae')
        self._highlight_halo = sc.addPath(QPainterPath(), cosmetic(halo, 7.0))
        self._highlight_stroke = sc.addPath(QPainterPath(), cosmetic(stroke, 3.0))
        for item in (self._highlight_halo, self._highlight_stroke):
            item.setZValue(1000)
            item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            item.setVisible(False)
        self.highlight_operations(self._highlighted_ids)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GachiCAM v0.8.6 — W1 / W3 / W4 / W5 / W6 / KDT")
        self.resize(1480, 850)
        self.settings = QSettings("GachiCAM", "Prototype040")
        self.profiles = load_profiles()
        self.jobs: dict[str, object] = {}
        self.original_operations: dict[str, tuple] = {}
        self.current_path: str | None = None
        self._updating_ops = False
        self._updating_groups = False

        root = QWidget()
        self.setCentralWidget(root)
        main = QVBoxLayout(root)

        toolbar = QHBoxLayout()
        add_files = QPushButton("+ DXF")
        add_files.setProperty("kind", "primary")
        add_files.clicked.connect(self.add_files)
        add_folder = QPushButton("+ Папка")
        add_folder.setProperty("kind", "primary")
        add_folder.clicked.connect(self.add_folder)
        remove = QPushButton("Удалить")
        remove.clicked.connect(self.remove_current)
        clear = QPushButton("Очистить")
        clear.clicked.connect(self.clear_files)
        toolbar.addWidget(add_files)
        toolbar.addWidget(add_folder)
        toolbar.addWidget(remove)
        toolbar.addWidget(clear)
        library_button = QPushButton('⚙ Технологическая библиотека')
        library_button.setToolTip('Изменить инструменты, обороты и подачи W1/W3/W4/W5/W6; YAML хранится отдельно от программы')
        library_button.clicked.connect(self.open_technology_library)
        toolbar.addWidget(library_button)
        kdt_button=QPushButton('🔩 KDT XML')
        kdt_button.setToolTip('Открыть модуль KDT: XML, горизонтальная присадка и экспорт текущей очереди')
        kdt_button.clicked.connect(self.open_kdt)
        toolbar.addWidget(kdt_button)
        toolbar.addStretch(1)

        # Keep five machines on a dedicated second toolbar: no overflows on
        # modest Windows displays / high-DPI scaling.
        machine_toolbar = QHBoxLayout()
        machine_toolbar.addWidget(QLabel("Станки:"))
        self.w1 = QCheckBox("W1 — Weeke")
        self.w3 = QCheckBox("W3 — Beaver")
        self.w4 = QCheckBox("W4 — Beaver")
        self.w5 = QCheckBox("W5 — iNest")
        self.w6 = QCheckBox("W6 — Beaver")
        self.w1.setChecked(True)
        self.w5.setChecked(True)
        for cb in (self.w1,self.w3,self.w4,self.w5,self.w6):
            if cb not in (self.w1,self.w5):
                cb.setToolTip("Экспериментальный постпроцессор: проверяй T, Z, M-коды и упоры на стойке")
            machine_toolbar.addWidget(cb)
        machine_toolbar.addStretch(1)
        self.preview = QComboBox()
        self.preview.addItems(["DXF / Canonical", "W1 machine XY", "W3 machine XY", "W4 machine XY", "W5 machine XY", "W6 machine XY"])
        self.preview.currentIndexChanged.connect(self.redraw)
        machine_toolbar.addWidget(QLabel("Вид:"))
        machine_toolbar.addWidget(self.preview)

        self.theme = QComboBox()
        self.theme.addItems(["Gachi Dark", "Light"])
        self.theme.currentIndexChanged.connect(self.apply_theme)
        toolbar.addWidget(QLabel("Тема:"))
        toolbar.addWidget(self.theme)
        main.addLayout(toolbar)
        main.addLayout(machine_toolbar)

        split = QSplitter()

        # Left: batch queue + operation order.
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 4, 0)
        lv.addWidget(QLabel("Пакет DXF"))
        self.files = QListWidget()
        self.files.currentItemChanged.connect(self.file_selected)
        lv.addWidget(self.files, 2)
        lv.addWidget(QLabel("Порядок обработки"))
        self.operation_tabs = QTabWidget()

        # Group mode: one row represents ALL matching operations. Moving the
        # row moves the whole group atomically, not a single drill hole.
        group_page = QWidget()
        group_layout = QVBoxLayout(group_page)
        group_layout.setContentsMargins(2, 5, 2, 2)
        group_layout.addWidget(QLabel("Группы операций (drag & drop)"))
        self.groups = QListWidget()
        self.groups.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.groups.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.groups.model().rowsMoved.connect(self.groups_reordered)
        self.groups.currentItemChanged.connect(self._sync_scene_highlight)
        group_layout.addWidget(self.groups, 1)
        group_arrows = QHBoxLayout()
        group_first = QPushButton("⇧ В начало")
        group_first.setProperty("kind", "primary")
        group_first.clicked.connect(self.move_group_to_top)
        group_up = QPushButton("↑ Группа")
        group_down = QPushButton("↓ Группа")
        group_up.clicked.connect(lambda: self.move_group(-1))
        group_down.clicked.connect(lambda: self.move_group(1))
        group_arrows.addWidget(group_first)
        group_arrows.addWidget(group_up)
        group_arrows.addWidget(group_down)
        group_arrows.addStretch(1)
        group_layout.addLayout(group_arrows)
        self.operation_tabs.addTab(group_page, "Группы")

        # Detailed mode retains all v0.4 single-operation manual editing.
        op_page = QWidget()
        op_layout = QVBoxLayout(op_page)
        op_layout.setContentsMargins(2, 5, 2, 2)
        op_layout.addWidget(QLabel("Операции по отдельности (drag & drop)"))
        self.ops = QListWidget()
        self.ops.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.ops.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.ops.model().rowsMoved.connect(self.operations_reordered)
        self.ops.currentItemChanged.connect(self._sync_scene_highlight)
        op_layout.addWidget(self.ops, 1)
        op_buttons = QHBoxLayout()
        up = QPushButton("↑ Операция")
        down = QPushButton("↓ Операция")
        up.clicked.connect(lambda: self.move_operation(-1))
        down.clicked.connect(lambda: self.move_operation(1))
        op_buttons.addWidget(up)
        op_buttons.addWidget(down)
        op_buttons.addStretch(1)
        op_layout.addLayout(op_buttons)
        self.operation_tabs.addTab(op_page, "Операции")
        self.operation_tabs.setCurrentIndex(1)
        self.operation_tabs.currentChanged.connect(self._sync_scene_highlight)
        lv.addWidget(self.operation_tabs, 3)
        group_buttons = QHBoxLayout()
        group = QPushButton('Группы + маршрут')
        group.setToolTip('Сгруппировать отверстия по Ø/глубине/типу/режиму,\n'
                         'затем применить ближайшего соседа внутри каждой группы')
        group.setProperty("kind", "primary")
        group.clicked.connect(self.group_current_operations)
        optimize = QPushButton('Оптимизировать маршрут')
        optimize.setToolTip('Переставить только отверстия внутри текущих соседних групп.\n'
                            'Порядок групп и фрезеровок не менять.')
        optimize.clicked.connect(self.optimize_current_drills)
        reset = QPushButton('По DXF')
        reset.setToolTip('Вернуть исходную последовательность операций из DXF')
        reset.clicked.connect(self.reset_current_operations)
        group_buttons.addWidget(group, 1)
        group_buttons.addWidget(reset)
        lv.addLayout(group_buttons)
        lv.addWidget(optimize)
        left.setMinimumWidth(330)

        # Center: native Qt graphics.
        center = QWidget()
        cv = QVBoxLayout(center)
        cv.setContentsMargins(4, 0, 4, 0)
        zoom = QHBoxLayout()
        zoom.addWidget(QLabel("Графика: колесо мыши = zoom, ЛКМ/drag = pan"))
        zoom.addStretch(1)
        zin = QPushButton("+")
        zout = QPushButton("−")
        fit = QPushButton("Вписать")
        zin.clicked.connect(self.view_zoom_in)
        zout.clicked.connect(self.view_zoom_out)
        fit.clicked.connect(self.view_fit)
        zoom.addWidget(zout)
        zoom.addWidget(zin)
        zoom.addWidget(fit)
        cv.addLayout(zoom)
        self.view = CamView()
        cv.addWidget(self.view, 1)

        # Right: generation + diagnostics.
        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(4, 0, 0, 0)
        self.gen_current = QPushButton("Сгенерировать текущий")
        self.gen_current.setProperty("kind", "primary")
        self.gen_current.clicked.connect(self.generate_current)
        self.gen_current.setEnabled(False)
        self.gen_batch = QPushButton("⚡ Сгенерировать весь пакет")
        self.gen_batch.setProperty("kind", "primary")
        self.gen_batch.clicked.connect(self.generate_batch)
        self.gen_batch.setEnabled(False)
        rv.addWidget(self.gen_current)
        rv.addWidget(self.gen_batch)
        self.batch_auto_optimize = QCheckBox("Пакет: авто-группы + ближайший сосед")
        self.batch_auto_optimize.setChecked(True)
        self.batch_auto_optimize.setToolTip("Для DXF без ручной перестановки операций: сначала группы,\n"
                                            "затем оптимальный по эвристике маршрут внутри каждой группы.\n"
                                            "Ручную очередность не трогать.")
        rv.addWidget(self.batch_auto_optimize)
        rv.addWidget(QLabel("Диагностика"))
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        rv.addWidget(self.log, 1)
        right.setMinimumWidth(350)

        split.addWidget(left)
        split.addWidget(center)
        split.addWidget(right)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setStretchFactor(2, 0)
        main.addWidget(split, 1)

        self.kdt_dock=attach_kdt_dock(self,job_provider=self._current_kdt_job)
        self.kdt_dock.hide()  # KDT opens on demand and does not shrink the main drawing.
        self.theme.setCurrentIndex(int(self.settings.value("theme", 0)))
        self.apply_theme()

    def open_technology_library(self):
        try:
            dialog = TechnologyLibraryEditor(self)
        except Exception as exc:
            QMessageBox.critical(self, 'Библиотека', str(exc))
            return
        if dialog.exec():
            # Tooltips, scene previews and the next generation must use the
            # same reloaded library. Semantic Jobs themselves remain unchanged.
            self.profiles = load_profiles()
            _known_profiles_for_tooltips.cache_clear()
            self.redraw()
            self.log.append('\n✓ Технологическая библиотека сохранена. Новые режимы будут применены при генерации.')

    # ---------- UI helpers ----------
    def open_kdt(self):
        self.kdt_dock.show()
        self.kdt_dock.raise_()

    def _current_kdt_job(self):
        if self.current_path is None:
            return None
        return self.jobs.get(self.current_path)

    def apply_theme(self):
        dark = self.theme.currentIndex() == 0
        self.setStyleSheet(DARK if dark else LIGHT)
        self.view.set_dark(dark)
        self.settings.setValue("theme", self.theme.currentIndex())
        self.redraw()

    def selected_machines(self):
        mids = []
        if self.w1.isChecked():
            mids.append("W1")
        for mid in ('W3','W4','W5','W6'):
            if getattr(self,mid.lower()).isChecked():
                mids.append(mid)
        return mids

    def view_zoom_in(self):
        self.view.zoom_in()

    def view_zoom_out(self):
        self.view.zoom_out()

    def view_fit(self):
        self.view.fit_all()

    # ---------- batch queue ----------
    def add_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Добавить DXF", "", "DXF (*.dxf)")
        self._enqueue(files)

    def add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Добавить все DXF из папки")
        if not folder:
            return
        paths = sorted(str(p) for p in Path(folder).glob("*.dxf"))
        self._enqueue(paths)

    def _enqueue(self, paths):
        existing = {self.files.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.files.count())}
        first_new = None
        for raw in paths:
            p = str(Path(raw).resolve())
            if p in existing:
                continue
            item = QListWidgetItem(Path(p).name)
            item.setToolTip(p)
            item.setData(Qt.ItemDataRole.UserRole, p)
            self.files.addItem(item)
            existing.add(p)
            if first_new is None:
                first_new = item
        self.gen_batch.setEnabled(self.files.count() > 0)
        if first_new is not None:
            self.files.setCurrentItem(first_new)

    def remove_current(self):
        row = self.files.currentRow()
        if row < 0:
            return
        item = self.files.takeItem(row)
        p = item.data(Qt.ItemDataRole.UserRole)
        self.jobs.pop(p, None)
        self.original_operations.pop(p, None)
        if self.files.count():
            self.files.setCurrentRow(min(row, self.files.count() - 1))
        else:
            self._set_no_job()

    def clear_files(self):
        self.files.clear()
        self.jobs.clear()
        self.original_operations.clear()
        self._set_no_job()

    def _set_no_job(self):
        self.current_path = None
        self.ops.clear()
        self.groups.clear()
        self.view.scene().clear()
        self.log.clear()
        self.view._operation_paths.clear()
        self.view._highlight_halo = None
        self.view._highlight_stroke = None
        self.view._highlighted_ids = frozenset()
        self.gen_current.setEnabled(False)
        self.gen_batch.setEnabled(self.files.count() > 0)

    # ---------- job / operations ----------
    def file_selected(self, current, previous=None):
        if current is None:
            self._set_no_job()
            return
        p = current.data(Qt.ItemDataRole.UserRole)
        self.current_path = p
        try:
            job = self.jobs.get(p)
            if job is None:
                job = load_job(p)
                self.jobs[p] = job
                self.original_operations[p] = job.operations
            self._show_job(job, preserve_selection=False)
            current.setText(Path(p).name)
        except Exception as exc:
            current.setText("✗ " + Path(p).name)
            self.log.setPlainText(f"Ошибка DXF:\n{exc}")
            self.gen_current.setEnabled(False)
            QMessageBox.critical(self, "DXF error", f"{Path(p).name}\n\n{exc}")

    def _group_description(self, op, count: int) -> str:
        if isinstance(op, VerticalDrill):
            kind = (f"BLIND {_fmt(float(op.depth))} мм"
                    if op.mode is DrillMode.BLIND else "THROUGH")
            mode = f" · {op.plunge_mode.value}" if op.plunge_mode else ""
            return f"DRILL Ø{_fmt(op.diameter)} · {kind}{mode}  —  {count} шт."
        if isinstance(op, ContourMill):
            return f"MILL Ø{_fmt(op.diameter)}  —  {count} контур(ов)"
        return f"{type(op).__name__} — {count} шт."

    @staticmethod
    def _group_key_from_item(item):
        if item is None:
            return None
        value = item.data(Qt.ItemDataRole.UserRole)
        return tuple(value) if isinstance(value, (tuple, list)) else value

    def _selected_operation_ids(self):
        if not self.current_path:
            return frozenset()
        job = self.jobs.get(self.current_path)
        if job is None:
            return frozenset()
        if self.operation_tabs.currentIndex() == 0:
            key = self._group_key_from_item(self.groups.currentItem())
            members = operation_groups(job.operations).get(key, ())
            return frozenset(id(op) for op in members)
        current = self.ops.currentItem()
        if current is None:
            return frozenset()
        selected_id = current.data(Qt.ItemDataRole.UserRole)
        return frozenset((selected_id,)) if any(id(op) == selected_id for op in job.operations) else frozenset()

    def _sync_scene_highlight(self, *args):
        if self._updating_ops or self._updating_groups:
            return
        self.view.highlight_operations(self._selected_operation_ids())

    def _refresh_group_list(self, job):
        self._updating_groups = True
        try:
            self.groups.clear()
            for index, (key, members) in enumerate(operation_groups(job.operations).items(), 1):
                item = QListWidgetItem(f"{index:02d}. {self._group_description(members[0], len(members))}")
                item.setData(Qt.ItemDataRole.UserRole, key)
                item.setToolTip(
                    f"{len(members)} операций; перетащи строку целиком, чтобы изменить порядок.\n"
                    f"Слои: {', '.join(dict.fromkeys(op.layer for op in members))}"
                )
                self.groups.addItem(item)
        finally:
            self._updating_groups = False

    def groups_reordered(self, *args):
        if self._updating_groups or not self.current_path:
            return
        job = self.jobs.get(self.current_path)
        if job is None:
            return
        # Qt may roundtrip Python tuples through QVariant as Python lists.
        keys = []
        for row in range(self.groups.count()):
            data = self.groups.item(row).data(Qt.ItemDataRole.UserRole)
            keys.append(tuple(data) if isinstance(data, (tuple, list)) else data)
        try:
            ordered = reorder_operation_groups(job.operations, keys)
        except ValueError as exc:
            # The drag/drop model may still be emitting rowsMoved. Defer
            # rebuilding the list until Qt finishes processing the drop.
            path = self.current_path
            QTimer.singleShot(0, lambda: self._refresh_if_current(path))
            QMessageBox.warning(self, "Порядок групп", str(exc))
            return
        path = self.current_path
        self.jobs[path] = replace(job, operations=ordered)
        # Never clear/rebuild the source QListWidget while its model is in
        # rowsMoved signal emission: that can break an internal Qt drag/drop.
        QTimer.singleShot(0, lambda: self._refresh_if_current(path))

    def _refresh_if_current(self, path):
        if path == self.current_path and path in self.jobs:
            self._show_job(self.jobs[path])

    def move_group(self, delta):
        row = self.groups.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.groups.count():
            return
        item = self.groups.takeItem(row)
        self.groups.insertItem(target, item)
        self.groups.setCurrentRow(target)
        self.groups_reordered()

    def move_group_to_top(self):
        row = self.groups.currentRow()
        if row <= 0:
            return
        item = self.groups.takeItem(row)
        self.groups.insertItem(0, item)
        self.groups.setCurrentRow(0)
        self.groups_reordered()

    def _show_job(self, job, *, preserve_selection=True):
        # Keep active selection through reorder/rebuild, but NOT when changing DXF.
        op_id = (self.ops.currentItem().data(Qt.ItemDataRole.UserRole)
                 if preserve_selection and self.ops.currentItem() else None)
        group_key = (self._group_key_from_item(self.groups.currentItem())
                     if preserve_selection and self.groups.currentItem() else None)
        self._updating_ops = True
        self.ops.clear()
        for i, op in enumerate(job.operations, 1):
            item = QListWidgetItem(f"{i:02d}. {_op_title(op)}")
            item.setData(Qt.ItemDataRole.UserRole, id(op))
            item.setToolTip(_op_tooltip(op, job, self._preview_profile()))
            self.ops.addItem(item)
        if op_id is not None:
            for i in range(self.ops.count()):
                if self.ops.item(i).data(Qt.ItemDataRole.UserRole) == op_id:
                    self.ops.setCurrentRow(i)
                    break
        self._updating_ops = False
        self._refresh_group_list(job)
        if group_key is not None:
            self._updating_groups = True
            try:
                for i in range(self.groups.count()):
                    if self._group_key_from_item(self.groups.item(i)) == group_key:
                        self.groups.setCurrentRow(i)
                        break
            finally:
                self._updating_groups = False
        self.gen_current.setEnabled(True)
        self._write_job_log(job)
        self.redraw()

    def _write_job_log(self, job):
        mills = sum(isinstance(o, ContourMill) for o in job.operations)
        drills = sum(isinstance(o, VerticalDrill) for o in job.operations)
        text = [
            "GachiCAM v0.8",
            "",
            f"Файл: {job.source.name}",
            f"Материал: {job.workpiece.material}",
            f"Толщина: {_fmt(job.workpiece.thickness)} mm",
            f"Фрезерных операций: {mills}",
            f"Сверлений: {drills}",
            f"Всего операций: {len(job.operations)}",
            "",
            f"Групп операций подряд: {group_switch_count(job.operations)}",
            "Группы + маршрут = сортировка по инструменту и ближайшему соседу.",
            "Оптимизировать маршрут = переставить отверстия ВНУТРИ групп.",
            "Вкладка «Группы»: целые блоки drag & drop / стрелками.",
            "Вкладка «Операции»: ручной порядок по одному отверстию.",
            "По DXF = восстановить исходный порядок.",
            "Выдели операцию или группу — увидишь её подсветку на чертеже.",
            "Наведи мышь рядом с контуром или на отверстие для справки.",
        ]
        if job.diagnostics:
            text += ["", "Диагностика:"] + ["⚠ " + x for x in job.diagnostics]
        self.log.setPlainText("\n".join(text))

    def operations_reordered(self, *args):
        if self._updating_ops or not self.current_path:
            return
        job = self.jobs.get(self.current_path)
        if not job:
            return
        by_id = {id(op): op for op in job.operations}
        ordered = []
        for row in range(self.ops.count()):
            key = self.ops.item(row).data(Qt.ItemDataRole.UserRole)
            if key in by_id:
                ordered.append(by_id[key])
        if len(ordered) != len(job.operations):
            return
        job = replace(job, operations=tuple(ordered))
        self.jobs[self.current_path] = job
        # Renumber labels without recreating items (which would disturb dragging).
        self._updating_ops = True
        for i, op in enumerate(job.operations, 1):
            self.ops.item(i - 1).setText(f"{i:02d}. {_op_title(op)}")
        self._updating_ops = False
        self._refresh_group_list(job)
        self._write_job_log(job)
        self.redraw()

    def move_operation(self, delta):
        row = self.ops.currentRow()
        target = row + delta
        if row < 0 or target < 0 or target >= self.ops.count():
            return
        item = self.ops.takeItem(row)
        self.ops.insertItem(target, item)
        self.ops.setCurrentRow(target)
        self.operations_reordered()

    def group_current_operations(self):
        """One-click stable grouping; the same reordered Job goes to both NC writers."""
        if not self.current_path or self.current_path not in self.jobs:
            return
        job = self.jobs[self.current_path]
        old = group_switch_count(job.operations)
        old_travel = drill_travel_length(job.operations)
        ordered = group_and_optimize_drills(job.operations)
        new_travel = drill_travel_length(ordered)
        new = group_switch_count(ordered)
        self.jobs[self.current_path] = replace(job, operations=ordered)
        self._show_job(self.jobs[self.current_path])
        self.operation_tabs.setCurrentIndex(0)
        if self.groups.count():
            self.groups.setCurrentRow(0)
        self.log.append(f"\nГруппы: {old} → {new}. "
                        f"Переходы сверла (оценка): {old_travel:.1f} → {new_travel:.1f} мм. "
                        "Маршрут внутри групп — ближайший сосед.")

    def optimize_current_drills(self):
        """Keep manually arranged group order; re-route only drill runs."""
        if not self.current_path or self.current_path not in self.jobs:
            return
        job = self.jobs[self.current_path]
        before = drill_travel_length(job.operations)
        ordered = optimize_drill_runs(job.operations)
        after = drill_travel_length(ordered)
        self.jobs[self.current_path] = replace(job, operations=ordered)
        self._show_job(self.jobs[self.current_path])
        self.log.append(f"\nМаршрут сверлений: {before:.1f} → {after:.1f} мм "
                        "(приближённая оценка перемещений). Группы не переставлены.")

    def reset_current_operations(self):
        """Return to the exact original DXF order, without reopening the file."""
        if not self.current_path or self.current_path not in self.jobs:
            return
        original = self.original_operations.get(self.current_path)
        if original is None:
            return
        self.jobs[self.current_path] = replace(self.jobs[self.current_path],
                                               operations=original)
        self._show_job(self.jobs[self.current_path])
        self.operation_tabs.setCurrentIndex(1)
        self.log.append("\nВосстановлена исходная очередность из DXF.")

    # ---------- preview ----------
    def _preview_profile(self):
        idx = self.preview.currentIndex()
        if idx == 0: return None
        return self.profiles[('W1','W3','W4','W5','W6')[idx-1]]

    def redraw(self):
        if not self.current_path:
            return
        job = self.jobs.get(self.current_path)
        if not job:
            return
        profile = self._preview_profile()
        if profile:
            xy = transform_from_profile(profile.data, job.workpiece.geometry)
        else:
            xy = IDENTITY
        self.view.draw_job(job, xy, profile)
        self._sync_scene_highlight()
        # Refresh operation-list tooltips for selected machine preview.
        for i, op in enumerate(job.operations):
            if i < self.ops.count():
                self.ops.item(i).setToolTip(_op_tooltip(op, job, profile))

    # ---------- generation ----------
    def _choose_output(self):
        start = Path(self.current_path).parent if self.current_path else Path.cwd()
        return QFileDialog.getExistingDirectory(self, "Папка для программ", str(start))

    def _confirm_experimental(self, mids):
        experimental = [mid for mid in mids if self.profiles[mid].data.get('experimental')]
        if not experimental: return True
        answer = QMessageBox.warning(
            self, 'Экспериментальные станки',
            'Выбраны экспериментальные постпроцессоры: ' + ', '.join(experimental) +
            '\n\nПо архиву подтверждены форматы, но НЕ проверены на реальных стойках: '
            'таблицы инструментов, упоры, безопасные отходы, некоторые M-коды и подводы. '
            'Проверь соответствия T/Ø в библиотеке и сделай симуляцию и сухой прогон.\n\n'
            'Сгенерировать файлы для проверки?',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return answer == QMessageBox.StandardButton.Yes

    def generate_current(self):
        if not self.current_path or self.current_path not in self.jobs:
            return
        mids = self.selected_machines()
        if not mids:
            QMessageBox.warning(self, "GachiCAM", "Выбери хотя бы один станок")
            return
        if not self._confirm_experimental(mids):
            return
        out = self._choose_output()
        if not out:
            return
        try:
            files = generate_job(self.jobs[self.current_path], out, mids)
            self.log.append("\nGenerated:")
            for k, v in files.items():
                self.log.append(f"✓ {k}: {v}")
            QMessageBox.information(self, "GachiCAM", "Готово:\n" + "\n".join(str(v) for v in files.values()))
        except Exception as exc:
            QMessageBox.critical(self, "Generation error", str(exc))

    def generate_batch(self):
        if not self.files.count():
            return
        mids = self.selected_machines()
        if not mids:
            QMessageBox.warning(self, "GachiCAM", "Выбери хотя бы один станок")
            return
        if not self._confirm_experimental(mids):
            return
        out = self._choose_output()
        if not out:
            return

        progress = QProgressDialog("Обработка DXF...", "Отмена", 0, self.files.count(), self)
        progress.setWindowTitle("GachiCAM batch")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        ok = 0
        failed = []
        generated = []

        for i in range(self.files.count()):
            if progress.wasCanceled():
                break
            item = self.files.item(i)
            p = item.data(Qt.ItemDataRole.UserRole)
            progress.setLabelText(f"[{i+1}/{self.files.count()}] {Path(p).name}")
            progress.setValue(i)
            QApplication.processEvents()
            try:
                job = self.jobs.get(p)
                if job is None:
                    job = load_job(p)
                    self.jobs[p] = job
                    self.original_operations[p] = job.operations
                original = self.original_operations.get(p)
                if (self.batch_auto_optimize.isChecked()
                        and (original is None or job.operations == original)):
                    # Untouched DXF -> optimized automatically; keep all
                    # explicitly edited operation/group orders intact.
                    job = replace(job, operations=group_and_optimize_drills(job.operations))
                    self.jobs[p] = job
                files = generate_job(job, out, mids)
                generated.extend(files.values())
                item.setText("✓ " + Path(p).name)
                ok += 1
            except Exception as exc:
                item.setText("✗ " + Path(p).name)
                failed.append((Path(p).name, str(exc)))

        progress.setValue(self.files.count())
        if self.current_path and self.current_path in self.jobs:
            self._show_job(self.jobs[self.current_path])
        lines = [f"\nBatch: успешно {ok}, ошибок {len(failed)}"]
        for name, err in failed:
            lines.append(f"✗ {name}: {err}")
        self.log.append("\n".join(lines))
        msg = f"Готово: {ok}\nОшибок: {len(failed)}\nПапка: {out}"
        if failed:
            msg += "\n\nОшибки:\n" + "\n".join(f"{n}: {e}" for n, e in failed[:8])
        QMessageBox.information(self, "GachiCAM batch", msg)
