from pathlib import Path
import sqlite3
import hashlib
from contextlib import closing
from sqlite_paths import sqlite_readonly_uri

class TreeModel:
    @classmethod
    def empty(cls):
        """A source-free working tree; no dummy file or native provenance."""
        model = cls.__new__(cls)
        for field in ('people', 'names', 'name_parts', 'sort_keys', 'families', 'children', 'profile_places', 'transferred_records'):
            setattr(model, field, {})
        return model

    def __init__(self, filename):
        self.source_filename = str(Path(filename).resolve(strict=True))
        self.source_fingerprint = hashlib.sha256(Path(filename).read_bytes()).hexdigest()
        if Path(filename).suffix.lower() == '.ged':
            from gedcom_database import GedcomDocument
            self.document = GedcomDocument(filename)
            self.document.populate(self)
            return
        if Path(filename).suffix.lower() == '.fdb':
            from legacy_database import load_tree
            load_tree(self, filename)
            return
        with closing(sqlite3.connect(sqlite_readonly_uri(filename), uri=True)) as db:
            db.execute('PRAGMA query_only=ON')
            self.people = {p: (f'Person #{p}', '') for p, in db.execute('SELECT PersonID FROM PersonTable NOT INDEXED')}
            self.names = {}
            self.name_parts = {}
            self.sort_keys = {}
            for p,g,s,b,d,primary in db.execute('SELECT OwnerID,Given,Surname,BirthYear,DeathYear,IsPrimary FROM NameTable NOT INDEXED'):
                name = ' '.join(x for x in (g,s) if x) or f'Person #{p}'
                self.names.setdefault(p, []).append(name)
                self.name_parts.setdefault(p, []).append(((g or "").casefold().split(), (s or "").casefold().strip()))
                if p in self.people and (primary or self.people[p][0].startswith('Person #')):
                    self.sort_keys[p] = ((s or "").casefold(), (g or "").casefold(), b or 9999, p)
                    self.people[p] = (name, f'{b or "?"} – {d or "?"}')
            from profile_places import load_rm_places
            self.profile_places = load_rm_places(db)
            self.families = {f:(a,b) for f,a,b in db.execute('SELECT FamilyID,FatherID,MotherID FROM FamilyTable NOT INDEXED')}
            self.children = {}
            for p,f,order in db.execute('SELECT ChildID,FamilyID,ChildOrder FROM ChildTable NOT INDEXED'):
                self.children.setdefault(f, []).append((order or 0,p))
            self.children = {f:[p for _,p in sorted(v)] for f,v in self.children.items()}
    def search(self, given='', surname=''):
        terms = given.casefold().split()
        surname = surname.casefold().strip()
        return sorted((p for p in self.people if (not terms and not surname) or any(all(t in g for t in terms) and (not surname or surname == s) for g,s in self.name_parts.get(p, []))), key=lambda p:self.sort_keys.get(p, ('', '', 9999, p)))
    def parent_families(self,p):
        return [f for f in self.families if p in self.children.get(f,[])]
    def own_families(self,p):
        return [f for f,parents in self.families.items() if p in parents]
