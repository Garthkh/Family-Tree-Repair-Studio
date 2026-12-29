"""Q10C experimental Legacy deletion-copy writer. Exact verified reference only.
Uses common repair snapshots, Jackcess for mutations, MDB Tools for independent
full-row verification, and common TreeModel comparison before publishing.
"""
import collections
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from legacy_tools import mdb_tool
import tempfile
from datetime import datetime
from legacy_database import rows, run
from rm_native import same_model, normal_children
from tree_model import TreeModel

REFERENCE = 'f18732357db64830bd2baa1c0e7685c988312c0b088e16f242003ca500ceead3'
JARS = {'jackcess-4.0.11.jar':'de4e6daafd27163ab4f8f3fdb086f9a5a5e2044d93db24d00eebe9946bf09f7d',
'commons-lang3-3.18.0.jar':'4eeeae8d20c078abb64b015ec158add383ac581571cddc45c68f0c9ae0230720',
'commons-logging-1.2.jar':'daddea1ea0be0f56978ab3006b8ac92834afeefbd9b7e4e6316fca57df0fa636'}
KEYS = dict(tblIR='IDIR',tblMR='IDMR',tblCR='IDCR',tblER='IDER',tblEX='IDEX',tblNX='IDNX',tblSX='IDSX')

def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def require(test,message):
    if not test: raise ValueError(message)

def read_all(p):
    return {t:list(rows(p,t)) for t in subprocess.check_output([mdb_tool('mdb-tables'),'-1',str(p)],text=True).splitlines() if t}

def multiset(rr):
    return collections.Counter(tuple(sorted(r.items())) for r in rr)

def deletion_scope(engine):
    require(bool(engine.history),'Perform a repair first.')
    before=engine.history[0][1]; m=engine.model; after=engine.snapshot()
    removed=set(before['people'])-set(m.people); gone=set(before['families'])-set(m.families)
    require(bool(removed),'Q10C supports Legacy deletions only, not moves or insertions.')
    require(not getattr(m,'transferred_records',{}),'Native insertion is not supported.')
    for k in ('people','names','name_parts','sort_keys'):
        require({p:v for p,v in before[k].items() if p not in removed}==getattr(m,k),'Unexpected personal changes.')
    expected_f={}; expected_c={}
    for f,parents in before['families'].items():
        pp=tuple(0 if p in removed else p for p in parents)
        cc=[p for p in before['children'].get(f,[]) if p not in removed]
        if not any(pp) and not cc and removed.intersection(set(parents)|set(before['children'].get(f,[]))): continue
        expected_f[f]=pp
        if cc: expected_c[f]=cc
    require(expected_f==m.families and normal_children(expected_c)==normal_children(m.children),'Q10C supports approved deletion only; no combined moves or other relationship changes.')
    require(not engine.integrity_errors(),'Working tree contains structural errors.')
    return before,after,removed,gone

def plan_tables(tables,removed,gone,after):
    # Each mutation is keyed by the native primary/unique record identifier.
    # Reference hash gate in save_repair_copy limits this first release to the
    # examined schema/data, including unhandled optional tables.
    out={t:[dict(r) for r in rr] for t,rr in tables.items()}; ops=[]
    def number(r,k): return int(r[k])
    def drop(t,pred):
        keep=[]
        for r in out[t]:
            if pred(r): ops.append(('D',t,KEYS[t],r[KEYS[t]]))
            else: keep.append(r)
        out[t]=keep
    def update(t,r,changes):
        for col,val in changes.items():
            val=str(val)
            if r[col]==val: continue
            # Strings updated here are empty or a simple timestamp.
            kind='N' if col in ('IDIRHusb','IDIRWife','HusbOrder','WifeOrder','HusbPrefMar','WifePrefMar','HusbBirthSD','WifeBirthSD') else 'S'
            ops.append(('U',t,KEYS[t],r[KEYS[t]],col,kind,val)); r[col]=val
    for t,k in KEYS.items():
        keys=[r[k] for r in out[t]]; require(len(keys)==len(set(keys)),f'Duplicate keys in {t}.')
    person_internal={number(r,'ID') for r in out['tblIR'] if number(r,'IDIR') in removed}
    family_internal={number(r,'ID') for r in out['tblMR'] if number(r,'IDMR') in gone}
    require(len(person_internal)==len(removed) and len(family_internal)==len(gone),'Missing native identifiers.')
    require(all(number(r,'IDType') in (0,20) for r in out['tblER']),'Unverified event owner type.')
    events={number(r,'IDER') for r in out['tblER'] if (number(r,'IDType')==0 and number(r,'IDIDOwner') in person_internal) or (number(r,'IDType')==20 and number(r,'IDIDOwner') in family_internal)}
    require(all((number(r,'IDType'),number(r,'IDERType')) in ((0,0),(20,20)) and number(r,'IDRO')==0 for r in out['tblEX']),'Shared or unverified event associations.')
    require(all((number(r,'IDER') in events)==((number(r,'IDType')==0 and number(r,'IDIR') in removed) or (number(r,'IDType')==20 and number(r,'IDIR') in gone)) for r in out['tblEX']),'Event association mismatch.')
    require(not any(number(r,'Type') not in (1,2,3,4,5,20,30,31) for r in out['tblSX']),'Unknown citation owner type.')
    # Type 31 is not deletion-verified. Block even if potential visible/internal
    # owner overlaps, not just if the expected event ID would be removed.
    require(not any(number(r,'Type')==31 and number(r,'IDIME') in (events|gone|family_internal) for r in out['tblSX']),'Unverified family-event citation would be affected; no copy saved.')
    require(not any(number(r,'MarriedNameMarIDID')!=0 for r in out['tblNX']),'Married-name associations not verified.')
    drop('tblSX',lambda r:(number(r,'Type') in (1,2,3,4,5) and number(r,'IDIME') in removed) or (number(r,'Type')==20 and number(r,'IDIME') in gone) or (number(r,'Type')==30 and number(r,'IDIME') in events))
    drop('tblEX',lambda r:number(r,'IDER') in events)
    drop('tblER',lambda r:number(r,'IDER') in events)
    drop('tblNX',lambda r:number(r,'IDIR') in removed)
    drop('tblCR',lambda r:number(r,'IDIR') in removed or number(r,'IDMR') in gone)
    stamp=datetime.now(); updated={'Updated':stamp.strftime('%Y%m%d'),'UpdatedTime':stamp.strftime('%H:%M')}
    touched=set()
    for r in out['tblMR']:
        f=number(r,'IDMR')
        if not f or f in gone: continue
        for sex in ('Husb','Wife'):
            if number(r,'IDIR'+sex) in removed:
                other='Wife' if sex=='Husb' else 'Husb'; touched.add(number(r,'IDIR'+other))
                update('tblMR',r,{'IDIR'+sex:0,sex+'Order':0,sex+'PrefMar':0,sex+'Surname':'',sex+'GivenName':'',sex+'MarrSurname':'',sex+'BirthSD':-99999999,**updated})
    drop('tblMR',lambda r:number(r,'IDMR') in gone)
    drop('tblIR',lambda r:number(r,'IDIR') in removed)
    for r in out['tblIR']:
        p=number(r,'IDIR')
        if not p: continue
        require(number(r,'IDMRPref') not in gone and number(r,'IDMRParents') not in gone,'Surviving preferred family needs an unverified reassignment.')
        if p in touched: update('tblIR',r,updated)
    # Do not alter history/bookmark/settings tables or master records. Native
    # comparison showed history can retain deleted IDs; these are not tree links.
    require({number(r,'IDIR') for r in out['tblIR'] if number(r,'IDIR')}==set(after['people']),'Planned person set mismatch.')
    require({number(r,'IDMR'):(number(r,'IDIRHusb'),number(r,'IDIRWife')) for r in out['tblMR'] if number(r,'IDMR')}==after['families'],'Planned family set mismatch.')
    cc={}
    for r in sorted(out['tblCR'],key=lambda r:(number(r,'Order'),number(r,'IDIR'))): cc.setdefault(number(r,'IDMR'),[]).append(number(r,'IDIR'))
    require(normal_children(cc)==normal_children(after['children']),'Planned child links mismatch.')
    return out,ops

def save_repair_copy(source,target,engine):
    source=Path(source).resolve(strict=True); target=Path(target).resolve()
    require(source.suffix.lower()==target.suffix.lower()=='.fdb' and source!=target and not target.exists(),'Choose a new .fdb filename; existing files are protected.')
    require(digest(source)==REFERENCE,'Q10C is a test release for the exact maintained development reference (or identical copy) only.')
    before,after,removed,gone=deletion_scope(engine)
    require(same_model(TreeModel(source),before),'Source tree changed since opening; reopen it.')
    root=Path(__file__).resolve().parent
    jars=root.parent/'DEVELOPMENT_ZIPS'/'LEGACY_TOOLCHAIN'
    for name,h in JARS.items(): require((jars/name).is_file() and digest(jars/name)==h,'Missing or changed verified Jackcess dependency: '+name)
    expected,ops=plan_tables(read_all(source),removed,gone,after)
    # Work in a private temporary directory in local temporary storage.
    with tempfile.TemporaryDirectory(prefix='.ftrs_legacy_') as folder:
        temp=Path(folder)/'candidate.fdb'; shutil.copyfile(source,temp)
        require(digest(temp)==REFERENCE,'Source changed during copy.')
        plan=Path(folder)/'operations.tsv'; plan.write_text(''.join('\t'.join(op)+'\n' for op in ops),encoding='utf-8')
        cp=os.pathsep.join(str(jars/n) for n in JARS)
        compile_result=subprocess.run(['javac','-cp',cp,'-d',str(folder),str(root/'LegacyWrite.java')],capture_output=True,text=True,timeout=120)
        require(compile_result.returncode==0,'Jackcess helper compilation failed: '+compile_result.stderr[-3000:])
        result=subprocess.run(['java','-cp',cp+os.pathsep+str(folder),'LegacyWrite',str(temp),str(plan)],capture_output=True,text=True,timeout=180)
        require(result.returncode==0,'Jackcess write failed: '+result.stderr[-3000:])
        actual=read_all(temp)
        require(set(actual)==set(expected),'Table set changed.')
        for t in expected: require(multiset(actual[t])==multiset(expected[t]),'Independent full-row verification failed in '+t)
        require(same_model(TreeModel(temp),after),'Reopened database does not match approved repair.')
        require(digest(source)==REFERENCE,'Source changed during save.')
        # Publish only a validated copy; exclusive create even after the dialog.
        created=False
        try:
            with target.open('xb') as dst:
                created=True
                with temp.open('rb') as src: shutil.copyfileobj(src,dst)
                dst.flush(); os.fsync(dst.fileno())
            require(digest(target)==digest(temp),'Final copy checksum mismatch.')
        except BaseException:
            if created: target.unlink(missing_ok=True)
            raise
    return {'people':len(after['people']),'families':len(after['families']),'deleted_people':len(removed),'deleted_families':len(gone)}
