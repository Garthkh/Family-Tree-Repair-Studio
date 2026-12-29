"""Read-only Legacy JET4 adapter; requires MDB Tools on PATH."""
from legacy_tools import mdb_tool
import csv
import io
import subprocess
from pathlib import Path

def run(command, filename, *args):
    try:
        return subprocess.check_output([mdb_tool(command), str(Path(filename).resolve(strict=True)), *args], text=True, encoding='utf-8', stderr=subprocess.PIPE)
    except FileNotFoundError as exc:
        raise RuntimeError('Legacy reading requires MDB Tools. Restore the bundled runtime or install MDB Tools (Ubuntu: sudo apt install mdbtools).') from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f'Legacy database read failed: {exc.stderr}') from exc

def inspect_database(filename):
    tables = run('mdb-tables', filename).split()
    if not {'tblIR','tblMR','tblCR'}.issubset(tables):
        raise ValueError('Not a recognised Legacy family database.')
    return {t:int(run('mdb-count',filename,t).strip()) for t in tables}

def rows(filename, table):
    return csv.DictReader(io.StringIO(run('mdb-export',filename,table)))

def year(value):
    # Preliminary year-only interpretation; full Legacy date grammar unverified.
    y = value[6:10]
    return int(y) if len(y)==4 and y.isdigit() else 0

def load_tree(model, filename):
    model.people={}; model.names={}; model.name_parts={}; model.sort_keys={}
    for r in rows(filename,'tblIR'):
        p=int(r['IDIR'])
        if not p: continue
        g,s=r['GivenName'],r['Surname']; b,d=year(r['BirthD']),year(r['DeathD'])
        name=' '.join(x for x in (g,s) if x) or f'Person #{p}'
        model.people[p]=(name,f'{b or "?"} – {d or "?"}')
        model.names[p]=[name]; model.name_parts[p]=[(g.casefold().split(),s.casefold().strip())]
        model.sort_keys[p]=(s.casefold(),g.casefold(),b or 9999,p)
    model.families={int(r['IDMR']):(int(r['IDIRHusb']),int(r['IDIRWife'])) for r in rows(filename,'tblMR') if int(r['IDMR'])}
    children={}
    for r in rows(filename,'tblCR'):
        p,f=int(r['IDIR']),int(r['IDMR'])
        if p not in model.people or f not in model.families:
            raise ValueError(f'Invalid Legacy child link: person {p}, family {f}')
        children.setdefault(f,[]).append((int(r['Order'] or 0),p))
    model.children={f:[p for _,p in sorted(v)] for f,v in children.items()}
