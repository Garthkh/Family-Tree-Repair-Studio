import re
from PySide6.QtWidgets import QDialog,QVBoxLayout,QTreeWidget,QTreeWidgetItem,QLabel,QPushButton,QFileDialog,QMessageBox,QPlainTextEdit,QDialogButtonBox,QHeaderView
from PySide6.QtCore import Qt, QPoint
from safety_information import colour_button
from research_import import ResearchModel,chart_groups,build_chart
from research_layout_adapter import read_research

def confirm_parent_warnings(workspace, warnings):
    """Resizable review dialog; cancellation leaves existing groups untouched."""
    dialog = QDialog(workspace)
    dialog.setWindowTitle('Unresolved parent references')
    dialog.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
    dialog.setSizeGripEnabled(True)
    layout = QVBoxLayout(dialog)
    summary = QLabel(f'{len(warnings)} parent references cannot be resolved within '
                     'their own group. Existing provisional name-based grouping is '
                     'unchanged. Review these IDs before treating the result as ancestry.')
    summary.setWordWrap(True)
    layout.addWidget(summary)
    details = QPlainTextEdit()
    details.setReadOnly(True)
    details.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    details.setPlainText('\n'.join(warnings))
    layout.addWidget(details, 1)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
    proceed = buttons.addButton('Continue import', QDialogButtonBox.ButtonRole.AcceptRole)
    cancel = buttons.button(QDialogButtonBox.StandardButton.Cancel)
    proceed.setAutoDefault(False)
    cancel.setDefault(True)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.setMinimumSize(420, 260)
    screen = workspace.screen().availableGeometry()
    dialog.resize(min(850, screen.width() - 40), min(500, screen.height() - 80))
    cancel.setFocus()
    return dialog.exec() == QDialog.DialogCode.Accepted


def open_research(workspace):
    path,_=QFileDialog.getOpenFileName(workspace,'Import research spreadsheet','','Excel workbook (*.xlsx)')
    if not path:return
    try:groups,warnings=read_research(path)
    except Exception as exc:QMessageBox.warning(workspace,'Import failed',str(exc));return
    if warnings and not confirm_parent_warnings(workspace, warnings):
        return
    workspace.research_groups=groups
    workspace.select_research.setEnabled(True)
    show_groups(workspace)

def show_groups(workspace):
    groups=workspace.research_groups
    if groups is None:return
    dialog=QDialog(workspace); dialog.setWindowTitle('Research Group Selector')
    dialog.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
    dialog.setSizeGripEnabled(True)
    dialog.setWindowModality(Qt.WindowModality.NonModal)
    dialog.setMinimumSize(360, 300)
    screen = workspace.screen().availableGeometry()
    dialog.resize(min(560, screen.width()-40), min(680, screen.height()-80))
    layout=QVBoxLayout(dialog); layout.addWidget(QLabel(f'{sum(map(len,groups.values()))} profiles — {len(groups)} groups'))
    listing=QTreeWidget(); listing.setHeaderHidden(True); layout.addWidget(listing, 1)
    listing.header().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
    listing.header().setStretchLastSection(False)
    def order(k):
        return (not bool(k),tuple((0,int(x)) if x.isdigit() else (1,x.casefold()) for x in re.split(r'(\d+)',k)))
    charts=chart_groups(groups)
    for chart in sorted(charts,key=order):
        keys=sorted(charts[chart],key=order)
        title=f'Chart {chart} — all sheets' if chart.isdigit() else (chart or 'Unallocated')
        parent=QTreeWidgetItem([f'{title} ({sum(len(groups[k]) for k in keys)})'])
        parent.setData(0,Qt.ItemDataRole.UserRole,keys); listing.addTopLevelItem(parent)
        for key in keys:
            item=QTreeWidgetItem([f'{key or "Unallocated"} ({len(groups[key])})'])
            item.setData(0,Qt.ItemDataRole.UserRole,[key]); parent.addChild(item)
    layout.addWidget(QLabel('Expand with arrow; double-click to display.'))
    def choose(item,column):
        keys=item.data(0,Qt.ItemDataRole.UserRole)
        try: model=build_chart(groups,keys)
        except Exception as exc:QMessageBox.warning(dialog,'Cannot construct group',str(exc));return
        workspace.show_research(model,item.text(0))
        dialog.close()
    listing.itemDoubleClicked.connect(choose)
    close=QPushButton('Close selector'); close.clicked.connect(dialog.close); colour_button(close,'blue'); close.setMinimumHeight(28); layout.addWidget(close)
    if getattr(workspace,'research_dialog',None):workspace.research_dialog.close()
    workspace.research_dialog=dialog
    center=workspace.mapToGlobal(workspace.rect().center())
    dialog.move(center-QPoint(dialog.width()//2,dialog.height()//2))
    dialog.show()
