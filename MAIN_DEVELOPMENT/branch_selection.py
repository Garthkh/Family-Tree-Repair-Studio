"""Read-only branch scope and external relationship inspection."""
def inspect_branch(model, family, root):
    if family is not None and root not in model.children.get(family, []):
        raise ValueError('Not a parental connection')
    descendants=set(); spouses=set(); internal=set(); pending=[root]
    while pending:
        p=pending.pop()
        if p in descendants: continue
        descendants.add(p)
        for f in model.own_families(p):
            internal.add(f)
            spouses.update(q for q in model.families[f] if q and q != p)
            pending.extend(model.children.get(f, []))
    people=descendants|spouses
    warnings=[]
    for p in sorted(people):
        for f in model.parent_families(p)+model.own_families(p):
            if f not in internal and not (p==root and f==family):
                warnings.append((p,f))
    return people, sorted(set(warnings))


def inspect_junction(model, family):
    roots = tuple(model.children.get(family, []))
    if family not in model.families or not roots or len(set(roots)) != len(roots):
        raise ValueError('Invalid or empty family junction.')
    people = set()
    for child in roots:
        members, _ = inspect_branch(model, family, child)
        people.update(members)
    if not people.issubset(model.people):
        raise ValueError('Invalid person references in selection.')
    if people.intersection(p for p in model.families[family] if p):
        raise ValueError('A parent above the incision is also in the selection.')
    warnings = set()
    for p in people:
        for f in model.parent_families(p) + model.own_families(p):
            if f != family and any(q and q not in people for q in (*model.families[f], *model.children.get(f, []))):
                warnings.add((p, f))
    return roots, people, sorted(warnings)
