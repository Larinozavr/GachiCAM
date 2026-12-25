"""Optional stand-alone KDT review UI or embedded QWidget for existing GachiCAM."""
from pathlib import Path
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QPen, QBrush, QPainter
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QFileDialog, QTextEdit, QGraphicsView, QGraphicsScene,
    QGraphicsEllipseItem, QMessageBox, QSplitter, QInputDialog, QComboBox)
from .xmlio import load, resolved
from .model import TYPES
from .dxf import from_dxf,to_preview_dxf
from .xmlio import save
from .audit import audit,save_csv

class ZoomView(QGraphicsView):
    def wheelEvent(self,event):
        factor=1.15 if event.angleDelta().y()>0 else 1/1.15
        self.scale(factor,factor)
        event.accept()

class KDTWidget(QWidget):
    """Dockable component: a GachiCAM host may add this as a tab or dock."""
    def __init__(self,parent=None, job_provider=None):
        super().__init__(parent)
        self.program=None
        self.job_provider=job_provider
        self.setWindowTitle('GachiCAM · KDT XML')
        root=QVBoxLayout(self)
        controls=QHBoxLayout()
        for text,action in [('Открыть XML',self.open_xml),('Отчёт по архиву',self.make_audit),
                            ('DXF → KDT XML',self.convert_dxf),('XML → DXF',self.preview_export)]:
            b=QPushButton(text);b.clicked.connect(action);controls.addWidget(b)
        root.addLayout(controls)
        if self.job_provider is not None:
            queue_controls=QHBoxLayout()
            self.export_queue_button=QPushButton('Текущая очередь → KDT XML')
            self.export_queue_button.setToolTip('Экспортировать текущий упорядоченный Job. Только вертикальные отверстия; для GC_HDRILL и VD_BACK используй DXF → KDT XML.')
            self.export_queue_button.clicked.connect(self.export_current_queue)
            queue_controls.addWidget(self.export_queue_button)
            queue_controls.addWidget(QLabel('Сторона:'))
            self.export_face=QComboBox()
            self.export_face.addItem('Верх / TOP','TOP')
            self.export_face.addItem('Низ / BACK','BACK')
            queue_controls.addWidget(self.export_face)
            root.addLayout(queue_controls)
        split=QSplitter(Qt.Orientation.Horizontal)
        self.view=ZoomView();self.view.setRenderHint(QPainter.RenderHint.Antialiasing,True)
        self.scene=QGraphicsScene(self);self.view.setScene(self.scene)
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.view.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        split.addWidget(self.view)
        self.info=QTextEdit();self.info.setReadOnly(True);self.info.setMaximumWidth(350)
        split.addWidget(self.info);root.addWidget(split)
        # Inherit host application theme (no independent conflicting dark stylesheet).

    def wheelEvent(self,e):
        if self.view.underMouse():
            self.view.scale(1.15 if e.angleDelta().y()>0 else 1/1.15,
                            1.15 if e.angleDelta().y()>0 else 1/1.15)
        else:super().wheelEvent(e)

    def _draw(self,p):
        self.scene.clear()
        # Y up in DXF. GraphicsView Y down; invert via map below.
        panel=p.panel
        self.scene.addRect(0,0,panel.length,panel.width,QPen(QColor('#899bb0'),1.5))
        counts={}
        for i,op in enumerate(p.operations,1):
            counts[op.type_no]=counts.get(op.type_no,0)+1
            if op.type_no in (1,8):
                try:
                    x=resolved(op,panel,'X1');y=resolved(op,panel,'Y1');dia=resolved(op,panel,'Diameter')
                    item=QGraphicsEllipseItem(x-dia/2,panel.width-y-dia/2,dia,dia)
                    item.setPen(QPen(QColor('#37d5a3' if op.type_no==1 else '#b28cff'),2))
                    item.setToolTip(f'CAD #{i} · {TYPES[op.type_no]}\nX={x}, Y={y}, Ø{dia}, depth={op.fields.get("Depth")}')
                    self.scene.addItem(item)
                except Exception:pass
            if op.type_no==2:
                try:
                    x=resolved(op,panel,'X1');y=resolved(op,panel,'Y1')
                    item=QGraphicsEllipseItem(x-3,panel.width-y-3,6,6)
                    item.setPen(QPen(QColor('#f6c66e'),1))
                    item.setToolTip(f'CAD #{i}: horizontal, Quadrant={op.fields.get("Quadrant")}\nZ={op.fields.get("Z1")} Ø{op.fields.get("Diameter")}')
                    self.scene.addItem(item)
                except Exception:pass
        self.scene.setSceneRect(-10,-10,panel.length+20,panel.width+20)
        self.view.fitInView(self.scene.sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)
        self.info.setPlainText(f'Деталь: {panel.name}\nРазмер: {panel.length:g} × {panel.width:g} × {panel.thickness:g} мм'
                               f'\nСистема координат: {panel.coordinate_system}\nОпераций: {len(p.operations)}\n\n' +
                               '\n'.join(f'{TYPES[t]}: {count}' for t,count in sorted(counts.items())))

    def open_xml(self):
        path,_=QFileDialog.getOpenFileName(self,'KDT XML','','KDT XML (*.xml)')
        if not path:return
        try:self.program=load(path);self._draw(self.program)
        except Exception as ex:QMessageBox.critical(self,'Ошибка XML',str(ex))

    def make_audit(self):
        path,_=QFileDialog.getOpenFileName(self,'Архив KDT','','ZIP (*.zip);;XML (*.xml)')
        if not path:return
        dest,_=QFileDialog.getSaveFileName(self,'CSV-отчёт','kdt_audit.csv','CSV (*.csv)')
        if not dest:return
        try:
            rows,totals,issues=audit(path);save_csv(rows,dest)
            QMessageBox.information(self,'Готово',f'Файлов: {len(rows)}; операций: {sum(totals.values())}\nСомнительных Quadrant: {len(issues)}')
        except Exception as ex:QMessageBox.critical(self,'Ошибка',str(ex))

    def convert_dxf(self):
        path,_=QFileDialog.getOpenFileName(self,'GachiCAM DXF','','DXF (*.dxf)')
        if not path:return
        # Ask explicitly rather than infer which breakthrough depth the machine expects.
        value,ok=QInputDialog.getDouble(self,'Сквозное сверление',
                 'Дополнительный выход сверла за нижнюю поверхность, мм\n(применяется только к VD_T; подтвердить по KDT):',
                 0.0,0,20,2)
        if not ok:return
        target,_=QFileDialog.getSaveFileName(self,'Сохранить KDT XML',str(Path(path).with_suffix('.xml')),'XML (*.xml)')
        if not target:return
        try:
            p=from_dxf(path,through_extra=value);save(p,target)
            self.program=p;self._draw(p)
            QMessageBox.information(self,'Экспортирован KDT XML','Для проверки в ПО стойки — не запускать без верификации настроек!')
        except Exception as ex:QMessageBox.critical(self,'Экспорт не выполнен',str(ex))

    def export_current_queue(self):
        """Export GachiCAM's edited Job, preserving its actual operation order."""
        try:
            from .gachi_job import from_gachicam_job
            job=self.job_provider() if self.job_provider else None
            if job is None:
                QMessageBox.information(self,'KDT','Сначала выбери DXF в основной очереди')
                return
            from gachicam.domain.model import VerticalDrill, DrillMode
            through=any(isinstance(op,VerticalDrill) and op.mode is DrillMode.THROUGH
                        for op in job.operations)
            extra=None
            if through:
                extra,ok=QInputDialog.getDouble(self,'Сквозное сверление',
                    'Выход за нижнюю поверхность, мм (подтвердить по KDT):',
                    0.0,0,20,2)
                if not ok:return
            face=self.export_face.currentData()
            program=from_gachicam_job(job,through_extra=extra,face=face)
            path,_=QFileDialog.getSaveFileName(self,'KDT XML из текущей очереди',
                str(job.source.with_name(job.source.stem+'_KDT.xml')),'KDT XML (*.xml)')
            if not path:return
            save(program,path)
            self.program=program
            self._draw(program)
            QMessageBox.information(self,'KDT XML сохранён',
                'Очередность сохранена. Перед запуском проверь координаты и сторону в родном ПО KDT!')
        except Exception as exc:
            QMessageBox.critical(self,'Экспорт KDT не выполнен',str(exc))

    def preview_export(self):
        if self.program is None:
            QMessageBox.information(self,'Нет данных','Сначала открой XML')
            return
        path,_=QFileDialog.getSaveFileName(self,'Диагностический DXF','kdt_preview.dxf','DXF (*.dxf)')
        if not path:return
        try:to_preview_dxf(self.program,path)
        except Exception as ex:QMessageBox.critical(self,'Ошибка',str(ex))

def main():
    import sys
    app=QApplication(sys.argv)
    w=KDTWidget();w.resize(1200,740);w.show()
    return app.exec()

if __name__=='__main__':raise SystemExit(main())
