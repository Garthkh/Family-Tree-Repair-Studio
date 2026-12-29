"""Q10N experimental native tree creation from a genuine empty destination.
This is a working-model projection, NOT a lossless native database converter.
Existing native repair-copy writers remain independent and unchanged.
"""
from pathlib import Path
from sqlite_paths import sqlite_readonly_uri
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
import base64, hashlib, os, re, shutil, sqlite3, subprocess, tempfile, uuid, calendar
from gedcom_export import profile, scope_families, date_value
from rm_native import schema, SCHEMA, collation, ref_errors, errors

LIMITATION = ('New native tree — limited field coverage: primary names, available sex, birth/death/'
              'christening/burial dates and places, living status where available, and family links only. Alternate names, '
              'marriage facts, other events, notes, sources, citations, media, privacy and '
              'relationship qualifiers are NOT carried across. Some native source dates/places '
              'are not available in the current working model. Unmapped dates are retained as text in RootsMagic or in Legacy event notes, not as structured dates. This is not a full conversion or backup.')
MONTHS={s.upper():i for i,s in enumerate(calendar.month_abbr) if i}

def require(ok,msg):
    if not ok: raise ValueError(msg)

def digest(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()

# Exact genuine templates supplied for development; used for development testing.
TEMPLATE_HASHES = {'.rmtree': '5af6566e3d19c76d66dd0278d4ae4bf17f93da45cf5ebc2de77841835402fc68', '.fdb': '6d5d787131bf1ee06f1c07387c224a84262cb321dcbe2665cd819838fda06e28'}

def bundled_template(ext):
    require(ext in TEMPLATE_HASHES, 'Unsupported native output format.')
    path=Path(__file__).resolve().parent/('FTRS_BLANK'+ext)
    require(path.is_file() and digest(path)==TEMPLATE_HASHES[ext], 'Internal '+ext+' template missing or changed; restore the verified application resource.')
    return path

def parsed_date(value):
    raw=str(value or '').strip()
    if raw in ('','?','0','0000'): return '',0,0,0,''
    s=date_value(raw)
    m=re.fullmatch(r'(?:(ABT) )?(?:(\d{1,2}) )?(?:([A-Z]{3}) )?(\d{1,4})',s)
    if m:
        abt,d,mon,y=m.groups(); y=int(y); d=int(d or 0); mo=MONTHS.get(mon,0)
        if 1<=y<=6383 and (not mon or mo) and (not d or (mo and d<=calendar.monthrange(y,mo)[1])):
            return raw,y,mo,d,abt or ''
    return raw,0,0,0,'TEXT'

def rm_date(value):
    raw,y,m,d,q=parsed_date(value)
    if not raw: return '.',9223372036854775807,0
    if q=='TEXT': return 'T'+raw,9223372036854775807,0
    return f'D.+{y:04d}{m:02d}{d:02d}.'+('A' if q else '.')+'+00000000..', ((10000+y)<<49)+(m<<45)+(d<<39)+0x3fff0000c, y

def legacy_date(value):
    raw,y,m,d,q=parsed_date(value)
    if not raw: return '',-99999999,''
    if q=='TEXT': return '',-99999999,'Original date text: '+raw
    return ('10' if q else '00')+f'{d:02d}{m:02d}{y:04d}00000000', y*10000+m*100+d,''

def native_records(model):
    filename=getattr(model,'source_filename',None)
    if not filename: return {}
    path=Path(filename); result={}
    require(digest(path)==getattr(model,'source_fingerprint',None),'Source changed since opening; reopen before native export.')
    if path.suffix.lower()=='.rmtree':
        with closing(sqlite3.connect(sqlite_readonly_uri(path),uri=True)) as db:
            for p,sex,living in db.execute('SELECT PersonID,Sex,Living FROM PersonTable NOT INDEXED'):
                result[p]={'Sex':{0:'M',1:'F',2:'U'}.get(sex,'U'), '_living':{0:False,1:True}.get(living)}
            for p,g,s in db.execute('SELECT OwnerID,Given,Surname FROM NameTable NOT INDEXED WHERE IsPrimary=1'):
                if p in result: result[p].update({'Given names':g or '', 'Family name':s or ''})
            sql="""SELECT e.OwnerID,f.GedcomTag,e.Date,p.Name FROM EventTable e NOT INDEXED JOIN FactTypeTable f ON f.FactTypeID=e.EventType LEFT JOIN PlaceTable p ON p.PlaceID=e.PlaceID WHERE e.OwnerType=0 AND f.GedcomTag IN ('BIRT','DEAT','CHR','BAPM','BURI') ORDER BY e.IsPrimary DESC,e.EventID"""
            for p,tag,d,place in db.execute(sql):
                if p not in result: continue
                label={'BIRT':'Birth','DEAT':'Death','CHR':'Baptism','BAPM':'Baptism','BURI':'Burial'}[tag]
                if d and d!='.': result[p].setdefault(label+' Date',decode_rm_date(d))
                if place: result[p].setdefault(label+' Place',place)
    elif path.suffix.lower()=='.fdb':
        from legacy_database import rows
        places={int(r['IDLR']):r['Location'] for r in rows(path,'tblLR')}
        for r in rows(path,'tblIR'):
            p=int(r['IDIR']); result[p]={'Sex':{'0':'M','1':'F','2':'U'}.get(r['Gender'],'U'),'Given names':r['GivenName'],'Family name':r['Surname'], '_living':{'0':True,'1':False}.get(str(r.get('Living','')).strip())}
            for base,label in [('Birth','Birth'),('Death','Death'),('Chris','Baptism'),('Buried','Burial')]:
                d=r[base+'D']; place=places.get(int(r['IDLR'+base] or 0),'')
                if d: result[p][label+' Date']=decode_legacy_date(d)
                if place: result[p][label+' Place']=place
    return result

def formatted_date(y,m,d,q=''):
    if not y or (m and not 1<=m<=12): return ''
    return ' '.join(x for x in (q,str(d) if d else '',calendar.month_abbr[m].upper() if m else '',str(y)) if x)

def decode_rm_date(d):
    if d.startswith('T'): return d[1:]
    match=re.fullmatch(r'D\.\+(\d{4})(\d{2})(\d{2})\.([.A])\+00000000\.\.',d)
    if match:
        y,m,day,q=match.groups(); return formatted_date(int(y),int(m),int(day),'ABT' if q=='A' else '') or 'Unmapped RootsMagic date: '+d
    return 'Unmapped RootsMagic date: '+d

def decode_legacy_date(d):
    match=re.fullmatch(r'(00|10)(\d{2})(\d{2})(\d{4})00000000',d)
    if match:
        q,day,m,y=match.groups(); return formatted_date(int(y),int(m),int(day),'ABT' if q=='10' else '') or 'Unmapped Legacy date: '+d
    return 'Unmapped Legacy date: '+d

# Q10P: canonical living status, independent of native storage convention.
# Death/burial evidence takes precedence over an inconsistent living flag.
# Unknown status without evidence is conservatively treated as living;
# never infer death merely from age or missing data.
def living_status(events, source_living=None, explicit_death=False):
    missing={'','?','0','0000','UNKNOWN','UNSPECIFIED'}
    def present(value):
        return str(value or '').strip().upper() not in missing
    if explicit_death or any(present(value) for tag in ('DEAT','BURI') for value in events[tag]):
        return False
    return source_living if isinstance(source_living,bool) else True

def project(model,ids,whole,records=None):
    groups,boundary=scope_families(model,ids,whole)
    require(not getattr(model,'link_warnings',[]),'Unresolved source links. Review before saving.')
    require(all(pair[0] or pair[1] or kids for pair,kids in groups.values()),'Empty family in selection.')
    mapping={p:i for i,p in enumerate(sorted(ids),1)}
    people={}; fam={}; kids={}; warnings=[]
    metadata=native_records(model) if records is None else {}
    for p,i in mapping.items():
        r=profile(model,p,records)
        if p not in getattr(model,'transferred_records',{}): r.update(metadata.get(p,{}))
        name=str(r.get('Name') or model.people[p][0]); given=r.get('Given names',r.get('Given Names')); sur=r.get('Family name',r.get('Surname'))
        if r.get('_gedcom_name') and '/' in r['_gedcom_name']:
            chunks=r['_gedcom_name'].split('/'); given,sur=chunks[0].strip(),chunks[1].strip()
            if len(chunks)>2 and chunks[2].strip(): warnings.append('Name suffix not mapped: '+name)
        if given is None: given='' if sur else name
        if sur is None: sur=''
        sex=str(r.get('Sex','')).upper(); sex={'M':0,'F':1}.get(sex,2)
        events={tag:(str(r.get(label+' Date') or ''),str(r.get(label+' Place') or '')) for label,tag in [('Birth','BIRT'),('Death','DEAT'),('Baptism','CHR'),('Burial','BURI')]}
        doc=getattr(model,'document',None); xid=getattr(model,'xrefs',{}).get(p)
        explicit_death=False
        if doc and xid and p not in getattr(model,'transferred_records',{}):
            explicit_death=any(level==1 and tag in ('DEAT','BURI') and str(value).strip().upper()=='Y'
                               for level,tag,value in doc.by_id.get(xid,(None,None,[]))[2])
        people[i]=(str(given),str(sur),sex,events,living_status(events,r.get('_living'),explicit_death))
    for j,(f,(pair,children)) in enumerate(sorted(groups.items()),1):
        fam[j]=tuple(mapping.get(p,0) for p in pair); kids[j]=[mapping[p] for p in children]
    # A parent role does not prove a person's sex. Preserve unknown or recorded value.
    return people,fam,kids,boundary,warnings

def preferences(fam,kids):
    parents=defaultdict(list); spouses=defaultdict(list)
    for f,pair in fam.items():
        for p in pair:
            if p: spouses[p].append(f)
        for p in kids[f]: parents[p].append(f)
    return parents,spouses

def write_rm(template,path,people,fam,kids):
    with closing(sqlite3.connect(sqlite_readonly_uri(template),uri=True)) as src, closing(sqlite3.connect(path)) as db:
        src.backup(db); db.create_collation('RMNOCASE',collation)
        require(schema(db)==SCHEMA,'Blank RootsMagic schema differs from verified RM11 reference.')
        keep={'ConfigTable','FactTypeTable','RoleTable','SourceTemplateTable','FANTypeTable'}
        # The genuine RM11 blank includes built-in temple/place records.
        # Permit them only in the exact verified template, and leave them intact.
        genuine = digest(template)==TEMPLATE_HASHES['.rmtree']
        if genuine: keep.add('PlaceTable')
        baseline_errors=errors(db)
        known_template_errors={'row 154 missing from index idxSourceTemplateName','row 320 missing from index idxSourceTemplateName'}
        require(not baseline_errors or (genuine and baseline_errors<=known_template_errors),'Unexpected template integrity errors: '+str(sorted(baseline_errors)))
        for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"):
            if t not in keep: require(not db.execute(f'SELECT 1 FROM "{t}" NOT INDEXED LIMIT 1').fetchone(),'Template is not empty: '+t)
        require(not ref_errors(db),'Blank RootsMagic template has unresolved references.')
        stamp=(datetime.now(timezone.utc)-datetime(1899,12,30,tzinfo=timezone.utc)).total_seconds()/86400
        def insert(t,**values):
            # Explicit defaults matching the inspected reference for unspecified fields.
            fields={c[1]:('' if c[2].upper().startswith('TEXT') else 0) for c in db.execute(f'PRAGMA table_info({t})')}
            fields.update(values)
            if 'UTCModDate' in fields: fields['UTCModDate']=stamp
            db.execute(f'INSERT INTO {t}('+','.join(fields)+') VALUES('+','.join('?' for _ in fields)+')',tuple(fields.values()))
        parent,spouse=preferences(fam,kids); places={}; eid=0; cid=0
        place_start=db.execute('SELECT coalesce(max(PlaceID),0) FROM PlaceTable').fetchone()[0]
        types=dict(db.execute("SELECT GedcomTag,FactTypeID FROM FactTypeTable WHERE GedcomTag IN ('BIRT','DEAT','CHR','BURI')"))
        require(set(types)=={'BIRT','DEAT','CHR','BURI'},'Missing built-in RootsMagic fact types.')
        for p,(g,s,sex,events,living) in people.items():
            insert('PersonTable',PersonID=p,UniqueID=uuid.uuid4().hex.upper()+ '0000',Sex=sex,ParentID=next(iter(parent[p]),0),SpouseID=next(iter(spouse[p]),0),Living=int(living))
            insert('NameTable',NameID=p,OwnerID=p,Given=g,Surname=s,GivenMP=g,SurnameMP=s,IsPrimary=1,Date='.',SortDate=9223372036854775807,BirthYear=rm_date(events['BIRT'][0])[2],DeathYear=rm_date(events['DEAT'][0])[2])
            for tag,(raw,place) in events.items():
                date,sort,_=rm_date(raw)
                if date=='.' and not place: continue
                if place and place not in places:
                    places[place]=place_start+len(places)+1; insert('PlaceTable',PlaceID=places[place],Name=place,Reverse=', '.join(reversed([x.strip() for x in place.split(',')])))
                eid+=1; insert('EventTable',EventID=eid,EventType=types[tag],OwnerType=0,OwnerID=p,PlaceID=places.get(place,0),Date=date,SortDate=sort,IsPrimary=1)
        for f,(a,b) in fam.items():
            insert('FamilyTable',FamilyID=f,FatherID=a,MotherID=b,HusbOrder=spouse[a].index(f) if a else 0,WifeOrder=spouse[b].index(f) if b else 0)
            for i,p in enumerate(kids[f],1):
                cid+=1; insert('ChildTable',RecID=cid,ChildID=p,FamilyID=f,ChildOrder=i)
        db.commit()
        require(not (errors(db)-baseline_errors),'New RootsMagic SQLite integrity errors detected.')
        # RMNOCASE is proprietary; the two known template index warnings under
        # Python casefold are not evidence of new corruption. Native RM testing required.
        require(not ref_errors(db),'RootsMagic output has unresolved references.')
        require(dict(db.execute('SELECT PersonID,Living FROM PersonTable NOT INDEXED'))=={p:int(v[4]) for p,v in people.items()},'RootsMagic living status read-back differs.')
    from tree_model import TreeModel
    verify_model(TreeModel(path),people,fam,kids)

def verify_model(m,people,fam,kids):
    require(set(m.people)==set(people),'Reopened person IDs differ.')
    require(m.families==fam,'Reopened family links differ.')
    require({f:list(v) for f,v in m.children.items() if v}=={f:v for f,v in kids.items() if v},'Reopened child links differ.')
    for p,(g,s,sex,events,living) in people.items():
        require(m.people[p][0]==(' '.join(x for x in (g,s) if x) or f'Person #{p}'),'Reopened primary name differs.')

def write_legacy(template,path,people,fam,kids,folder):
    from legacy_native import JARS
    root=Path(__file__).resolve().parent
    jars=root.parent/'DEVELOPMENT_ZIPS'/'LEGACY_TOOLCHAIN'
    for n,h in JARS.items(): require((jars/n).is_file() and digest(jars/n)==h,'Missing verified Java dependency: '+n)
    shutil.copyfile(template,path)
    parent,spouse=preferences(fam,kids); places={}; plan=[]
    def add(t,**kw):
        line=[t]
        for k,v in kw.items():
            line.extend([k,('N'+str(v)) if isinstance(v,int) else 'S'+base64.b64encode(str(v).encode()).decode()])
        plan.append('\t'.join(line))
    def place_id(place):
        if not place: return 1
        if place not in places:
            places[place]=len(places)+2; add('tblLR',IDLR=places[place],Location=place,SortedLocation=place,ShortName=place)
        return places[place]
    stamp=datetime.now(); dates=dict(Added=int(stamp.strftime('%Y%m%d')),Updated=int(stamp.strftime('%Y%m%d')),AddedTime=stamp.strftime('%H:%M'),UpdatedTime=stamp.strftime('%H:%M'))
    for p,(g,s,sex,events,living) in people.items():
        values={}
        for tag,base in [('BIRT','Birth'),('DEAT','Death'),('CHR','Chris'),('BURI','Buried')]:
            raw,place=events[tag]; d,sort,note=legacy_date(raw)
            values.update({base+'D':d,base+'SD':sort,'IDLR'+base:place_id(place),base+'Note':note})
        add('tblIR',IDIR=p,GivenName=g,Surname=s,Gender=sex,IDMRParents=next(iter(parent[p]),0),IDMRPref=next(iter(spouse[p]),0),IDAR=0,IntelliShare=uuid.uuid4().hex.upper(),Living=int(not living),**dates,**values)
    for f,(a,b) in fam.items():
        values={}
        for label,p in [('Husb',a),('Wife',b)]:
            if p:
                g,s,_,e,_=people[p]; values.update({label+'Surname':s,label+'GivenName':g,label+'BirthSD':legacy_date(e['BIRT'][0])[1],label+'Order':spouse[p].index(f),label+'PrefMar':int(spouse[p][0]==f)})
        add('tblMR',IDMR=f,IDIRHusb=a,IDIRWife=b,IDTRSeal=1,**dates,**values)
        for i,p in enumerate(kids[f]): add('tblCR',IDMR=f,IDIR=p,Order=i,PrefChild=int(i==0),IDCS=1,IDCPDad=1,IDCPMom=1,ParSealSD=-99999999,IDTRParSeal=1)
    planfile=Path(folder)/'creation.tsv'; planfile.write_text('\n'.join(plan)+'\n',encoding='utf8')
    cp=os.pathsep.join(str(jars/n) for n in JARS)
    result=subprocess.run(['javac','-cp',cp,'-d',str(folder),str(root/'LegacyCreate.java')],capture_output=True,text=True,timeout=120)
    require(result.returncode==0,'Legacy helper compilation failed: '+result.stderr[-2500:])
    result=subprocess.run(['java','-cp',cp+os.pathsep+str(folder),'LegacyCreate',str(path),str(planfile)],capture_output=True,text=True,timeout=180)
    require(result.returncode==0,'Legacy creation/verification failed: '+result.stderr[-3000:])
    # Independent verification through the original MDB Tools reader if available.
    from tree_model import TreeModel
    verify_model(TreeModel(path),people,fam,kids)

def create_native(template,target,projection):
    template=Path(template).resolve(strict=True); target=Path(target).resolve(); ext=target.suffix.lower()
    require(ext in ('.rmtree','.fdb') and template.suffix.lower()==ext and target!=template and not target.exists(),'Choose a new output filename and a different blank template of the requested format.')
    people,fam,kids,_,_=projection
    require(bool(people),'No people to save.')
    original=digest(template)
    with tempfile.TemporaryDirectory(prefix='.ftrs_create_',dir=None if ext=='.fdb' else target.parent) as folder:
        candidate=Path(folder)/('candidate'+ext)
        if ext=='.rmtree': write_rm(template,candidate,people,fam,kids)
        else: write_legacy(template,candidate,people,fam,kids,folder)
        require(digest(template)==original,'Destination template changed during save.')
        made=False
        try:
            with target.open('xb') as out:
                made=True
                with candidate.open('rb') as inp: shutil.copyfileobj(inp,out)
                out.flush(); os.fsync(out.fileno())
            require(digest(candidate)==digest(target),'Output copy hash mismatch.')
        except BaseException:
            if made: target.unlink(missing_ok=True)
            raise
    return target


def save_unchanged(source,target,model):
    from repair_engine import RepairEngine
    from rm_native import same_model
    from tree_model import TreeModel
    source=Path(source).resolve(strict=True); target=Path(target).resolve()
    require(source!=target and source.suffix.lower()==target.suffix.lower() and not target.exists(),'Choose a new output filename.')
    baseline=digest(source)
    require(baseline==getattr(model,'source_fingerprint',None),'Source changed since opening.')
    require(same_model(TreeModel(source),RepairEngine(model).snapshot()) and not getattr(model,'transferred_records',{}),'Working tree contains changes.')
    with tempfile.TemporaryDirectory(prefix='.ftrs_copy_',dir=target.parent) as folder:
        candidate=Path(folder)/('candidate'+source.suffix)
        if source.suffix.lower()=='.rmtree':
            with closing(sqlite3.connect(sqlite_readonly_uri(source),uri=True)) as src, closing(sqlite3.connect(candidate)) as dst: src.backup(dst)
        else: shutil.copyfile(source,candidate)
        require(digest(source)==baseline and same_model(TreeModel(candidate),RepairEngine(model).snapshot()),'Unchanged copy verification failed.')
        made=False
        try:
            with target.open('xb') as out:
                made=True
                with candidate.open('rb') as inp: shutil.copyfileobj(inp,out)
                out.flush(); os.fsync(out.fileno())
            require(digest(candidate)==digest(target),'Output copy hash mismatch.')
        except BaseException:
            if made: target.unlink(missing_ok=True)
            raise
    return target
