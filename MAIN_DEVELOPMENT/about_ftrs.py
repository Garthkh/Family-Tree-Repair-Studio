"""Welcome-only About panel; extend FORMAT_INFORMATION as adapters are accepted."""
from pathlib import Path
import html
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QTextBrowser, QDialogButtonBox, QPushButton

FORMAT_INFORMATION = (
    ("RootsMagic", ".rmtree", "Native read/write. Repair-copy workflow tested; new and converted native output requires further RootsMagic acceptance testing."),
    ("Legacy Family Tree 10", ".fdb", "Native read/write. RootsMagic-to-Legacy output opened and checked in Legacy 10 on Windows (VirtualBox)."),
    ("GEDCOM", ".ged", "Import/export. Working-tree field coverage applies."),
)


def about_html(revision):
    rows = "".join(
        "<tr><td><b>" + html.escape(name) + "</b><br>" + html.escape(ext)
        + "</td><td>" + html.escape(status) + "</td></tr>"
        for name, ext, status in FORMAT_INFORMATION
    )
    return f"""<h2>Family Tree Repair Studio</h2>
    <p><b>Release — {html.escape(revision)}</b><br>
    Proudly developed on Linux. Created for everyone.</p>
    <h3>Free and open-source software</h3>
    <p>Family Tree Repair Studio application code is released under the GNU General Public License, version 3 or (at your option) any later version, as published by the Free Software Foundation (GPL-3.0-or-later).</p>
    <p>Free to use, study, modify and share under the licence. Developed for the Hards family and the wider genealogy community. Provided without warranty, to the extent permitted by law.</p>
    <p>The full licence is available through the GPL licence button. The corresponding source and build instructions must accompany the executable distribution or be made available by another method permitted by the GPL. Third-party components and assets retain their respective terms.</p>
    <h3>Supported genealogy formats</h3>
    <table cellspacing="5" cellpadding="3" width="100%">{rows}</table>
    <h3>Platforms and testing</h3>
    <p>Developed on Ubuntu. The Q10R Windows 64-bit executable has launched successfully on a physical Windows laptop. Native Legacy 10 output was verified on Windows inside VirtualBox. Q10S RootsMagic network opening was reported successful. Q10U Ubuntu testing verified Sandbox multi-tree display, manual repositioning, Legacy creation and structural re-import of 677 profiles. Windows Legacy operations, native application acceptance of this output, installer and macOS acceptance remain outstanding.</p>
    <h3>Research without an existing database</h3>
    <p>Use Open Blank Research Environment on Welcome to start directly in Sandbox, with empty independent WS1 and WS2. Use Create template… in Sandbox to save the blank Excel research workbook. It supports manual or AI-assisted transcription of handwritten and printed pedigrees, scanned charts, Word/Excel family trees and inherited research. Keep the exact headings, assign unique text Profile IDs, use known parent IDs only, and review every connection against the original evidence. Never invent missing facts or relationships; protect living-person information. Both original and Gen-Y column orders are accepted. Use the Profiles sheet for parental IDs; other relationship types may be recorded in Research Notes and reviewed manually in Sandbox.</p>
    <h3>Important limitations</h3>
    <p>Always work on a backed-up copy, never your master database. Native repair copies retain their existing scope restrictions. New native databases and GEDCOM exports have limited field coverage; sources, citations, notes, media and supplementary facts may not be preserved. Verify output in your genealogy application before relying on it.</p>
    <h3>Acknowledgements</h3>
    <p>Inspired by the Ubuntu spirit of community — “I am because we are.” Building family trees, preserving connections and sharing knowledge.</p>
    <p>Original Linux Tux mascot created by Larry Ewing using GIMP. FTRS features its own Tux-themed illustrations. With thanks to the open-source developers and communities whose work supports this application.</p>
    <h3>Third-party software and licensing</h3>
    <p>Python — Python Software Foundation licence; SQLite — public domain; openpyxl — MIT/Expat; Jackcess and Apache Commons Lang and Logging — Apache License 2.0.</p>
    <p>Qt for Python (PySide6 and Shiboken6) and the Qt libraries are used under their applicable open-source licence terms. Qt and Qt for Python include copyright material of The Qt Company Ltd and other contributors. For LGPL-covered components, the GNU Lesser General Public License v3 and GNU General Public License v3 apply. Recipients retain the right to modify and replace the LGPL libraries and to reverse engineer this application for debugging those modifications.</p>
    <p>MDB Tools: GPL command-line utilities and LGPL libraries. Java: licence of the selected runtime distribution applies; Eclipse Temurin OpenJDK, if supplied, is principally GPL v2 with the Classpath Exception. Windows packaging uses PyInstaller under its applicable executable distribution exception; Inno Setup is the proposed installer builder.</p>
    <p>Third-party licence rights are not restricted by any FTRS terms. Exact versions, copyright notices, full licence texts, corresponding source and library replacement instructions must be provided as applicable to the actual release. See the Release notices button for the current review and references. Package compliance has not yet been verified.</p>
    <h3>Independence and compatibility</h3>
    <p>Family Tree Repair Studio is independent of and is not affiliated with or endorsed by RootsMagic, Legacy Family Tree, Canonical, Apple or Microsoft. Product and platform names identify compatibility only. Redistribution permission for the two bundled native database templates has not been established.</p>"""


def show_about(parent, revision):
    dialog = QDialog(parent)
    dialog.setWindowTitle("About Family Tree Repair Studio")
    layout = QVBoxLayout(dialog)
    gold = QLabel()
    pixmap = QPixmap(str(Path(__file__).resolve().parent / "ftrs_about_gold.png"))
    if not pixmap.isNull():
        gold.setPixmap(pixmap.scaled(125, 125, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        layout.addWidget(gold, 0, Qt.AlignmentFlag.AlignHCenter)
    content = QTextBrowser(dialog)
    content.setOpenExternalLinks(False)
    content.setHtml(about_html(revision))
    layout.addWidget(content, 1)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=dialog)
    license_button = buttons.addButton("GPL licence…", QDialogButtonBox.ButtonRole.ActionRole)
    license_button.clicked.connect(lambda: show_release_notices(dialog, "COPYING", "FTRS — GNU General Public License"))
    notices = buttons.addButton("Release notices…", QDialogButtonBox.ButtonRole.ActionRole)
    notices.clicked.connect(lambda: show_release_notices(dialog))
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    screen = parent.screen()
    geometry = screen.availableGeometry() if screen else None
    dialog.resize(min(680, geometry.width()-40) if geometry else 680,
                  min(650, geometry.height()-80) if geometry else 650)
    dialog.exec()


def show_release_notices(parent, filename="RELEASE_NOTICES.txt", title="FTRS — release notices and licensing"):
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    layout = QVBoxLayout(dialog)
    text = QTextBrowser(dialog)
    path = Path(__file__).resolve().parent / filename
    try:
        text.setPlainText(path.read_text(encoding="utf-8"))
    except OSError as exc:
        text.setPlainText("Licence or release notices are missing or unreadable. Restore the release documentation before distribution.\n" + str(exc))
    layout.addWidget(text, 1)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close, parent=dialog)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.resize(parent.size())
    dialog.exec()
