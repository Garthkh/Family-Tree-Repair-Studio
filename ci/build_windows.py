"""Compile public FTRS source on a Windows runner; no signing or release."""
import hashlib
import subprocess
import sys
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'MAIN_DEVELOPMENT'
RESOURCES = (
    'ArchiTUX.png', 'SandBoxBeach.png', 'TUX Family Tree Repair Studio.png',
    'TUX for Gold.png', 'The ArchiTUXs Sandbox.png', 'ftrs_about_gold.png',
    'ghost_tux.png', 'ghost_tux_family.png', 'LegacyCreate.java', 'LegacyWrite.java',
    'COPYING', 'FTRS_LICENSE.txt', 'RELEASE_NOTICES.txt',
)

def main():
    if sys.platform != 'win32':
        raise SystemExit('This verification build requires Windows.')
    with tempfile.TemporaryDirectory(prefix='ftrs-ci-build-') as folder:
        work = Path(folder)
        args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean',
                '--onedir', '--windowed', '--name', 'FamilyTreeRepairStudio',
                '--distpath', str(work/'dist'), '--workpath', str(work/'build'),
                '--specpath', str(work), '--hidden-import', 'research_ui']
        for name in RESOURCES:
            path = SOURCE / name
            if not path.is_file():
                raise FileNotFoundError(path)
            args.extend(['--add-data', f'{path}:.'])
        args.append(str(SOURCE/'main.py'))
        subprocess.run(args, cwd=ROOT, check=True)
        package = work/'dist'/'FamilyTreeRepairStudio'
        exe = package/'FamilyTreeRepairStudio.exe'
        if not exe.is_file() or exe.stat().st_size == 0:
            raise RuntimeError('Expected executable not produced')
        templates = package/'templates'
        templates.mkdir()
        shutil.copyfile(ROOT/'templates'/'FTRS_Research_Spreadsheet_Template.xlsx',
                        templates/'FTRS_Research_Spreadsheet_Template.xlsx')
        print('Windows compilation succeeded; executable SHA-256:', hashlib.sha256(exe.read_bytes()).hexdigest())
        print('Spreadsheet template included in temporary package.')
        print('Verification only: no executable uploaded, signed or released.')
        print('Native templates, MDB Tools, JDK and Jackcess are not bundled in this preview.')

if __name__ == '__main__':
    main()
