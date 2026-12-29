"""Common Save format chooser. All output choices selectable; writers enforce readiness."""
from pathlib import Path
from safety_information import colour_button
from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton

ART=Path(__file__).resolve().parent/'FTRS_TUX_Direction_Switch.png'

def switch_icon(button):
    image=QPixmap(str(ART))
    if not image.isNull():
        w,h=image.width(),image.height()
        # Central circular crossed-arrow device, not the whole illustration.
        icon=image.copy(int(w*.393),int(h*.315),int(w*.21),int(h*.315))
        button.setIcon(QIcon(icon)); button.setIconSize(QSize(30,30))

def choose_format(parent,source_suffix,native_allowed=True,reason=""):
    dialog=QDialog(parent); dialog.setWindowTitle('SAVE / EXPORT — Choose output format')
    box=QVBoxLayout(dialog)
    art=QLabel(); image=QPixmap(str(ART))
    if not image.isNull(): art.setPixmap(image.scaled(540,360,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    art.setAlignment(Qt.AlignmentFlag.AlignCenter); box.addWidget(art)
    title=QLabel('Choose your output format. Your original database remains unchanged.'); title.setWordWrap(True); box.addWidget(title)
    row=QHBoxLayout(); box.addLayout(row); chosen=[]
    def select(ext): chosen.append(ext); dialog.accept()
    for label,ext in [('RootsMagic (.rmtree)','.rmtree'),('Legacy (.fdb)','.fdb'),('GEDCOM (.ged)','.ged')]:
        b=QPushButton(label); b.setMinimumHeight(42); row.addWidget(b)
        colour_button(b, 'green')
        b.setEnabled(True)
        if ext == '.ged':
            b.setToolTip('Export genealogy from a chosen workspace.')
        elif ext != source_suffix:
            b.setToolTip('Create a new native tree using the internal destination template (limited field coverage).')
        else:
            b.setToolTip('Native repair copy where supported, or new native tree (limited fields).')
        b.clicked.connect(lambda checked=False, e=ext:select(e))
    msg=QLabel('Select an output format, then WS1, WS2 or Sandbox and save scope. Native repair copies retain original records when supported. New native trees use internal templates and carry limited fields only. GEDCOM remains a working-tree export.'); msg.setWordWrap(True); box.addWidget(msg)
    cancel=QPushButton('Cancel'); cancel.clicked.connect(dialog.reject); box.addWidget(cancel)
    return chosen[0] if dialog.exec()==QDialog.DialogCode.Accepted and chosen else None
