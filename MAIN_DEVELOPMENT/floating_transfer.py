"""Floating Sandbox transfer: in-memory only, no native writes or merging."""
from copy import deepcopy
from sandbox_layout import component, families

def plan(records, links, head):
    if head not in records: raise ValueError('Select one profile first.')
    ids=component(head,links)
    if not ids <= records.keys(): raise ValueError('Broken Sandbox relationship.')
    edges={e for e in links if e[0] in ids and e[1] in ids}
    if any(a==b or k not in ('parent','spouse') for a,b,k in edges): raise ValueError('Invalid relationship.')
    groups={ps:sorted(kids) for ps,kids in families(edges).items()}
    if any(len(ps)>2 for ps in groups): raise ValueError('More than two parents: resolve in Sandbox first.')
    for a,b,k in edges:
        if k=='spouse': groups.setdefault(tuple(sorted((a,b))),[])
    return ids,groups

def copy_tree(model, records, links, head):
    ids,groups=plan(records,links,head)
    result=deepcopy(model)
    # Legacy models may omit optional locality metadata. Initialise only the candidate.
    if not hasattr(result, "profile_places"): result.profile_places = {}
    mapping={p:max(result.people,default=0)+i for i,p in enumerate(sorted(ids),1)}
    if not hasattr(result,'transferred_records'): result.transferred_records={}
    for p,q in mapping.items():
        r=deepcopy(records[p]); name=r['Name']; given=r.get('Given names',r.get('Given Names',name)); surname=r.get('Family name',r.get('Surname',''))
        result.people[q]=(name, (r.get('Birth Date') or '?')+' – '+(r.get('Death Date') or '?'))
        result.names[q]=[name]; result.name_parts[q]=[(given.casefold().split(),surname.casefold().strip())]
        result.sort_keys[q]=(surname.casefold(),given.casefold(),9999,q)
        result.profile_places[q]={'birth':r.get('Birth Place',''),'bapt':r.get('Baptism Place','')}
        result.transferred_records[q]=r
    start=max(result.families,default=0)
    for i,(ps,kids) in enumerate(sorted(groups.items()),1):
        parents=list(ps)
        if len(parents)==2 and records[parents[0]].get('Sex')=='F' and records[parents[1]].get('Sex')=='M': parents.reverse()
        if len(parents)==1 and records[parents[0]].get('Sex')=='F': pair=(0,mapping[parents[0]])
        else: pair=tuple(mapping[p] for p in parents)+(0,)*(2-len(parents))
        result.families[start+i]=pair; result.children[start+i]=[mapping[p] for p in kids]
    return result,mapping[head]


# REV011A3Q5 — family-aware transfer from the interactive Sandbox.
def family_scope(source, ids):
    """Return complete source families; reject ambiguous boundary records."""
    ids = set(ids)
    if not ids or not ids <= source.people.keys():
        raise ValueError('Select a complete connected tree first.')
    groups = {}
    for f, pair in source.families.items():
        kids = list(source.children.get(f, ()))
        members = {p for p in pair if p} | set(kids)
        if not members.intersection(ids):
            continue
        if not members <= ids:
            raise ValueError('A family crosses the selected tree boundary. No change made; review the family first.')
        if len(pair) != 2 or len(kids) != len(set(kids)) or set(kids).intersection(pair):
            raise ValueError('A selected family has invalid membership. Review it before copying or deleting.')
        groups[f] = (tuple(pair), kids)
    if any(f not in source.families and ids.intersection(kids) for f,kids in source.children.items()):
        raise ValueError('A selected profile has a missing family record. No change made.')
    return groups


def copy_family_tree(model, source, records, ids, head):
    """Copy profile records and exact family memberships with fresh IDs."""
    ids = set(ids)
    groups = family_scope(source, ids)
    if head not in ids or not ids <= records.keys():
        raise ValueError('Missing Sandbox profile record.')
    result = deepcopy(model)
    # Legacy models may omit optional locality metadata. Initialise only the candidate.
    if not hasattr(result, "profile_places"): result.profile_places = {}
    # Reserve existing keys even if a destination contains a dangling reference.
    used = set(result.people) | set(result.names) | set(result.name_parts) | set(result.sort_keys) | set(result.profile_places) | set(getattr(result,'transferred_records',{}))
    used.update(p for pair in result.families.values() for p in pair if p)
    used.update(p for kids in result.children.values() for p in kids)
    start = max(used, default=0)
    mapping = {p:start+i for i,p in enumerate(sorted(ids),1)}
    if not hasattr(result,'transferred_records'): result.transferred_records={}
    for p,q in mapping.items():
        r = deepcopy(records[p]); name = r['Name']
        given = str(r.get('Given names',r.get('Given Names',name)) or '')
        surname = str(r.get('Family name',r.get('Surname','')) or '')
        result.people[q] = (name, str(r.get('Birth Date') or '?')+' – '+str(r.get('Death Date') or '?'))
        result.names[q]=[name]; result.name_parts[q]=[(given.casefold().split(),surname.casefold().strip())]
        result.sort_keys[q]=(surname.casefold(),given.casefold(),9999,q)
        result.profile_places[q]={'birth':r.get('Birth Place',''),'bapt':r.get('Baptism Place','')}
        result.transferred_records[q]=r
    start=max(set(result.families)|set(result.children),default=0)
    for i,(f,(pair,kids)) in enumerate(sorted(groups.items()),1):
        result.families[start+i]=tuple(mapping[p] if p else 0 for p in pair)
        result.children[start+i]=[mapping[p] for p in kids]
    return result,mapping[head]
