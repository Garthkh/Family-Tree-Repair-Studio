"""Smoke checks with fictional data; never read a user's genealogy files."""
import hashlib
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'MAIN_DEVELOPMENT'
sys.path.insert(0, str(SOURCE))

from tree_model import TreeModel
from research_layout_adapter import GEN_Y_HEADERS, read_research
from research_template import write_template
from openpyxl import load_workbook

GEDCOM = '''0 HEAD
1 GEDC
2 VERS 5.5.1
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Example /Parent/
0 @I2@ INDI
1 NAME Sample /Parent/
0 @I3@ INDI
1 NAME Fictional /Child/
0 @I4@ INDI
1 NAME Separate /Example/
0 @F1@ FAM
1 HUSB @I1@
1 WIFE @I2@
1 CHIL @I3@
0 TRLR
'''

def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    template = SOURCE / 'FTRS_Research_Template.xlsx'
    workbook = load_workbook(template, read_only=True, data_only=True)
    try:
        headers = tuple(next(iter(workbook['Profiles'].values)))
        require(headers == GEN_Y_HEADERS and len(headers) == 17, 'Spreadsheet headers differ from importer')
    finally:
        workbook.close()
    groups, warnings = read_research(template)
    require(not groups and not warnings, 'Blank workbook must contain no research records')
    with tempfile.TemporaryDirectory() as td:
        generated=write_template(Path(td)/template.name)
        require(generated.read_bytes()==template.read_bytes(), 'Generated workbook differs from canonical template')
    print('Research spreadsheet: exact 17 headings and blank input accepted')
    with tempfile.TemporaryDirectory(prefix='ftrs-ci-') as folder:
        source = Path(folder) / 'fictional.ged'
        source.write_text(GEDCOM, encoding='utf-8')
        before = hashlib.sha256(source.read_bytes()).hexdigest()
        model = TreeModel(source)
        require(len(model.people) == 4, 'Expected four people')
        require(len(model.families) == 1, 'Expected one family')
        require(sorted(map(len, model.components)) == [1, 3], 'Unexpected connected components')
        require(len(model.isolated) == 1, 'Expected one floating person')
        require(not model.link_warnings, 'Unexpected unresolved relationship')
        require(hashlib.sha256(source.read_bytes()).hexdigest() == before, 'Source changed')
        print('Fictional GEDCOM: 4 people, 1 family, 2 groups, source unchanged')
    if '--gui' in sys.argv:
        import os
        os.environ['QT_QPA_PLATFORM'] = 'offscreen'
        from PySide6.QtWidgets import QApplication
        from main import Welcome
        from ftrs_theme import apply_theme
        app = QApplication([])
        apply_theme(app)
        welcome = Welcome()
        welcome.show()
        app.processEvents()
        require('Family Tree Repair Studio' in welcome.windowTitle(), 'Welcome title missing')
        welcome.hide()
        app.processEvents()
        print('Qt Welcome window constructed successfully (offscreen)')


if __name__ == '__main__':
    main()
