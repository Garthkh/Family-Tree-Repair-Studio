"""Family Tree Repair Project — REV011A3Q10X."""
import sys
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFileDialog, QTableWidget, QTableWidgetItem, QMessageBox,
    QHeaderView, QAbstractItemView)
from rm_database import inspect_database
from legacy_database import inspect_database as inspect_legacy
from tree_model import TreeModel
from repair_focal_view import RepairTreeView
from repair_workspace import RepairWorkspace
from PySide6.QtWidgets import QTabWidget, QCheckBox
from safety_information import show_safety, colour_button
from save_format_ui import switch_icon
from responsive_layout import compact_screen, compact_layout, fit_initial_window, scrollable_page, compact_button
from PySide6.QtWidgets import QSizePolicy
from ftrs_theme import apply_theme

class Inspector(QWidget):
    def __init__(self, welcome):
        super().__init__()
        self.setObjectName("FTRSInspector")
        self.setAutoFillBackground(True)
        self.welcome = welcome
        self.setWindowTitle('Family Tree Repair Studio — REV011A3Q10X')
        self._compact_ui = compact_screen(self)
        if not self._compact_ui: self.resize(850, 650)
        layout = QVBoxLayout(self)
        if self._compact_ui: compact_layout(layout, 4, 3)
        title = QLabel('Family Tree Repair Studio')
        title.setStyleSheet('font-size: 17px; font-weight: bold;')
        header = QHBoxLayout()
        details = QVBoxLayout()
        header.addLayout(details, 1)
        details.setSpacing(0 if self._compact_ui else 2)
        if self._compact_ui:
            top_details = QHBoxLayout()
            top_details.setSpacing(8)
            top_details.addWidget(title)
            details.addLayout(top_details)
        else:
            details.addWidget(title)
        self.path = QLabel('No database selected')
        self.path.setWordWrap(True)
        self.path.setToolTip('Original file is read-only. Save pending repairs to a new copy and verify it in the original genealogy application. Native repair copies use verified writer scope; new native trees have limited field coverage.')
        details.addWidget(self.path)
        self.summary = QLabel('')
        self.summary.setWordWrap(True)
        if self._compact_ui:
            top_details.addWidget(self.summary, 1)
        else:
            details.addWidget(self.summary)
        logo = QLabel()
        pixmap = QPixmap(str(Path(__file__).resolve().parent / "TUX Family Tree Repair Studio.png"))
        if not pixmap.isNull():
            logo.setPixmap(pixmap.scaled(200, 48 if self._compact_ui else 76, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            header.addWidget(logo, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(header)
        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(['Database table', 'Records'])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.table, "Database Inspector")
        layout.addWidget(self.tabs, 1)
        save = QPushButton('SAVE / EXPORT…')
        switch_icon(save)
        save.setToolTip('Save or export a new RootsMagic, Legacy or GEDCOM file from WS1, WS2 or Sandbox')
        save.clicked.connect(self.save_repaired)
        self.save_button = save
        save.setEnabled(False)
        button = QPushButton('Close database')
        button.clicked.connect(self.return_to_welcome)
        row = QHBoxLayout()
        row.addStretch()
        for control, colour, width in ((save, 'green', 240), (button, 'blue', 180)):
            colour_button(control, colour)
            if self._compact_ui:
                compact_button(control)
                control.setMinimumHeight(max(32, control.sizeHint().height()))
                control.setMaximumWidth(max(width, control.sizeHint().width()))
                control.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                row.addWidget(control, 1)
            else:
                control.setFixedSize(width, 40)
                row.addWidget(control)
        row.addStretch()
        layout.addLayout(row)

    def save_repaired(self):
        if hasattr(self, 'repair'):
            from native_save_ui import save_dialog
            save_dialog(self)

    def return_to_welcome(self):
        self.close()

    def closeEvent(self, event):
        self.clear()
        self.welcome.reset_selection()
        self.welcome.showNormal()
        self.welcome.raise_()
        self.welcome.activateWindow()
        self.welcome.inspector = None
        self.deleteLater()
        event.accept()

    def clear(self):
        self.path.setText('No database selected')
        self.summary.clear()
        self.save_button.setEnabled(False)
        self.table.setRowCount(0)
        while self.tabs.count() > 1:
            widget = self.tabs.widget(0)
            self.tabs.removeTab(0)
            widget.deleteLater()

    def open_database(self, filename=None):
        if not isinstance(filename, str):
            filename, _ = QFileDialog.getOpenFileName(self, 'Open closed genealogy database', '', 'Genealogy databases (*.rmtree *.fdb);;RootsMagic (*.rmtree);;Legacy (*.fdb)')
        if not filename:
            return
        try:
            gedcom = Path(filename).suffix.lower() == '.ged'
            legacy = Path(filename).suffix.lower() == ".fdb"
            model = TreeModel(filename)
            counts = dict(model.document.counts) if gedcom else (inspect_legacy if legacy else inspect_database)(filename)
            viewer = RepairTreeView(model)
            viewer.enable_ws2_overview("Show all trees", local_transfer=False)
            repair = RepairWorkspace(model)
            repair.refresh_external = viewer.refresh_model
        except Exception as exc:
            QMessageBox.warning(self.welcome, 'Cannot inspect database', str(exc))
            return False
        self.clear()
        self.repair = repair
        # SAVE opens the output chooser in every workspace mode. Native
        # eligibility is checked at the moment of saving.
        self.save_button.setEnabled(True)
        self.tabs.insertTab(0, viewer, "Family Tree")
        self.tabs.insertTab(1, scrollable_page(repair) if self._compact_ui else repair, "Repair Workspace")
        self.tabs.setCurrentIndex(1)
        self.path.setText("ACTIVE REPAIR DATABASE — " + ("GEDCOM — " if gedcom else "Legacy — " if legacy else "RootsMagic — ") + filename)
        fields = [('People','PersonTable'), ('Families','FamilyTable'), ('Sources','SourceTable'), ('Citations','CitationTable'), ('Media','MultimediaTable')]
        if gedcom:
            fields = [('People','INDI'), ('Families','FAM'), ('Sources','SOUR'), ('Media','OBJE')]
            counts_summary = counts
        elif legacy:
            fields = [('People','tblIR'), ('Families','tblMR'), ('Sources','tblSR'), ('Citations','tblSX'), ('Media','tblBR')]
            counts_summary = dict(counts, tblIR=len(model.people), tblMR=len(model.families))
        else:
            counts_summary = counts
        self.summary.setText('  |  '.join(f'{label}: {counts_summary.get(key, "N/A")}' for label,key in fields))
        self.table.setRowCount(len(counts))
        for row,(name,count) in enumerate(counts.items()):
            self.table.setItem(row,0,QTableWidgetItem(name))
            self.table.setItem(row,1,QTableWidgetItem(str(count)))

        return True

class Welcome(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("FTRSWelcome")
        self.setAutoFillBackground(True)
        self.setWindowTitle('Family Tree Repair Studio — REV011A3Q10X')
        self.filename = None
        compact = compact_screen(self)
        if compact:
            outer = QVBoxLayout(self)
            compact_layout(outer, 5, 4)
            content = QWidget()
            layout = QVBoxLayout(content)
            compact_layout(layout, 4, 4)
            outer.addWidget(scrollable_page(content), 1)
        else:
            self.resize(850,650)
            layout = QVBoxLayout(self)
        layout.addStretch()
        logo = QLabel()
        pixmap = QPixmap(str(Path(__file__).resolve().parent / 'TUX Family Tree Repair Studio.png'))
        if not pixmap.isNull():
            logo.setPixmap(pixmap.scaled(480,160 if compact else 220,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        layout.addWidget(logo,0,Qt.AlignmentFlag.AlignHCenter)
        for text, style in (
            ('Inspired by the Ubuntu spirit of community — “I am because we are.”\nBuilding family trees, preserving connections and sharing knowledge.', 'font-size: 14px; font-style: italic;'),
            ('Family Tree Repair Studio complements your usual genealogy software.', 'font-size: 17px; font-weight: bold;'),
            ('Repair existing trees, explore and prepare research branches in the Sandbox, and save or export working trees. Supported formats: RootsMagic (.rmtree), Legacy Family Tree 10 (.fdb) and GEDCOM (.ged). Native repair copies have scope restrictions; new native trees and GEDCOM exports have limited field coverage. FTRS is independent of the named genealogy products.', 'font-size: 15px;'),
            ('IMPORTANT — USE WITH CAUTION', 'font-size: 17px; font-weight: bold; color: #a51d2d;'),
            ('Always back up your master family tree using your original genealogy software. Work ONLY with a separate copy. Never work on your master database.', 'font-size: 15px; font-weight: bold;'),
        ):
            label = QLabel(text)
            label.setWordWrap(True)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setStyleSheet(style)
            layout.addWidget(label)
        readme = QPushButton('IMPORTANT — READ ME')
        colour_button(readme, 'red')
        readme.setFixedSize(240, 40)
        readme.clicked.connect(lambda: show_safety(self))
        layout.addWidget(readme, 0, Qt.AlignmentFlag.AlignHCenter)
        self.backup_confirm = QCheckBox('I have backed up my family tree and am using a separate working copy in which to make changes.')
        self.backup_confirm.setStyleSheet('font-size: 14px;')
        layout.addWidget(self.backup_confirm, 0, Qt.AlignmentFlag.AlignHCenter)
        self.selected=QLabel('No database selected')
        self.selected.setStyleSheet('font-weight: bold;')
        self.selected.setWordWrap(True)
        self.selected.setTextFormat(Qt.TextFormat.PlainText)
        self.selected.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.selected)
        self.choose_button=QPushButton('Select database…')
        self.choose_button.setFixedSize(240,40)
        colour_button(self.choose_button, 'blue')
        self.choose_button.setEnabled(False)
        self.choose_button.clicked.connect(self.choose)
        if not compact: layout.addWidget(self.choose_button,0,Qt.AlignmentFlag.AlignHCenter)
        self.gedcom_button=QPushButton('Import GEDCOM…')
        self.gedcom_button.setFixedSize(240,40)
        colour_button(self.gedcom_button, 'blue')
        self.gedcom_button.setEnabled(False)
        self.gedcom_button.clicked.connect(lambda: self.choose(True))
        if compact:
            choices = QHBoxLayout()
            choices.addStretch()
            choices.addWidget(self.choose_button)
            choices.addWidget(self.gedcom_button)
            choices.addStretch()
            layout.addLayout(choices)
        else:
            layout.addWidget(self.gedcom_button,0,Qt.AlignmentFlag.AlignHCenter)
        buttons=QHBoxLayout()
        buttons.addStretch()
        self.next=QPushButton('Continue')
        self.next.setEnabled(False)
        self.next.clicked.connect(self.proceed)
        exit_button=QPushButton('Exit')
        exit_button.clicked.connect(self.close)
        about_button=QPushButton('ABOUT…')
        about_button.setToolTip('About Family Tree Repair Studio, supported formats and acknowledgements')
        from about_ftrs import show_about
        about_button.clicked.connect(lambda: show_about(self, 'REV011A3Q10X'))
        colour_button(about_button, 'blue')
        colour_button(self.next, 'green')
        colour_button(exit_button, 'blue')
        self.backup_confirm.toggled.connect(self.confirmation_changed)
        for button in (self.next,about_button,exit_button):
            button.setFixedSize(160,44)
            buttons.addWidget(button)
        buttons.addStretch()
        if compact:
            layout.addStretch()
            outer.addLayout(buttons)  # Always accessible, even when the body must scroll.
            fit_initial_window(self, (850, 650))
        else:
            layout.addLayout(buttons)
            layout.addStretch()
    def confirmation_changed(self, checked):
        self.choose_button.setEnabled(checked)
        self.gedcom_button.setEnabled(checked)
        if not checked:
            self.reset_selection()

    def reset_selection(self):
        self.filename=None
        self.selected.setText('No database selected')
        self.selected.setStyleSheet('font-weight: bold;')
        self.next.setEnabled(False)
    def choose(self, gedcom=False):
        if not self.backup_confirm.isChecked():
            return
        filename,_=QFileDialog.getOpenFileName(self,'Select working copy','','GEDCOM (*.ged)' if gedcom else 'Genealogy databases (*.rmtree *.fdb);;RootsMagic (*.rmtree);;Legacy (*.fdb)')
        if filename:
            path = Path(filename)
            if not path.is_file() or path.suffix.lower() not in ('.fdb', '.rmtree', '.ged'):
                QMessageBox.warning(self, 'Invalid selection', 'Select an existing RootsMagic, Legacy or GEDCOM working copy.')
                return
            self.filename = filename
            kind = 'GEDCOM' if path.suffix.lower() == '.ged' else 'Legacy' if path.suffix.lower() == '.fdb' else 'RootsMagic'
            self.selected.setText(f'Selected database: {kind}\n{path.name}\n{path.parent}')
            self.selected.setStyleSheet('font-weight: bold;')
            self.next.setEnabled(True)
    def proceed(self):
        if not self.filename or not self.backup_confirm.isChecked():
            return
        self.inspector=Inspector(self)
        if self.inspector.open_database(self.filename):
            if self.inspector._compact_ui: fit_initial_window(self.inspector)
            self.inspector.showMaximized(); self.hide()
            from PySide6.QtCore import QTimer
            inspector = self.inspector
            def open_overviews():
                if self.inspector is inspector:
                    # The separate read-only Family Tree tab retains its overview.
                    viewer = inspector.tabs.widget(0)
                    if viewer.focal is None and not getattr(viewer, "_ws2_overview_active", False):
                        viewer.open_all_trees()
                    # Q8A: WS1 and WS2 enter the SAME initial focal projection as
                    # Sandbox, not the legacy explicit all-trees overview.
                    for view in (inspector.repair.source, inspector.repair.destination):
                        if view.focal is None and not getattr(view, "_ws2_overview_active", False):
                            view.open_initial_tree()
            QTimer.singleShot(0, self, open_overviews)
        else:
            self.inspector.deleteLater()
            self.inspector = None
            self.reset_selection()
            self.showNormal()
            self.raise_()
            self.activateWindow()

if __name__ == '__main__':
    app = QApplication(sys.argv)
    apply_theme(app)
    window = Welcome()
    window.show()
    sys.exit(app.exec())
