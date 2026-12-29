# ============================================================
# CORE SPREADSHEET IMPORT AND PROVISIONAL FAMILY GROUPING
# Preserve this functionality. REV008D / REV009A foundation;
# REV010A5 grouping correction, 20 December 2026.
# Regression: Charts 10 and 14 visually accepted; Chart 1 pending.
# Do not restructure without integrated main.py regression tests.
# ============================================================
"""Temporary research collection; never writes source files or main model."""
from collections import defaultdict
import re
from tree_model import TreeModel
HEADERS = ('Profile ID','Chart / Group','Given Names','Surname','Sex','Birth Date','Birth Place','Baptism Date','Baptism Place','Death Date','Death Place','Father','Mother',"Mother's Maiden Name",'Research Notes','Father Profile ID','Mother Profile ID')
def norm(s): return ' '.join(s.casefold().split())
def year(s):
    m=re.search(r'\b(\d{4})\b',s); return int(m[1]) if m else None

def load_profiles(path):
    from openpyxl import load_workbook
    book=load_workbook(path,read_only=True,data_only=True)
    try:
        rows=iter(book['Profiles'].values)
        actual=tuple(next(rows,()))
        if actual != HEADERS:
            for i,expected in enumerate(HEADERS):
                found=actual[i] if i<len(actual) else None
                if found!=expected: raise ValueError(f'Profiles column {i+1}: expected {expected!r}, found {found!r}.')
            raise ValueError(f'Profiles must have exactly 17 columns; found {len(actual)}.')
        groups=defaultdict(list); seen=set()
        for n,row in enumerate(rows,2):
            if not any(v is not None for v in row): continue
            r=dict(zip(HEADERS,('' if v is None else str(v).strip() for v in row)))
            p=r['Profile ID']
            if not p or p in seen: raise ValueError(f'Missing or duplicate Profile ID at row {n}')
            seen.add(p); groups[r['Chart / Group']].append(r)
        return dict(groups)
    finally: book.close()

# ============================================================
# SPREADSHEET IMPORT: PROVISIONAL FAMILY GROUPING (REV010A5)
# Group only within one sheet, using exact complete parental pairs.
# Never infer a parent identity from names or ages. Explicit IDs only.
# Keep this logic separate from Sandbox drawing and date formatting.
# ============================================================
class ResearchModel(TreeModel):
    def __init__(self, rows):
        self.people={}; self.names={}; self.name_parts={}; self.sort_keys={}; self.families={}; self.children={}; self.records={}; self.synthetic=set()
        self.roots=[]; ids={r['Profile ID']:i for i,r in enumerate(rows,1)}
        def add(p,g,s,y,d,record=None):
            name=' '.join(filter(None,(g,s))) or 'Unnamed profile'
            self.people[p]=(name,f'{y or "?"} – {d or "?"}')
            self.names[p]=[name]; self.name_parts[p]=[(norm(g).split(),norm(s))]; self.sort_keys[p]=(norm(s),norm(g),y or 9999,p)
            if record is not None:self.records[p]=record
        for r in rows:
            p=ids[r['Profile ID']]; add(p,r['Given Names'],r['Surname'],year(r['Birth Date']) or year(r['Baptism Date']),year(r['Death Date']),r)
        buckets=defaultdict(list)
        def exact(value): return value.strip().casefold()
        for p,r in self.records.items():
            if not any(r[k] for k in ('Father','Mother','Father Profile ID','Mother Profile ID')): continue
            # Both names must match; incomplete pairs are never grouped by name.
            key=tuple(exact(r[k]) for k in ('Father','Mother',"Mother's Maiden Name",'Surname','Father Profile ID','Mother Profile ID'))
            buckets[key if r['Father'].strip() and r['Mother'].strip() else (*key,p)].append(p)
        for kids in buckets.values():
            r=self.records[kids[0]]; parents=[]
            for role,surname in [('Father',r['Surname']),('Mother',r["Mother's Maiden Name"])]:
                g=r[role]; ref=r[role+' Profile ID']; parent=ids.get(ref,0)
                if parent:
                    stack=list(kids); visited=set()
                    while stack:
                        k=stack.pop()
                        if k in visited: continue
                        visited.add(k); stack.extend(c for f in self.own_families(k) for c in self.children[f])
                    if parent in visited: raise ValueError(f'Circular explicit parent reference: {ref}')
                elif g:
                    parent=len(self.people)+1
                    add(parent,g,surname,None,None); self.synthetic.add(parent)
                parents.append(parent)
            if any(parents):
                if parents[0]==parents[1]: raise ValueError('Identical explicit father and mother IDs')
                f=len(self.families)+1; self.families[f]=tuple(parents); self.children[f]=kids
        # Root couples shown once; every disconnected individual remains visible.
        childset={p for kids in self.children.values() for p in kids}; covered=set()
        def cover(p):
            if not p or p in covered:return
            covered.add(p)
            for f in self.own_families(p):
                covered.update(x for x in self.families[f] if x)
                for k in self.children[f]:cover(k)
        for p in sorted(self.people,key=lambda p:(p in childset,not bool(self.own_families(p)),p)):
            if p not in covered:self.roots.append(p); cover(p)

# ================= END PROVISIONAL FAMILY GROUPING =============

def chart_groups(groups):
    """Group numeric-prefix sheet labels; preserve ambiguous labels verbatim."""
    charts = defaultdict(list)
    for key in groups:
        match = re.match(r'^([0-9]+)', key)
        chart = str(int(match.group(1))) if match else key
        charts[chart].append(key)
    return dict(charts)


def build_chart(groups, keys):
    """Combine independent sheet previews without inferring cross-sheet links."""
    result = ResearchModel([])
    for key in keys:
        sheet = ResearchModel(groups[key])
        offset = len(result.people)
        family_offset = len(result.families)
        for p in sheet.people:
            q = p + offset
            for field in ('people', 'names', 'name_parts', 'sort_keys'):
                getattr(result, field)[q] = getattr(sheet, field)[p]
            result.sort_keys[q] = (*sheet.sort_keys[p][:-1], q)
        result.records.update({p+offset:r for p,r in sheet.records.items()})
        result.synthetic.update(p+offset for p in sheet.synthetic)
        result.roots.extend(p+offset for p in sheet.roots)
        for f, parents in sheet.families.items():
            result.families[f+family_offset] = tuple(p+offset if p else 0 for p in parents)
            result.children[f+family_offset] = [p+offset for p in sheet.children[f]]
    return result
