"""REV011A3Q2: family-ID-aware Sandbox amendments, independent of Qt and native DBs.
Never reconstruct family membership from flattened parent/spouse edges.
All operations return a candidate model; caller confirms and commits atomically.
"""
from copy import deepcopy
from collections import defaultdict, deque
from focal_tree import FocalTree


def links_for(model):
    c = FocalTree(model)
    return {(a,b,'spouse') for ps in c.families.values() if len(ps)==2 for a,b in [ps]} | {
        (a,k,'parent') for f,ps in c.families.items() for a in ps for k in c.children[f]}


def new_family(model, pair):
    f = max(model.families, default=0)+1
    model.families[f] = tuple(pair)+(None,)*(2-len(pair))
    model.children[f] = []
    return f


def family_choices(c, p):
    # Explicit choice: no implicit selection of a spouse or a parental family.
    return [None]+list(c.down_families[p])


def validate(model, touched):
    c = FocalTree(model)
    ids = set().union(*(c.owner.get(p,set()) for p in touched))
    owner = {}
    for p in ids:
        if p not in owner:
            for q in c.spouse_closure({p}): owner[q] = p
    edges = defaultdict(set)
    degree = dict.fromkeys(set(owner.values()),0)
    for p in ids:
        for k in c.children_of[p]:
            a,b=owner[p],owner[k]
            if a==b: raise ValueError('This relationship would place a parent and child in the same spouse group.')
            if b not in edges[a]: edges[a].add(b); degree[b]+=1
    queue=deque(p for p in degree if not degree[p]); count=0
    while queue:
        p=queue.popleft(); count+=1
        for k in edges[p]:
            degree[k]-=1
            if not degree[k]: queue.append(k)
    if count!=len(degree): raise ValueError('This relationship would create an ancestry or generation cycle.')
    return c


def attach_children(model, parent, roots, family=None):
    c=FocalTree(model); roots=set(roots)
    if parent not in c.ids or not roots or not roots<=c.ids: raise ValueError('Select existing profiles.')
    if family is not None and family not in c.down_families[parent]: raise ValueError('Invalid destination family.')
    ps=c.families[family] if family is not None else (parent,)
    if roots.intersection(ps): raise ValueError('A profile cannot be its own parent.')
    for k in roots:
        if family is not None and k in c.children[family]: raise ValueError('That family already contains the child.')
        if set(ps)<=c.parents_of[k]: raise ValueError('These parental relationships already exist.')
        if len(set(ps)|c.parents_of[k])>2: raise ValueError('This would add more than two distinct parents. Review the existing parental families first.')
    m=deepcopy(model)
    if family is None: family=new_family(m,ps)
    m.children[family]=list(m.children.get(family,()))+sorted(roots)
    validate(m,roots|set(ps)); return m


def attach_spouse(model,a,b):
    c=FocalTree(model)
    if a==b or not {a,b}<=c.ids: raise ValueError('Select two different profiles.')
    if b in c.partners[a]: raise ValueError('These profiles already share a family.')
    m=deepcopy(model); new_family(m,(a,b)); validate(m,{a,b}); return m


def branch_scope(c, f, roots):
    roots=set(roots)
    if f not in c.families or not roots or not roots<=set(c.children[f]): raise ValueError('Select a parental connector.')
    people=set(); todo=list(roots)
    while todo:
        p=todo.pop()
        if p not in people: people.add(p); todo.extend(c.children_of[p]-people)
    descendants=set(people)
    for p in descendants: people.update(c.partners[p])
    if people.intersection(c.families[f]): raise ValueError('The branch overlaps its source parents. Review this family manually.')
    # Family-specific external connections, including hidden relatives.
    external=set()
    for g,ps in c.families.items():
        if len(ps)==2 and ((ps[0] in people)!=(ps[1] in people)):
            external.add((g,ps[0],ps[1],'spouse'))
        for a in ps:
            for k in c.children[g]:
                if (a in people)!=(k in people) and not (g==f and k in roots):
                    external.add((g,a,k,'parent'))
    return people,external


def detach_children(model,f,roots):
    c=FocalTree(model); roots=set(roots)
    if f not in c.families or not roots or not roots<=set(c.children[f]): raise ValueError('Select an existing parental connector.')
    m=deepcopy(model); m.children[f]=[k for k in m.children[f] if k not in roots]
    # Keep the couple, but remove an empty single-parent family record.
    if not m.children[f] and len(c.families[f])==1:
        del m.families[f]; del m.children[f]
    return m


def detach_branch(model,f,roots):
    """Detach selected roots from parents, retaining their known sibling group.

    Parentless family records are already supported by FocalTree, geometry,
    GEDCOM and transfer. No artificial parent or spouse is created. Move
    branch deliberately uses detach_children instead: the destination family
    supplies the sibling connection in that operation.
    """
    c=FocalTree(model)
    roots=set(roots)
    m=detach_children(model,f,roots)
    if len(roots)>1:
        after=FocalTree(m)
        if not any(not ps and roots<=set(after.children[g])
                   for g,ps in after.families.items()):
            g=new_family(m,())
            m.children[g]=[k for k in c.children[f] if k in roots]
    return m


def detach_spouse(model,f):
    c=FocalTree(model)
    if len(c.families.get(f,()))!=2: raise ValueError('Select a spouse connector.')
    if c.children[f]: raise ValueError('This family has children. Detach the child relationships explicitly first; parentage will not be silently changed.')
    m=deepcopy(model); del m.families[f]; m.children.pop(f,None); return m


def move_branch(model,f,roots,parent,family):
    c=FocalTree(model); people,_=branch_scope(c,f,roots)
    if parent in people or (family is not None and people.intersection(c.families[family])):
        raise ValueError('Choose a destination outside the moving branch.')
    if family==f: raise ValueError('Choose a different destination family.')
    return attach_children(detach_children(model,f,roots),parent,roots,family)


def delete_profiles(model,ids):
    ids=set(ids)
    if not ids or not ids<=model.people.keys(): raise ValueError('Select existing profiles.')
    m=deepcopy(model)
    for p in ids: del m.people[p]
    for f,pair in list(m.families.items()):
        if not ids.intersection(pair) and not ids.intersection(m.children.get(f,())): continue
        ps=tuple(None if p in ids else p for p in pair)
        ks=[k for k in m.children.get(f,()) if k not in ids]
        if not any(p in model.people for p in pair) and len(ks)>=2:
            # Q6C: deleting one sibling must not erase the remaining sibling family.
            m.families[f]=ps; m.children[f]=ks; continue
        if not any(p in m.people for p in ps) or (sum(p in m.people for p in ps)==1 and not ks):
            del m.families[f]; m.children.pop(f,None)
        else:
            m.families[f]=ps; m.children[f]=ks
    return m
