"""Q9B: native RootsMagic repair COPY writer, for the verified schema.
Only existing profiles/families and parental links; never changes source.
Owner type mapping: 0 person, 1 family, 2 event, 7 name, 3 source,
4 citation, 5 place (SQLite Tools for RootsMagic RM8 ownership reference).
Master citations/sources/places retained, even when no longer linked.
"""
import sqlite3
from pathlib import Path
from contextlib import closing
from collections import defaultdict
from tree_model import TreeModel
from sqlite_paths import sqlite_readonly_uri

# Schema signature from the supplied RM11 reference database; refuse other
# structures rather than apply guessed relationship/dependency rules.
SCHEMA = (('index', 'idxAddressName', 'CREATE INDEX idxAddressName ON AddressTable (Name)'), ('index', 'idxChildFamilyID', 'CREATE INDEX idxChildFamilyID ON ChildTable (FamilyID)'), ('index', 'idxChildID', 'CREATE INDEX idxChildID ON ChildTable (ChildID)'), ('index', 'idxChildOrder', 'CREATE INDEX idxChildOrder ON ChildTable (ChildOrder)'), ('index', 'idxCitationLinkOwnerID', 'CREATE INDEX idxCitationLinkOwnerID ON CitationLinkTable (OwnerID)'), ('index', 'idxCitationName', 'CREATE INDEX idxCitationName ON CitationTable (CitationName)'), ('index', 'idxCitationSourceID', 'CREATE INDEX idxCitationSourceID ON CitationTable (SourceID)'), ('index', 'idxDnaId1', 'CREATE INDEX idxDnaId1 ON DNATable (ID1)'), ('index', 'idxDnaId2', 'CREATE INDEX idxDnaId2 ON DNATable (ID2)'), ('index', 'idxExclusionIndex', 'CREATE UNIQUE INDEX idxExclusionIndex ON ExclusionTable (ExclusionType, ID1, ID2)'), ('index', 'idxFANTypeName', 'CREATE INDEX idxFANTypeName ON FANTypeTable (Name)'), ('index', 'idxFactTypeAbbrev', 'CREATE INDEX idxFactTypeAbbrev ON FactTypeTable (Abbrev)'), ('index', 'idxFactTypeGedcomTag', 'CREATE INDEX idxFactTypeGedcomTag ON FactTypeTable (GedcomTag)'), ('index', 'idxFactTypeName', 'CREATE INDEX idxFactTypeName ON FactTypeTable (Name)'), ('index', 'idxFamilyFatherID', 'CREATE INDEX idxFamilyFatherID ON FamilyTable (FatherID)'), ('index', 'idxFamilyMotherID', 'CREATE INDEX idxFamilyMotherID ON FamilyTable (MotherID)'), ('index', 'idxFanId1', 'CREATE INDEX idxFanId1 ON FANTable (ID1)'), ('index', 'idxFanId2', 'CREATE INDEX idxFanId2 ON FANTable (ID2)'), ('index', 'idxGiven', 'CREATE INDEX idxGiven ON NameTable (Given)'), ('index', 'idxGivenMP', 'CREATE INDEX idxGivenMP ON NameTable (GivenMP)'), ('index', 'idxHealthOwnerId', 'CREATE INDEX idxHealthOwnerId ON HealthTable (OwnerID)'), ('index', 'idxLinkAncestryRmId', 'CREATE INDEX idxLinkAncestryRmId ON AncestryTable (rmID)'), ('index', 'idxLinkAncestryanID', 'CREATE INDEX idxLinkAncestryanID ON AncestryTable (anID)'), ('index', 'idxLinkRmId', 'CREATE INDEX idxLinkRmId ON FamilySearchTable (rmID)'), ('index', 'idxLinkfsID', 'CREATE INDEX idxLinkfsID ON FamilySearchTable (fsID)'), ('index', 'idxMediaFile', 'CREATE INDEX idxMediaFile ON MultimediaTable (MediaFile)'), ('index', 'idxMediaOwnerID', 'CREATE INDEX idxMediaOwnerID ON MediaLinkTable (OwnerID)'), ('index', 'idxMediaURL', 'CREATE INDEX idxMediaURL ON MultimediaTable (URL)'), ('index', 'idxNameOwnerID', 'CREATE INDEX idxNameOwnerID ON NameTable (OwnerID)'), ('index', 'idxNamePrimary', 'CREATE INDEX idxNamePrimary ON NameTable (IsPrimary)'), ('index', 'idxOwnerDate', 'CREATE INDEX idxOwnerDate ON EventTable (OwnerID,SortDate)'), ('index', 'idxOwnerEvent', 'CREATE INDEX idxOwnerEvent ON EventTable (OwnerID,EventType)'), ('index', 'idxPayloadType', 'CREATE INDEX idxPayloadType ON PayloadTable (RecType)'), ('index', 'idxPlaceAbbrev', 'CREATE INDEX idxPlaceAbbrev ON PlaceTable (Abbrev)'), ('index', 'idxPlaceName', 'CREATE INDEX idxPlaceName ON PlaceTable (Name)'), ('index', 'idxRecType', 'CREATE INDEX idxRecType ON ConfigTable (RecType)'), ('index', 'idxReversePlaceName', 'CREATE INDEX idxReversePlaceName ON PlaceTable (Reverse)'), ('index', 'idxRoleEventType', 'CREATE INDEX idxRoleEventType ON RoleTable (EventType)'), ('index', 'idxSourceName', 'CREATE INDEX idxSourceName ON SourceTable (Name)'), ('index', 'idxSourceTemplateName', 'CREATE INDEX idxSourceTemplateName ON SourceTemplateTable (Name)'), ('index', 'idxSurname', 'CREATE INDEX idxSurname ON NameTable (Surname)'), ('index', 'idxSurnameGiven', 'CREATE INDEX idxSurnameGiven ON NameTable (Surname, Given, BirthYear, DeathYear)'), ('index', 'idxSurnameGivenMP', 'CREATE INDEX idxSurnameGivenMP ON NameTable (SurnameMP, GivenMP, BirthYear, DeathYear)'), ('index', 'idxSurnameMP', 'CREATE INDEX idxSurnameMP ON NameTable (SurnameMP)'), ('index', 'idxTagType', 'CREATE INDEX idxTagType ON TagTable (TagType)'), ('index', 'idxTaskName', 'CREATE INDEX idxTaskName ON TaskTable (Name)'), ('index', 'idxTaskOwnerID', 'CREATE INDEX idxTaskOwnerID ON TaskLinkTable (OwnerID)'), ('index', 'idxWitnessEventID', 'CREATE INDEX idxWitnessEventID ON WitnessTable (EventID)'), ('index', 'idxWitnessPersonID', 'CREATE INDEX idxWitnessPersonID ON WitnessTable (PersonID)'), ('table', 'AddressLinkTable', 'CREATE TABLE AddressLinkTable (LinkID INTEGER PRIMARY KEY, OwnerType INTEGER, AddressID INTEGER, OwnerID INTEGER, AddressNum INTEGER, Details TEXT, UTCModDate FLOAT )'), ('table', 'AddressTable', 'CREATE TABLE AddressTable (AddressID INTEGER PRIMARY KEY, AddressType INTEGER, Name TEXT COLLATE RMNOCASE, Street1 TEXT, Street2 TEXT, City TEXT, State TEXT, Zip TEXT, Country TEXT, Phone1 TEXT, Phone2 TEXT, Fax TEXT, Email TEXT, URL TEXT, Latitude INTEGER, Longitude INTEGER, Note TEXT, UTCModDate FLOAT )'), ('table', 'AncestryTable', 'CREATE TABLE AncestryTable (LinkID INTEGER PRIMARY KEY, LinkType INTEGER, rmID INTEGER, anID TEXT, Modified INTEGER, anVersion TEXT, anDate FLOAT, Status INTEGER, UTCModDate FLOAT, TreeID TEXT)'), ('table', 'ChildTable', 'CREATE TABLE ChildTable (RecID INTEGER PRIMARY KEY, ChildID INTEGER, FamilyID INTEGER, RelFather INTEGER, RelMother INTEGER, ChildOrder INTEGER, IsPrivate INTEGER, ProofFather INTEGER, ProofMother INTEGER, Note TEXT, UTCModDate FLOAT )'), ('table', 'CitationLinkTable', 'CREATE TABLE CitationLinkTable (LinkID INTEGER PRIMARY KEY, CitationID INTEGER, OwnerType INTEGER, OwnerID INTEGER, SortOrder INTEGER, Quality TEXT, IsPrivate INTEGER, Flags INTEGER, UTCModDate FLOAT )'), ('table', 'CitationTable', 'CREATE TABLE CitationTable (CitationID INTEGER PRIMARY KEY, SourceID INTEGER, Comments TEXT, ActualText TEXT, RefNumber TEXT, Footnote TEXT, ShortFootnote TEXT, Bibliography TEXT, Fields BLOB, UTCModDate FLOAT, CitationName TEXT COLLATE RMNOCASE )'), ('table', 'ConfigTable', 'CREATE TABLE ConfigTable (RecID INTEGER PRIMARY KEY, RecType INTEGER, Title TEXT, DataRec BLOB, UTCModDate FLOAT )'), ('table', 'DNATable', 'CREATE TABLE DNATable (RecID INTEGER PRIMARY KEY, ID1 INTEGER, ID2 INTEGER, Label1 TEXT, Label2 TEXT, DNAProvider INTEGER, SharedCM FLOAT, SharedPercent FLOAT, LargeSeg FLOAT, SharedSegs INTEGER, Date TEXT, Relate1 INTEGER, Relate2 INTEGER, CommonAnc INTEGER, CommonAncType INTEGER, Verified INTEGER, Note TEXT, UTCModDate FLOAT )'), ('table', 'EventTable', 'CREATE TABLE EventTable (EventID INTEGER PRIMARY KEY, EventType INTEGER, OwnerType INTEGER, OwnerID INTEGER, FamilyID INTEGER, PlaceID INTEGER, SiteID INTEGER, Date TEXT, SortDate BIGINT, IsPrimary INTEGER, IsPrivate INTEGER, Proof INTEGER, Status INTEGER, Sentence TEXT, Details TEXT, Note TEXT, UTCModDate FLOAT )'), ('table', 'ExclusionTable', 'CREATE TABLE ExclusionTable (RecID INTEGER PRIMARY KEY, ExclusionType INTEGER, ID1 INTEGER, ID2 INTEGER, UTCModDate FLOAT )'), ('table', 'FANTable', 'CREATE TABLE FANTable (FanID INTEGER PRIMARY KEY, ID1 INTEGER, ID2 INTEGER, FanTypeID INTEGER, PlaceID INTEGER, SiteID INTEGER, Date TEXT, SortDate BIGINT, Description TEXT, Note TEXT, UTCModDate FLOAT )'), ('table', 'FANTypeTable', 'CREATE TABLE FANTypeTable (FANTypeID INTEGER PRIMARY KEY, Name TEXT COLLATE RMNOCASE, Role1 TEXT, Role2 TEXT, Sentence1 TEXT, Sentence2 TEXT, UTCModDate FLOAT )'), ('table', 'FactTypeTable', 'CREATE TABLE FactTypeTable (FactTypeID INTEGER PRIMARY KEY, OwnerType INTEGER, Name TEXT COLLATE RMNOCASE, Abbrev TEXT, GedcomTag TEXT, UseValue INTEGER, UseDate INTEGER, UsePlace INTEGER, Sentence TEXT, Flags INTEGER, UTCModDate FLOAT )'), ('table', 'FamilySearchTable', 'CREATE TABLE FamilySearchTable (LinkID INTEGER PRIMARY KEY, LinkType INTEGER, rmID INTEGER, fsID TEXT, Modified INTEGER, fsVersion TEXT, fsDate FLOAT, Status INTEGER, UTCModDate FLOAT, TreeID TEXT)'), ('table', 'FamilyTable', 'CREATE TABLE FamilyTable (FamilyID INTEGER PRIMARY KEY, FatherID INTEGER, MotherID INTEGER, ChildID INTEGER, HusbOrder INTEGER, WifeOrder INTEGER, IsPrivate INTEGER, Proof INTEGER, SpouseLabel INTEGER, FatherLabel INTEGER, MotherLabel INTEGER, SpouseLabelStr TEXT, FatherLabelStr TEXT, MotherLabelStr TEXT, Note TEXT, UTCModDate FLOAT )'), ('table', 'GroupTable', 'CREATE TABLE GroupTable (RecID INTEGER PRIMARY KEY, GroupID INTEGER, StartID INTEGER, EndID INTEGER, UTCModDate FLOAT )'), ('table', 'HealthTable', 'CREATE TABLE HealthTable (RecID INTEGER PRIMARY KEY, OwnerID INTEGER, Condition INTEGER, SubCondition TEXT, Date FLOAT, Note TEXT, UTCModDate FLOAT )'), ('table', 'MediaLinkTable', 'CREATE TABLE MediaLinkTable (LinkID INTEGER PRIMARY KEY, MediaID INTEGER, OwnerType INTEGER, OwnerID INTEGER, IsPrimary INTEGER, Include1 INTEGER, Include2 INTEGER, Include3 INTEGER, Include4 INTEGER, SortOrder INTEGER, RectLeft INTEGER, RectTop INTEGER, RectRight INTEGER, RectBottom INTEGER, Comments TEXT, UTCModDate FLOAT )'), ('table', 'MultimediaTable', 'CREATE TABLE MultimediaTable (MediaID INTEGER PRIMARY KEY, MediaType INTEGER, MediaPath TEXT, MediaFile TEXT COLLATE RMNOCASE, URL TEXT, Thumbnail BLOB, Caption TEXT COLLATE RMNOCASE, RefNumber TEXT COLLATE RMNOCASE, Date TEXT, SortDate BIGINT, Description TEXT, UTCModDate FLOAT )'), ('table', 'NameTable', 'CREATE TABLE NameTable (NameID INTEGER PRIMARY KEY, OwnerID INTEGER, Surname TEXT COLLATE RMNOCASE, Given TEXT COLLATE RMNOCASE, Prefix TEXT COLLATE RMNOCASE, Suffix TEXT COLLATE RMNOCASE, Nickname TEXT COLLATE RMNOCASE, NameType INTEGER, Date TEXT, SortDate BIGINT, IsPrimary INTEGER, IsPrivate INTEGER, Proof INTEGER, Sentence TEXT, Note TEXT, BirthYear INTEGER, DeathYear INTEGER, Display INTEGER, Language TEXT, UTCModDate FLOAT, SurnameMP TEXT, GivenMP TEXT, NicknameMP TEXT )'), ('table', 'PayloadTable', 'CREATE TABLE PayloadTable (RecID INTEGER PRIMARY KEY, RecType INTEGER, OwnerType INTEGER, OwnerID INTEGER, Title TEXT, DataRec BLOB, UTCModDate FLOAT )'), ('table', 'PersonTable', 'CREATE TABLE PersonTable (PersonID INTEGER PRIMARY KEY, UniqueID TEXT, Sex INTEGER, ParentID INTEGER, SpouseID INTEGER, Color INTEGER, Color1 INTEGER, Color2 INTEGER, Color3 INTEGER, Color4 INTEGER, Color5 INTEGER, Color6 INTEGER, Color7 INTEGER, Color8 INTEGER, Color9 INTEGER, Relate1 INTEGER, Relate2 INTEGER, Flags INTEGER, Living INTEGER, IsPrivate INTEGER, Proof INTEGER, Bookmark INTEGER, Note TEXT, UTCModDate FLOAT )'), ('table', 'PlaceTable', 'CREATE TABLE PlaceTable (PlaceID INTEGER PRIMARY KEY, PlaceType INTEGER, Name TEXT COLLATE RMNOCASE, Abbrev TEXT, Normalized TEXT, Latitude INTEGER, Longitude INTEGER, LatLongExact INTEGER, MasterID INTEGER, Note TEXT, Reverse TEXT COLLATE RMNOCASE, fsID INTEGER, anID INTEGER, UTCModDate FLOAT )'), ('table', 'RoleTable', 'CREATE TABLE RoleTable (RoleID INTEGER PRIMARY KEY, RoleName TEXT COLLATE RMNOCASE, EventType INTEGER, RoleType INTEGER, Sentence TEXT, UTCModDate FLOAT )'), ('table', 'SourceTable', 'CREATE TABLE SourceTable (SourceID INTEGER PRIMARY KEY, Name TEXT COLLATE RMNOCASE, RefNumber TEXT, ActualText TEXT, Comments TEXT, IsPrivate INTEGER, TemplateID INTEGER, Fields BLOB, UTCModDate FLOAT )'), ('table', 'SourceTemplateTable', 'CREATE TABLE SourceTemplateTable (TemplateID INTEGER PRIMARY KEY, Name TEXT COLLATE RMNOCASE, Description TEXT, Favorite INTEGER, Category TEXT, Footnote TEXT, ShortFootnote TEXT, Bibliography TEXT, FieldDefs BLOB, UTCModDate FLOAT )'), ('table', 'TagTable', 'CREATE TABLE TagTable (TagID INTEGER PRIMARY KEY, TagType INTEGER, TagValue INTEGER, TagName TEXT COLLATE RMNOCASE, Description TEXT, UTCModDate FLOAT )'), ('table', 'TaskLinkTable', 'CREATE TABLE TaskLinkTable (LinkID INTEGER PRIMARY KEY, TaskID INTEGER, OwnerType INTEGER, OwnerID INTEGER, UTCModDate FLOAT )'), ('table', 'TaskTable', 'CREATE TABLE TaskTable (TaskID INTEGER PRIMARY KEY, TaskType INTEGER, RefNumber TEXT, Name TEXT COLLATE RMNOCASE, Status INTEGER, Priority INTEGER, Date1 TEXT, Date2 TEXT, Date3 TEXT, SortDate1 BIGINT, SortDate2 BIGINT, SortDate3 BIGINT, Filename TEXT, Details TEXT, Results TEXT, UTCModDate FLOAT, Exclude INTEGER )'), ('table', 'URLTable', 'CREATE TABLE URLTable (LinkID INTEGER PRIMARY KEY, OwnerType INTEGER, OwnerID INTEGER, LinkType INTEGER, Name TEXT, URL TEXT, Note TEXT, UTCModDate FLOAT )'), ('table', 'WitnessTable', 'CREATE TABLE WitnessTable (WitnessID INTEGER PRIMARY KEY, EventID INTEGER, PersonID INTEGER, WitnessOrder INTEGER, Role INTEGER, Sentence TEXT, Note TEXT, Given TEXT COLLATE RMNOCASE, Surname TEXT COLLATE RMNOCASE, Prefix TEXT COLLATE RMNOCASE, Suffix TEXT COLLATE RMNOCASE, UTCModDate FLOAT )'))
EMPTY_ONLY = ('FamilySearchTable','DNATable','ExclusionTable','FANTable','GroupTable','HealthTable','PayloadTable','TagTable','WitnessTable','MediaLinkTable','TaskLinkTable')
OWNER_TABLES = {0:('PersonTable','PersonID'),1:('FamilyTable','FamilyID'),2:('EventTable','EventID'),3:('SourceTable','SourceID'),4:('CitationTable','CitationID'),5:('PlaceTable','PlaceID'),7:('NameTable','NameID')}

def schema(db):
    return tuple(db.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"))

def normal_children(m):
    return {f:tuple(v) for f,v in m.items() if v}

def same_model(model, snapshot):
    return all(getattr(model,k)==snapshot[k] for k in ('people','names','name_parts','sort_keys','families')) and normal_children(model.children)==normal_children(snapshot['children'])

def collation(a,b):
    a,b=a.casefold(),b.casefold()
    return (a>b)-(a<b)

def errors(db):
    return set(r[0] for r in db.execute('PRAGMA integrity_check(10000)'))-{'ok'}

def ref_errors(db):
    """Explicit checks because this schema has no declared foreign keys."""
    checks = [
        ('child person','ChildTable','RecID','ChildID','PersonTable','PersonID'),
        ('child family','ChildTable','RecID','FamilyID','FamilyTable','FamilyID'),
        ('name owner','NameTable','NameID','OwnerID','PersonTable','PersonID'),
        ('father','FamilyTable','FamilyID','FatherID','PersonTable','PersonID'),
        ('mother','FamilyTable','FamilyID','MotherID','PersonTable','PersonID'),
        ('citation','CitationLinkTable','LinkID','CitationID','CitationTable','CitationID'),
        ('event family','EventTable','EventID','FamilyID','FamilyTable','FamilyID'),
    ]
    result=set()
    for label,t,key,col,d,dkey in checks:
        result.update((label,r[0]) for r in db.execute(f'SELECT a.{key} FROM {t} a NOT INDEXED WHERE coalesce(a.{col},0)<>0 AND NOT EXISTS(SELECT 1 FROM {d} b WHERE b.{dkey}=a.{col})'))
    for t,key in [('EventTable','EventID'),('CitationLinkTable','LinkID'),('AddressLinkTable','LinkID'),('URLTable','LinkID')]:
        for typ,(d,dkey) in OWNER_TABLES.items():
            result.update((t,r[0]) for r in db.execute(f'SELECT a.{key} FROM {t} a NOT INDEXED WHERE a.OwnerType=? AND NOT EXISTS(SELECT 1 FROM {d} b WHERE b.{dkey}=a.OwnerID)',(typ,)))
    # TreeShare person links and citation-master links are separate ID spaces.
    for typ, table, key in ((0,'PersonTable','PersonID'), (4,'CitationTable','CitationID')):
        result.update(('AncestryTable',r[0]) for r in db.execute(
            f'SELECT a.LinkID FROM AncestryTable a WHERE a.LinkType=? AND NOT EXISTS(SELECT 1 FROM {table} b WHERE b.{key}=a.rmID)',(typ,)))
    for label,query in [('preferred parent','SELECT PersonID FROM PersonTable p WHERE coalesce(ParentID,0)<>0 AND NOT EXISTS(SELECT 1 FROM ChildTable c WHERE c.FamilyID=p.ParentID AND c.ChildID=p.PersonID)'),('preferred spouse','SELECT PersonID FROM PersonTable p WHERE coalesce(SpouseID,0)<>0 AND NOT EXISTS(SELECT 1 FROM FamilyTable f WHERE f.FamilyID=p.SpouseID AND p.PersonID IN(f.FatherID,f.MotherID))'),('preferred child','SELECT FamilyID FROM FamilyTable f WHERE coalesce(ChildID,0)<>0 AND NOT EXISTS(SELECT 1 FROM ChildTable c WHERE c.FamilyID=f.FamilyID AND c.ChildID=f.ChildID)')]:
        result.update((label,r[0]) for r in db.execute(query))
    return result

def save_repair_copy(source,target,engine):
    source=Path(source).resolve(strict=True); target=Path(target).resolve()
    if source.suffix.lower()!='.rmtree' or target.suffix.lower()!='.rmtree' or target.exists() or source==target:
        raise ValueError('Choose a new .rmtree filename in any folder or drive; existing files are never overwritten.')
    if not engine.history: raise ValueError('Perform a repair first.')
    before=engine.history[0][1]; m=engine.model
    after=engine.snapshot()
    removed=set(before['people'])-set(m.people)
    if set(m.people)-set(before['people']) or set(m.families)-set(before['families']) or getattr(m,'transferred_records',{}):
        raise ValueError('Native insertion of new profiles or families is not supported in this revision.')
    for k in ('people','names','name_parts','sort_keys'):
        if {p:v for p,v in before[k].items() if p not in removed}!=getattr(m,k): raise ValueError('Unexpected changes to personal records.')
    for f,parents in m.families.items():
        if parents!=tuple(0 if p in removed else p for p in before['families'][f]): raise ValueError('Unexpected changes to parental identities.')
    gone=set(before['families'])-set(m.families)
    if any(any(p and p not in removed for p in before['families'][f]) for f in gone): raise ValueError('Unexpected removal of a surviving family.')
    if engine.integrity_errors(): raise ValueError('Working tree contains structural errors.')
    old=normal_children(before['children']); new=normal_children(m.children)
    oldlinks={(f,p) for f,ps in old.items() for p in ps}; newlinks={(f,p) for f,ps in new.items() for p in ps}
    missing=oldlinks-newlinks; added=newlinks-oldlinks
    removed_by=defaultdict(list); added_by=defaultdict(list)
    for f,p in missing:
        if p not in removed: removed_by[p].append(f)
    for f,p in added: added_by[p].append(f)
    # Preserve the original ChildTable record and its evidence when relocating.
    if any(len(fs)>1 for fs in removed_by.values()) or any(len(fs)>1 for fs in added_by.values()) or set(removed_by)-set(added_by):
        raise ValueError('Ambiguous or detached parental links require a separate repair.')
    if any(p not in removed_by and any(q==p for _,q in oldlinks) for p in added_by):
        raise ValueError('Adding a second parental family is not supported.')
    with target.open('xb'): pass
    try:
        with closing(sqlite3.connect(sqlite_readonly_uri(source),uri=True)) as src, closing(sqlite3.connect(target)) as db:
            src.backup(db)
            if schema(db)!=SCHEMA: raise ValueError('This RootsMagic schema differs from the verified reference schema; no copy saved.')
            if not same_model(TreeModel(target),before): raise ValueError('Source tree changed since opening. Reopen it.')
            db.create_collation('RMNOCASE',collation)
            baseline=errors(db); baseline_refs=ref_errors(db)
            if any(not e.startswith('row ') or not any(e.endswith('index '+n) for n in ('idxSourceTemplateName','idxPlaceName','idxReversePlaceName','idxCitationName','idxSourceName','idxAddressName','idxFactTypeName','idxMediaFile','idxTaskName','idxFANTypeName')) for e in baseline):
                raise ValueError('Source index integrity cannot be verified with the available collation. Rebuild indexes in RootsMagic first.')
            db.execute('BEGIN IMMEDIATE')
            for t in EMPTY_ONLY:
                if db.execute(f'SELECT 1 FROM {t} NOT INDEXED LIMIT 1').fetchone(): raise ValueError(f'Native repair not yet verified for populated {t}.')
            # RM11 development reference: 233 person mappings and 1011 citation mappings.
            # Type 4 matches CitationID, including three citations without a current
            # CitationLinkTable row. Preserve the citation masters and their mappings.
            # Never apply person IDs indiscriminately to other link types.
            if set(r[0] for r in db.execute('SELECT DISTINCT LinkType FROM AncestryTable')) - {0,4}:
                raise ValueError('Unverified Ancestry link type; no copy saved.')
            for t,allowed in [('EventTable',{0,1}),('CitationLinkTable',{0,1,2,7}),('AddressLinkTable',{3}),('URLTable',{3,4,5})]:
                if set(r[0] for r in db.execute(f'SELECT DISTINCT OwnerType FROM {t} NOT INDEXED'))-allowed: raise ValueError(f'Unsupported owner type in {t}.')
            if db.execute('SELECT 1 FROM PersonTable WHERE coalesce(Relate1,0)<>0 OR coalesce(Relate2,0)<>0 LIMIT 1').fetchone(): raise ValueError('Native repair of relationship-tagged profiles has not been verified.')
            if db.execute('SELECT 1 FROM EventTable WHERE coalesce(FamilyID,0)<>0 LIMIT 1').fetchone(): raise ValueError('Native repair of family-linked events has not been verified.')
            # Materialize exact deletion sets. Parameter-per-row avoids SQLite variable limits.
            for t,ids in [('del_person',removed),('del_family',gone)]:
                db.execute(f'CREATE TEMP TABLE {t}(id INTEGER PRIMARY KEY)')
                db.executemany(f'INSERT INTO {t} VALUES(?)',((p,) for p in ids))
            db.execute('CREATE TEMP TABLE del_name AS SELECT NameID id FROM NameTable WHERE OwnerID IN (SELECT id FROM del_person)')
            db.execute('CREATE TEMP TABLE del_event AS SELECT EventID id FROM EventTable WHERE (OwnerType=0 AND OwnerID IN (SELECT id FROM del_person)) OR (OwnerType=1 AND OwnerID IN (SELECT id FROM del_family))')
            # Keep master citations, sources, locations, and their other uses intact.
            for typ,t in [(0,'del_person'),(1,'del_family'),(2,'del_event'),(7,'del_name')]:
                db.execute(f'DELETE FROM CitationLinkTable WHERE OwnerType=? AND OwnerID IN (SELECT id FROM {t})',(typ,))
            db.execute('DELETE FROM AncestryTable WHERE LinkType=0 AND rmID IN (SELECT id FROM del_person)')
            db.execute('DELETE FROM EventTable WHERE EventID IN (SELECT id FROM del_event)')
            db.execute('DELETE FROM NameTable WHERE NameID IN (SELECT id FROM del_name)')
            db.execute('DELETE FROM ChildTable WHERE ChildID IN (SELECT id FROM del_person)')
            for p,fs in sorted(added_by.items()):
                d=fs[0]
                if p in removed_by:
                    f=removed_by[p][0]
                    cur=db.execute('UPDATE ChildTable SET FamilyID=? WHERE FamilyID=? AND ChildID=?',(d,f,p))
                    if cur.rowcount!=1: raise ValueError('Ambiguous native child record.')
                    db.execute('UPDATE PersonTable SET ParentID=? WHERE PersonID=? AND ParentID=?',(d,p,f))
                else:
                    db.execute("INSERT INTO ChildTable(ChildID,FamilyID,RelFather,RelMother,ChildOrder,IsPrivate,ProofFather,ProofMother,Note,UTCModDate) VALUES(?,?,0,0,0,0,0,0,'',julianday('now')-2415018.5)",(p,d))
                    db.execute('UPDATE PersonTable SET ParentID=? WHERE PersonID=? AND coalesce(ParentID,0)=0',(d,p))
            for f in set(old)|set(new):
                if old.get(f,())!=new.get(f,()):
                    for order,p in enumerate(new.get(f,())):
                        cur=db.execute('UPDATE ChildTable SET ChildOrder=? WHERE FamilyID=? AND ChildID=?',(order,f,p))
                        if cur.rowcount!=1: raise ValueError('Missing or duplicate native child record.')
            for f,parents in m.families.items():
                if parents!=before['families'][f]: db.execute('UPDATE FamilyTable SET FatherID=?,MotherID=? WHERE FamilyID=?',(*parents,f))
            db.execute('DELETE FROM FamilyTable WHERE FamilyID IN (SELECT id FROM del_family)')
            db.execute('DELETE FROM PersonTable WHERE PersonID IN (SELECT id FROM del_person)')
            # Retain valid preferred links; repair only those no longer valid.
            db.execute('UPDATE PersonTable AS p SET ParentID=coalesce((SELECT FamilyID FROM ChildTable WHERE ChildID=p.PersonID ORDER BY RecID LIMIT 1),0) WHERE coalesce(ParentID,0)<>0 AND NOT EXISTS(SELECT 1 FROM ChildTable c WHERE c.FamilyID=p.ParentID AND c.ChildID=p.PersonID)')
            db.execute('UPDATE PersonTable AS p SET SpouseID=coalesce((SELECT FamilyID FROM FamilyTable WHERE p.PersonID IN(FatherID,MotherID) ORDER BY FamilyID LIMIT 1),0) WHERE coalesce(SpouseID,0)<>0 AND NOT EXISTS(SELECT 1 FROM FamilyTable f WHERE f.FamilyID=p.SpouseID AND p.PersonID IN(f.FatherID,f.MotherID))')
            db.execute('UPDATE FamilyTable AS f SET ChildID=coalesce((SELECT ChildID FROM ChildTable WHERE FamilyID=f.FamilyID ORDER BY ChildOrder,RecID LIMIT 1),0) WHERE coalesce(ChildID,0)<>0 AND NOT EXISTS(SELECT 1 FROM ChildTable c WHERE c.FamilyID=f.FamilyID AND c.ChildID=f.ChildID)')
            if ref_errors(db)-baseline_refs: raise ValueError('New broken native references; copy rejected.')
            if errors(db)-baseline: raise ValueError('New SQLite integrity errors; copy rejected.')
            db.commit()
        check=TreeModel(target)
        if not same_model(check,after): raise ValueError('Reopened database does not match the approved repair.')
    except BaseException:
        target.unlink(missing_ok=True)
        raise

# Compatibility with callers of the earlier native move API.
save_move_copy=save_repair_copy
