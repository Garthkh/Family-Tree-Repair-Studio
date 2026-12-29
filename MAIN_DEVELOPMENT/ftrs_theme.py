"""FTRS shared light interface colours (Q10X). No tree or button-role changes."""
from PySide6.QtGui import QColor, QPalette, QIcon
from pathlib import Path

SAGE = '#E3EDE3'
PAPER = '#F4F8F2'
INK = '#172B24'
BORDER = '#8CA68D'


def apply_theme(app):
    palette = app.palette()
    role = QPalette.ColorRole
    group = QPalette.ColorGroup
    colours = {
        role.Window: SAGE, role.WindowText: INK,
        role.Base: PAPER, role.AlternateBase: '#EAF1E8', role.Text: INK,
        role.Button: '#EDF2F6', role.ButtonText: '#172B3A',
        role.ToolTipBase: '#FFF5D5', role.ToolTipText: INK,
        role.Highlight: '#245B91', role.HighlightedText: '#FFFFFF',
        role.Link: '#194775', role.LinkVisited: '#70429A',
        role.PlaceholderText: '#596B60',
    }
    for g in (group.Active, group.Inactive, group.Disabled):
        for r, value in colours.items():
            palette.setColor(g, r, QColor(value))
    for r in (role.WindowText, role.Text, role.ButtonText, role.PlaceholderText):
        palette.setColor(group.Disabled, r, QColor('#69736D'))
    app.setPalette(palette)
    # Only window chrome and ordinary form/read-only surfaces; no global
    # QWidget selector, so workspace-specific styles and graphics survive.
    app.setStyleSheet("""
        QWidget#FTRSWelcome, QWidget#FTRSInspector, QDialog {
            background-color: #E3EDE3;
        }
        QDialog QTextBrowser, QDialog QPlainTextEdit, QDialog QTextEdit {
            background-color: #F4F8F2; color: #172B24;
            border: 1px solid #8CA68D;
        }
        QTabWidget::pane { border: 1px solid #8CA68D; }
        QPushButton { border-radius: 5px; padding: 4px 8px;
            border: 1px solid #8795a1; background-color: #edf2f6; color: #172b3a; }
        QPushButton:hover:enabled { background-color: #dceaf5; }
        QPushButton:pressed { background-color: #c7dbea; }
        QPushButton:disabled { color: #89929a; background-color: #f4f5f6;
            border: 1px solid #c5cbd0; }
        QPushButton:focus { border: 2px solid #3975a8; }
    """)
    logo = Path(__file__).resolve().parent / 'TUX Family Tree Repair Studio.png'
    if logo.is_file():
        app.setWindowIcon(QIcon(str(logo)))
