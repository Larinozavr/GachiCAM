"""Native PyQt technology library editor; never modifies machine geometry."""
from __future__ import annotations

from copy import deepcopy

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QMessageBox, QPushButton,
    QTabWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from gachicam.library.store import LibraryError, default_library, load_library, save_library


MILL_COLUMNS = {
    'W1': [('slot','T / шпиндель'),('diameter','Ø, мм'),('materials','Материалы через запятую')],
    'W5': [('slot','T / шпиндель'),('diameter','Ø, мм'),('materials','Материалы через запятую')],
    'W3': [('slot','T / шпиндель'),('diameter','Ø, мм'),('materials','Материалы через запятую')],
    'W4': [('slot','T / шпиндель'),('diameter','Ø, мм'),('materials','Материалы через запятую')],
    'W6': [('slot','T / шпиндель'),('diameter','Ø, мм'),('materials','Материалы через запятую')],

}
DRILL_COLUMNS = [('diameter','Ø, мм'),('slot','T / шпиндель')]
CUT_COLUMNS = {
    'W1': [('slot','T'),('material','Материал'),('feed_first','Первый проход, м/мин'),('feed_finish','Остальные, м/мин')],
    'W5': [('slot','T'),('material','Материал'),('speed','S, об/мин'),('feed','F XY, мм/мин'),('plunge','F Z, мм/мин')],
    'W3': [('slot','T'),('material','Материал'),('speed','S, об/мин'),('feed','F XY, мм/мин'),('plunge','F Z, мм/мин')],
    'W4': [('slot','T'),('material','Материал'),('speed','S, об/мин'),('feed','F XY, мм/мин'),('plunge','F Z, мм/мин')],
    'W6': [('slot','T'),('material','Материал'),('speed','S, об/мин'),('feed','F XY, мм/мин'),('plunge','F Z, мм/мин')],

}
MATERIAL_COLUMNS = [('code','Код в DXF'),('name','Название')]
DRILL_CUT_COLUMNS = [('diameter','Ø, мм'),('speed','S, об/мин'),('feed','F, мм/мин')]


class _EditorTable(QWidget):
    def __init__(self, columns, rows=None, *, editable=True):
        super().__init__()
        self.columns=columns
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,3,0,0)
        self.table=QTableWidget()
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels([label for _,label in columns])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table,1)
        buttons=QHBoxLayout()
        self.add=QPushButton('+ Запись')
        self.remove=QPushButton('− Удалить выбранную')
        self.add.setEnabled(editable)
        self.remove.setEnabled(editable)
        self.add.clicked.connect(lambda:self.append({}))
        self.remove.clicked.connect(self._remove_selected)
        buttons.addWidget(self.add); buttons.addWidget(self.remove); buttons.addStretch(1)
        layout.addLayout(buttons)
        self.fill(rows or [])

    def fill(self,rows):
        self.table.setRowCount(0)
        for row in rows:
            self.append(row)

    def append(self,row):
        index=self.table.rowCount()
        self.table.insertRow(index)
        for col,(key,_) in enumerate(self.columns):
            value=row.get(key,'')
            if isinstance(value,list): value=', '.join(str(x) for x in value)
            self.table.setItem(index,col,QTableWidgetItem(str(value)))
        self.table.setCurrentCell(index,0)

    def _remove_selected(self):
        selected=sorted({index.row() for index in self.table.selectedIndexes()},reverse=True)
        for row in selected:
            self.table.removeRow(row)

    def read(self):
        rows=[]
        for i in range(self.table.rowCount()):
            record={}
            for j,(key,_) in enumerate(self.columns):
                item=self.table.item(i,j)
                raw=item.text().strip() if item else ''
                if key=='materials':
                    record[key]=[v.strip().upper() for v in raw.split(',') if v.strip()]
                elif key in ('material','code'):
                    record[key]=raw.upper()
                elif key=='name':
                    record[key]=raw
                elif key=='slot':
                    record[key]=int(raw)
                elif key in ('diameter','feed_first','feed_finish','length_factor'):
                    number=float(raw.replace(',','.'))
                    record[key]=int(number) if key != 'diameter' and number.is_integer() else number
                else:
                    record[key]=int(raw)
            rows.append(record)
        return rows


class TechnologyLibraryEditor(QDialog):
    """Staged editing: Cancel discards, Save validates ALL machines before write."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setWindowTitle('GachiCAM · Технологическая библиотека')
        self.resize(1020,680)
        self.lib=load_library().copy()
        self.current_mid='W5'
        layout=QVBoxLayout(self)
        heading=QLabel('Инструменты отдельно от режимов резания. Сохранённые настройки используются при следующей генерации.')
        heading.setWordWrap(True)
        layout.addWidget(heading)
        self.path_info=QLabel(f'Пользовательские файлы: {self.lib.directory}')
        self.path_info.setWordWrap(True)
        self.path_info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.path_info)
        row=QHBoxLayout()
        row.addWidget(QLabel('Станок:'))
        self.machine=QComboBox()
        self.machine.addItems(['W5','W1','W3','W4','W6'])
        self.machine.currentTextChanged.connect(self._change_machine)
        row.addWidget(self.machine)
        row.addStretch(1)
        restore=QPushButton('Восстановить заводские для станка')
        restore.clicked.connect(self._restore_machine)
        row.addWidget(restore)
        restore_materials=QPushButton('Заводские материалы')
        restore_materials.clicked.connect(self._restore_materials)
        row.addWidget(restore_materials)
        layout.addLayout(row)
        self.tabs=QTabWidget()
        layout.addWidget(self.tabs,1)
        self.tables={}
        self._render_machine('W5')
        self.hint=QLabel('W1: фрезеровочные подачи в м/мин (WoodWOP). W3/W4/W5/W6: в мм/мин. Неизвестные сверла добавляются только после проверки T. '\
            'Подводы v0.8 пока только сохраняются в библиотеку: реальная генерация подводов — в v0.9.')
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        actions=QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        actions.button(QDialogButtonBox.StandardButton.Save).setText('Сохранить библиотеку')
        actions.button(QDialogButtonBox.StandardButton.Cancel).setText('Отмена')
        actions.accepted.connect(self._save)
        actions.rejected.connect(self.reject)
        layout.addWidget(actions)

    def _render_machine(self,mid):
        self.tabs.clear()
        t=self.lib.tools['machines'][mid]
        p=self.lib.presets['machines'][mid]
        self.tables={
            'mills':_EditorTable(MILL_COLUMNS[mid],t['mills']),
            'drills':_EditorTable(DRILL_COLUMNS,t['drills'],editable=mid!='W1'),
            'milling':_EditorTable(CUT_COLUMNS[mid],p['milling']),
            'drilling':_EditorTable(DRILL_CUT_COLUMNS,p['drilling'],editable=mid!='W1'),
        }
        for key,title in [('mills','Физические фрезы'),('drills','Физические свёрла'),
                          ('milling','Пресеты фрезеровки'),('drilling','Пресеты сверления')]:
            self.tabs.addTab(self.tables[key],title)
        lead_page=QWidget()
        form=QFormLayout(lead_page)
        self.lead_select={};self.lead_factor={}
        for end,label in [('lead_in','Подвод'),('lead_out','Отвод')]:
            combo=QComboBox()
            combo.addItem('Продолжение контура','contour_extension')
            combo.addItem('Боковой (план v0.9)','side')
            combo.addItem('Вертикальный (план v0.9)','vertical')
            value=p[end]
            for i in range(combo.count()):
                if combo.itemData(i)==value['strategy']: combo.setCurrentIndex(i)
            num=QDoubleSpinBox()
            num.setRange(0.1,20)
            num.setDecimals(2)
            num.setSingleStep(0.5)
            num.setSuffix(' × D')
            num.setValue(float(value['length_factor']))
            form.addRow(label+' · стратегия',combo)
            form.addRow(label+' · длина',num)
            self.lead_select[end]=combo;self.lead_factor[end]=num
        note=QLabel('Настройки сохраняются, но до появления LeadInOutStrategy в v0.9 НЕ влияют на MPR/NC. '
                    'По умолчанию 3×D для продолжения контура.')
        note.setWordWrap(True)
        form.addRow(note)
        self.tabs.addTab(lead_page,'Подвод / отвод · v0.9')
        self.materials_table=_EditorTable(MATERIAL_COLUMNS,self.lib.materials['materials'])
        self.tabs.addTab(self.materials_table,'Материалы · общие')

    def _capture(self):
        t=self.lib.tools['machines'][self.current_mid]
        p=self.lib.presets['machines'][self.current_mid]
        self.lib.materials['materials']=self.materials_table.read()
        t['mills']=self.tables['mills'].read()
        t['drills']=self.tables['drills'].read()
        p['milling']=self.tables['milling'].read()
        p['drilling']=self.tables['drilling'].read()
        for end in ('lead_in','lead_out'):
            p[end]={'strategy':self.lead_select[end].currentData(),
                    'length_factor':self.lead_factor[end].value()}

    def _change_machine(self,new_mid):
        if not new_mid or new_mid==self.current_mid:return
        try:
            self._capture()
        except (ValueError,TypeError) as exc:
            QMessageBox.warning(self,'Параметры',f'Исправь неверное поле перед переключением:\n{exc}')
            self.machine.blockSignals(True)
            self.machine.setCurrentText(self.current_mid)
            self.machine.blockSignals(False)
            return
        self.current_mid=new_mid
        self._render_machine(new_mid)

    def _restore_machine(self):
        mid=self.current_mid
        response=QMessageBox.question(self,'Заводские значения',f'Заменить ВСЕ изменения для {mid} заводскими? '\
                                      'Изменение применится к файлам только после «Сохранить библиотеку».')
        if response != QMessageBox.StandardButton.Yes:return
        defaults=default_library()
        self.lib.tools['machines'][mid]=deepcopy(defaults.tools['machines'][mid])
        self.lib.presets['machines'][mid]=deepcopy(defaults.presets['machines'][mid])
        self._render_machine(mid)

    def _restore_materials(self):
        response=QMessageBox.question(self,'Заводские материалы',
            'Восстановить общий каталог материалов? Изменение сохранится только после «Сохранить библиотеку».')
        if response != QMessageBox.StandardButton.Yes:return
        self.lib.materials=deepcopy(default_library().materials)
        self.materials_table.fill(self.lib.materials['materials'])

    def _save(self):
        try:
            self._capture()
            save_library(self.lib)
        except (ValueError,TypeError,OSError,LibraryError) as exc:
            QMessageBox.critical(self,'Невозможно сохранить',f'Библиотека не изменена либо восстановлена:\n{exc}')
            return
        self.accept()
