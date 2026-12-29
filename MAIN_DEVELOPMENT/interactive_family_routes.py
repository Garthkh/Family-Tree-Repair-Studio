"""REV011A3Q1: local connector updates after manual card movement.

The automatic family-centred layout remains authoritative for initial placement.
Unmoved families retain their exact P4 routes. Rigidly translated families retain
all their routes. Only nonuniformly moved families get provisional orthogonal
routes, with original family IDs and relationship tags. No model mutation.
"""
from family_tree_geometry import CARD_W, CARD_H


def moved_routes(model, base_lines, base, positions):
    if all(positions.get(p)==xy for p,xy in base.items()):
        return list(base_lines)
    result = []
    by_family = {}
    for line in base_lines:
        by_family.setdefault(line[-1], []).append(line)
    for f, pair in model.families.items():
        ps = tuple(dict.fromkeys(p for p in pair if p in base and p in positions))
        ks = tuple(dict.fromkeys(p for p in model.children.get(f, ()) if p in base and p in positions and p not in ps))
        if not ps and len(ks)<2: continue
        offsets = {(positions[p][0]-base[p][0], positions[p][1]-base[p][1]) for p in (*ps,*ks)}
        if len(offsets) == 1:
            dx,dy = offsets.pop()
            result.extend((x+dx,y+dy,u+dx,v+dy,tags,f) for x,y,u,v,tags,_ in by_family.get(f,()))
            continue
        def emit(x,y,u,v,tags):
            if abs(x-u)+abs(y-v)>1e-7:
                result.append((x,y,u,v,tuple(tags),f))
        centers = {p:(positions[p][0]+CARD_W/2,positions[p][1]+CARD_H/2) for p in (*ps,*ks)}
        if not ps:
            tags=[(ks[0],k,'siblings') for k in ks[1:]]
            bus=min(positions[k][1] for k in ks)-34
            xs=[centers[k][0] for k in ks]
            emit(min(xs),bus,max(xs),bus,tags)
            for k in ks:
                x,y=centers[k]; emit(x,bus,x,y-CARD_H/2,tags)
            continue
        if len(ps)==2:
            a,b=sorted(ps,key=lambda p:centers[p][0]); ax,ay=centers[a]; bx,by=centers[b]
            tags=[(*ps,'spouse')]
            if abs(ay-by)<1e-7 and bx-ax>=CARD_W:
                emit(ax+CARD_W/2,ay,bx-CARD_W/2,by,tags)
                j=(ax+bx)/2; start=ay
            else:
                start=max(ay,by)+CARD_H/2+22
                emit(ax,ay+CARD_H/2,ax,start,tags); emit(ax,start,bx,start,tags); emit(bx,start,bx,by+CARD_H/2,tags)
                j=(ax+bx)/2
        else:
            j,cy=centers[ps[0]]; start=cy+CARD_H/2
        if ks:
            # Route below the parents; children dragged above parents are still
            # connected to their own top ports. This is a local edit preview,
            # not a promise of collision-free routing for arbitrary placement.
            bus=start+34
            tags=[(p,k,'parent') for p in ps for k in ks]
            emit(j,start,j,bus,tags)
            xs=[centers[k][0] for k in ks]
            emit(min([j]+xs),bus,max([j]+xs),bus,tags)
            for k in ks:
                x,y=centers[k]; emit(x,bus,x,y-CARD_H/2,[(p,k,'parent') for p in ps])
    return result
