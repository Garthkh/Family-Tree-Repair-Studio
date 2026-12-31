import os, sys
from pathlib import Path
if getattr(sys, 'frozen', False):
    root = Path(sys.executable).resolve().parent
    paths = [str(root/'runtime'/'java'/'bin'), str(root/'runtime'/'mdbtools')]
    os.environ['PATH'] = os.pathsep.join(paths + [os.environ.get('PATH', '')])
