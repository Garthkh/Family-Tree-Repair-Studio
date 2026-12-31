"""Build the exact reviewed source with PyInstaller; private package optional."""
import argparse, hashlib, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'MAIN_DEVELOPMENT'
ASSETS = ('ArchiTUX.png', 'COPYING', 'FTRS_LICENSE.txt', 'FTRS_Research_Template.xlsx', 'LegacyCreate.java', 'LegacyWrite.java', 'RELEASE_NOTICES.txt', 'SandBoxBeach.png', 'TUX Family Tree Repair Studio.png', 'TUX for Gold.png', 'The ArchiTUXs Sandbox.png', 'ftrs_about_gold.png', 'ghost_tux.png', 'ghost_tux_family.png')
def build(work):
    args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onedir', '--windowed', '--name', 'FamilyTreeRepairStudio', '--distpath', str(work/'dist'), '--workpath', str(work/'build'), '--specpath', str(work), '--hidden-import', 'research_ui', '--hidden-import', 'research_template', '--runtime-hook', str(ROOT/'ci'/'ftrs_runtime_hook.py')]
    for name in ASSETS:
        path = SOURCE/name
        if not path.is_file(): raise FileNotFoundError(path)
        args.extend(['--add-data', f'{path}:.'])
    args.append(str(SOURCE/'main.py'))
    subprocess.run(args, cwd=ROOT, check=True)
    package = work/'dist'/'FamilyTreeRepairStudio'
    exe = package/'FamilyTreeRepairStudio.exe'
    if not exe.is_file() or not exe.stat().st_size: raise RuntimeError('Executable missing')
    if not (package/'_internal'/'FTRS_Research_Template.xlsx').is_file(): raise RuntimeError('Research template missing')
    print('EXE SHA256:', hashlib.sha256(exe.read_bytes()).hexdigest())
    return package
if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--package', type=Path); ns=ap.parse_args()
    if sys.platform != 'win32': raise SystemExit('Windows build requires Windows')
    with tempfile.TemporaryDirectory(prefix='ftrs-build-') as folder:
        package = build(Path(folder))
        if ns.package:
            dest=ns.package.resolve()
            shutil.copytree(package,dest)
            java=Path(os.environ['JAVA_HOME'])
            if not all((java/'bin'/n).is_file() for n in ('java.exe','javac.exe')): raise RuntimeError('Full JDK required')
            shutil.copytree(java,dest/'runtime'/'java')
            (dest/'BUILD_VERSIONS.txt').write_text(subprocess.check_output([sys.executable,'-m','pip','freeze'],text=True)+ '\n'+subprocess.check_output([str(java/'bin'/'java.exe'),'-version'],stderr=subprocess.STDOUT,text=True),encoding='utf-8')
            print('Private core package ready; local-only resources intentionally absent')
