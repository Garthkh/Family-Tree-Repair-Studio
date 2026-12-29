"""Shared safety notice and functional button colours."""
from PySide6.QtWidgets import QDialog, QVBoxLayout, QTextBrowser, QDialogButtonBox

PALETTE = {'blue': ('#245b91', '#194775'), 'green': ('#237344', '#195934'), 'red': ('#a52b3b', '#84202e'), 'purple': ('#70429a', '#58327b'), 'amber': ('#a45c08', '#824807')}

def colour_button(button, colour):
    base, hover = PALETTE[colour]
    button.setStyleSheet(f"QPushButton {{ background-color: {base}; color: white; border: 1px solid {hover}; border-radius: 6px; padding: 5px 12px; font-weight: bold; }} QPushButton:hover:enabled {{ background-color: {hover}; }} QPushButton:pressed:enabled {{ background-color: {hover}; border: 2px solid #222; }} QPushButton:disabled {{ background-color: #e4e7eb; color: #69737c; border: 1px solid #b5bbc2; }} QPushButton:focus {{ border: 2px solid #e1a73b; }}")

def show_safety(parent):
    dialog = QDialog(parent)
    dialog.setWindowTitle('IMPORTANT — READ ME')
    dialog.resize(820, 680)
    layout = QVBoxLayout(dialog)
    text = QTextBrowser()
    text.setHtml("""<h2 style='color:#a51d2d'>IMPORTANT — USE WITH CAUTION</h2>
    <p><b>Family Tree Repair Studio is a specialist tool for correcting family tree structures.</b> It is not a replacement for your usual genealogy software. It is best suited to GEDCOM imports and relatively simple trees where researchers need to correct misplaced individuals, duplicated branches and incorrect family connections.</p>
    <h3 style='color:#a51d2d'>Complex databases — exercise particular caution</h3>
    <p>Native genealogy databases with extensive additional information and links are more complex to repair. These may include:</p>
    <ul><li>Ancestry and FamilySearch connections</li><li>DNA records and media links</li><li>Research tasks and witness records</li><li>Groups, tags and other application-specific information</li></ul>
    <p>Repairs to such databases are not recommended without thorough checking. Some native database features are not yet supported for saving. A successful save alone does not establish that all additional information and links have been preserved.</p>
    <h3>Recommended workflow</h3>
    <p>Where practical, repair the family tree structure before adding extensive supplementary information. Import a GEDCOM or open a suitable working copy, correct the relationships, then save or export the repaired tree. Open or import the result into a separate tree in your preferred genealogy software, verify it, and continue adding sources, citations, media, research notes and other information there.</p>
    <p><b>GEDCOM may not preserve all native application data or external links.</b> Retain your original database and backup. Do not replace an established tree with a GEDCOM import without checking what information may be lost. Do not synchronise repaired test copies with online trees.</p>
    <h3>Protect your family history</h3><ol><li>Create a full backup using your original genealogy software.</li><li>Close that software.</li><li>Create a separate working copy of your database. Never select your master database.</li><li>Review every proposed repair and all external family connections before proceeding.</li><li>Save to a new file. Open the repaired copy in your original genealogy software, inspect relationships and records, run its integrity checks, and verify native editing, saving and reopening before adopting it.</li></ol>
    <h3>Selection and repair</h3><p>A selected vertical connection includes the descendants below it, including profiles outside the visible area. Review the complete selection. Deleting a shared profile also removes its connections to outside families; outside profiles are retained. Cancel if further investigation is needed.</p>
    <h3>After repair</h3><p>Open the repaired copy in your original genealogy application. In RootsMagic, rebuild indexes and test database integrity. Review relationships and records, save, close and reopen. Use other maintenance utilities as appropriate, then back up the verified tree. GEDCOM is not a substitute for a native backup.</p>""")
    layout.addWidget(text)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    dialog.exec()
