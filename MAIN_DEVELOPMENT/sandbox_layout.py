"""Pure Python component layout for editable sandbox graphs."""
from collections import defaultdict

def component(seed, links):
    seen={seed}; todo=[seed]
    while todo:
        p=todo.pop()
        for a,b,k in links:
            q=b if a==p else a if b==p else None
            if q is not None and q not in seen: seen.add(q); todo.append(q)
    return seen

def arrange(ids, links, anchor, positions):
    # Spouses share a generation; ancestry must advance one or more levels.
    ids=set(ids); groups=[]; remaining=set(ids)
    spouses=[l for l in links if l[2]=='spouse']
    while remaining:
        g=component(min(remaining),spouses)&ids; groups.append(sorted(g)); remaining-=g
    owner={p:i for i,g in enumerate(groups) for p in g}; levels=[0]*len(groups)
    parents=[(owner[a],owner[b]) for a,b,k in links if k=='parent' and a in ids and b in ids]
    for _ in groups:
        changed=False
        for a,b in parents:
            if levels[b]<=levels[a]: levels[b]=levels[a]+1; changed=True
        if not changed: break
    else:
        if any(levels[b]<=levels[a] for a,b in parents): raise ValueError('Relationships cannot be arranged into consistent generations.')
    rows=defaultdict(list)
    for i,g in enumerate(groups): rows[levels[i]].extend(g)
    out={p:((j-(len(row)-1)/2)*250,level*175) for level,row in rows.items() for j,p in enumerate(row)}
    ax,ay=positions[anchor]; x,y=out[anchor]
    return {p:(u+ax-x,v+ay-y) for p,(u,v) in out.items()}

def families(links):
    parents=defaultdict(set)
    for a,b,k in links:
        if k=='parent': parents[b].add(a)
    groups=defaultdict(list)
    for child,ps in parents.items(): groups[tuple(sorted(ps))].append(child)
    return groups


def pack_components(blocks, origin_y=0):
    """Pack independent layouts in shelves; never change links or existing positions."""
    from math import sqrt
    gap=100
    sizes=[]
    for block in blocks:
        left=min(x for x,y in block.values()); top=min(y for x,y in block.values())
        w=max(x for x,y in block.values())-left+190
        h=max(y for x,y in block.values())-top+76
        sizes.append((block,left,top,w,h))
    if not sizes: return {}
    width=max(max(s[3] for s in sizes),sqrt(sum((s[3]+gap)*(s[4]+gap) for s in sizes)*2.2))
    x=0; y=origin_y; row_h=0; out={}
    for block,left,top,w,h in sorted(sizes,key=lambda s:-s[4]):
        if x and x+w>width: x=0; y+=row_h+gap; row_h=0
        out.update({p:(u-left+x,v-top+y) for p,(u,v) in block.items()})
        x+=w+gap; row_h=max(row_h,h)
    return out
