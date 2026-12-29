"""Q10H Sandbox-only automatic topology edit placement (no Qt or model writes)."""
from family_tree_geometry import CARD_W, CARD_H


def affected_profiles(old, new):
    """Find all surviving members of old/new components touched by an edit."""
    touched=old.ids ^ new.ids
    for f in old.model.families.keys() | new.model.families.keys():
        a=old.model.families.get(f,()); b=new.model.families.get(f,())
        x=tuple(old.model.children.get(f,())); y=tuple(new.model.children.get(f,()))
        if a!=b or x!=y:
            touched.update(p for p in (*a,*b,*x,*y) if p is not None)
    old_groups=set().union(*(old.owner.get(p,set()) for p in touched))
    return set().union(*(new.owner.get(p,set()) for p in touched|old_groups))


def bounds(points):
    # Include room for extension arrows and typical connector junctions.
    return (min(x for x,y in points)-12,min(y for x,y in points)-42,
            max(x for x,y in points)+CARD_W+12,max(y for x,y in points)+CARD_H+42)


def overlaps(a,b):
    return a[0]<b[2] and b[0]<a[2] and a[1]<b[3] and b[1]<a[3]


def separate_components(controller, positions, old_positions, affected, anchor=None):
    """Place rebuilt components as rigid blocks, leaving other trees untouched.

    Prefer the old working card location. If occupied, choose the nearest of
    four guaranteed-clear positions around the existing component bounds.
    Existing user-made overlap between unrelated trees is not changed here.
    """
    positions=dict(positions); fixed=[]; pending=[]; shifts=[]
    for group in controller.components:
        shown=group & positions.keys()
        if not shown: continue
        if group & affected: pending.append((group,shown))
        else: fixed.append(bounds([positions[p] for p in shown]))
    pending.sort(key=lambda pair:(anchor not in pair[0],-len(pair[0]),min(pair[0])))
    for group,shown in pending:
        available=shown & old_positions.keys()
        pin=anchor if anchor in available else min(available) if available else None
        dx,dy=(0,0) if pin is None else (old_positions[pin][0]-positions[pin][0],old_positions[pin][1]-positions[pin][1])
        a=bounds([(positions[p][0]+dx,positions[p][1]+dy) for p in shown])
        if any(overlaps(a,b) for b in fixed):
            gap=48
            candidates=[(min(b[0] for b in fixed)-a[2]-gap,0),
                        (max(b[2] for b in fixed)-a[0]+gap,0),
                        (0,min(b[1] for b in fixed)-a[3]-gap),
                        (0,max(b[3] for b in fixed)-a[1]+gap)]
            u,v=min(candidates,key=lambda d:abs(d[0])+abs(d[1]))
            dx+=u;dy+=v
        for p in shown:
            x,y=positions[p];positions[p]=(x+dx,y+dy)
        fixed.append(bounds([positions[p] for p in shown]));shifts.append((group,dx,dy))
    return positions,shifts
