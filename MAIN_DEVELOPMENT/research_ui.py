import re
from PySide6.QtWidgets import QDialog,QVBoxLayout,QTreeWidget,QTreeWidgetItem,QLabel,QPushButton,QFileDialog,QMessageBox
from PySide6.QtCore import Qt, QPoint
from safety_information import colour_button
from research_import import load_profiles,ResearchModel,chart_groups,build_chart

def open_research(workspace):
    path,_=QFileDialog.getOpenFileName(workspace,'Import research spreadsheet','','Excel workbook (*.xlsx)')
    if not path:return
    try:groups=load_profiles(path)
    except Exception as exc:QMessageBox.warning(workspace,'Import failed',str(exc));return
    workspace.research_groups=groups
    workspace.select_research.setEnabled(True)
    show_groups(workspace)

def show_groups(workspace):
    groups=workspace.research_groups
    if groups is None:return
    dialog=QDialog(workspace); dialog.setWindowTitle('Research Group Selector')
    dialog.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, False)
    dialog.setWindowModality(Qt.WindowModality.NonModal)
    dialog.setFixedSize(320,460)
    layout=QVBoxLayout(dialog); layout.addWidget(QLabel(f'{sum(map(len,groups.values()))} profiles — {len(groups)} groups'))
    listing=QTreeWidget(); listing.setHeaderHidden(True); layout.addWidget(listing)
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
    close=QPushButton('Close selector'); close.clicked.connect(dialog.close); colour_button(close,'blue'); close.setMinimumHeight(40); layout.addWidget(close)
    if getattr(workspace,'research_dialog',None):workspace.research_dialog.close()
    workspace.research_dialog=dialog
    center=workspace.mapToGlobal(workspace.rect().center())
    dialog.move(center-QPoint(dialog.width()//2,dialog.height()//2))
    dialog.show()
