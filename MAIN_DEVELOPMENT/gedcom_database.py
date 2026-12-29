"""REV001: lossless source retention and read-only GEDCOM 5.5.1 projection."""
from pathlib import Path
from collections import Counter, defaultdict
import re

class GedcomDocument:
    def __init__(self, filename):
        self.raw = Path(filename).read_bytes()
        text = self.raw.decode('utf-8-sig')
        self.records = []
        self.by_id = {}
        self.counts = Counter()
        for line in text.splitlines():
            if not line.strip():
                continue
            m = re.fullmatch(r'(\d+)\s+(?:(@[^@\s]+@)\s+)?(\S+)(?:\s(.*))?', line)
            if not m:
                raise ValueError('Invalid GEDCOM line: '+line[:80])
            level, xid, tag, value = m.groups()
            level = int(level)
            if level == 0:
                record = (xid, tag, [])
                self.records.append(record)
                self.counts[tag] += 1
                if xid:
                    if xid in self.by_id: raise ValueError('Duplicate ID: '+xid)
                    self.by_id[xid] = record
            elif not self.records:
                raise ValueError('Missing GEDCOM header')
            else:
                self.records[-1][2].append((level, tag, value or ''))
        if not self.records or self.records[0][1] != 'HEAD' or self.records[-1][1] != 'TRLR':
            raise ValueError('Missing HEAD or TRLR')
        header = self.records[0][2]
        if (2,'VERS','5.5.1') not in header or (1,'CHAR','UTF-8') not in header:
            raise ValueError('REV001 supports GEDCOM 5.5.1 UTF-8 only.')

    def populate(self, model):
        model.people={}; model.names={}; model.name_parts={}; model.sort_keys={}
        model.families={}; model.children={}; model.profile_places={}
        model.person_ids={x:i for i,(x,t,_) in enumerate(self.records,1) if t=='INDI' and x}
        model.family_ids={x:i for i,(x,t,_) in enumerate(self.records,1) if t=='FAM' and x}
        model.xrefs={v:k for k,v in model.person_ids.items()}
        for x,p in model.person_ids.items():
            rows=self.by_id[x][2]
            names=[]; parts=[]; years={}; event=None
            for level,tag,value in rows:
                if level==1:
                    event=tag
                    if tag=='NAME':
                        chunks=value.split('/')
                        g=chunks[0].strip(); s=chunks[1].strip() if len(chunks)>1 else ''
                        names.append(' '.join(value.replace('/',' ').split()) or x)
                        parts.append((g.casefold().split(),s.casefold()))
                elif level==2 and tag=='DATE' and event in ('BIRT','DEAT'):
                    years[event]=value
            places={}; event=None
            for level,tag,value in rows:
                if level==1: event=tag
                elif level==2 and tag=='PLAC':
                    if event=='BIRT': places.setdefault('birth',value)
                    elif event in ('BAPM','CHR'): places.setdefault('bapt',value)
            model.profile_places[p]=places
            b=years.get('BIRT','?'); d=years.get('DEAT','?')
            model.people[p]=(names[0] if names else x,f'{b} – {d}')
            model.names[p]=names; model.name_parts[p]=parts
            g,s=parts[0] if parts else ([], '')
            match=re.search(r'\b\d{4}\b',b)
            model.sort_keys[p]=(s,' '.join(g),int(match.group()) if match else 9999,p)
        model.link_warnings=[]
        def person(x):
            if x not in model.person_ids:
                model.link_warnings.append('Unresolved individual: '+x)
            return model.person_ids.get(x,0)
        for x,f in model.family_ids.items():
            rows=self.by_id[x][2]
            refs=defaultdict(list)
            for level,tag,value in rows:
                if level==1: refs[tag].append(value)
            model.families[f]=tuple(person(refs[t][0]) if refs[t] else 0 for t in ('HUSB','WIFE'))
            model.children[f]=[p for v in refs['CHIL'] if (p:=person(v))]
        # Connected components based on family links, not an assumption of error.
        adjacency={p:set() for p in model.people}
        for f,parents in model.families.items():
            members=set(parents+tuple(model.children[f]))-{0}
            for p in members: adjacency[p].update(members-{p})
        model.isolated=[p for p in adjacency if not adjacency[p] and not model.own_families(p) and not model.parent_families(p)]
        remaining=set(adjacency); model.components=[]
        while remaining:
            todo=[min(remaining)]; group=set()
            while todo:
                p=todo.pop()
                if p in group: continue
                group.add(p); todo.extend(adjacency[p]-group)
            remaining.difference_update(group); model.components.append(group)
        model.components.sort(key=lambda g:(-len(g),min(g)))
