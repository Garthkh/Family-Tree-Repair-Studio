"""Resolve MDB Tools without changing global PATH."""
import os, shutil, sys
from pathlib import Path

def mdb_tool(name):
    root=Path(__file__).resolve().parent
    exe=name+('.exe' if os.name=='nt' else '')
    roots=[Path(sys.executable).parent] if getattr(sys,'frozen',False) else []
    roots.extend([root,root.parent])
    for base in roots:
        for folder in (base/'runtime'/'mdbtools',base/'DEPENDENCIES'/'MDBTOOLS_WINDOWS'/'runtime'):
            candidate=folder/exe
            if candidate.is_file(): return str(candidate)
    found=shutil.which(name)
    if found: return found
    raise FileNotFoundError(f'MDB Tools executable {name} not found. Install MDB Tools or restore the bundled runtime.')
