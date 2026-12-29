"""REV011A3 — common database overview using the established descendant branch layout.
Display only: repeated appearances are labelled; each family is expanded once.
"""
from branch_layout import build_branch
from collections import defaultdict

def overview_geometry(model, editable=False, include_groups=False, repair_keys=False):
    ids=set(model.people); adjacency={p:set() for p in ids}; children=set()
    own=defaultdict(list); families={}; kids={}
    for f,pair in model.families.items():
        parents=list(dict.fromkeys(p for p in pair if p in ids))
        descendants=list(dict.fromkeys(p for p in model.children.get(f,[]) if p in ids))
        if not parents: continue
        families[f]=tuple((parents+[None,None])[:2]); kids[f]=descendants
        children.update(descendants)
        members=parents+descendants
        for p in members: adjacency[p].update(members)
        for p in parents: own[p].append(f)
    remaining=set(ids); components=[]
    while remaining:
        seed=min(remaining); group={seed}; todo=[seed]
        while todo:
            for q in adjacency[todo.pop()]-group: group.add(q); todo.append(q)
        remaining-=group; components.append(group)
    boxes=[]; lines=[]; tagged=[]; seen=set(); expanded=set(); drawing_groups=[]
    def emit(coords, links, key=None):
        lines.append((*coords,key) if repair_keys else coords); tagged.append((*coords, tuple(links)))
    class LayoutModel:
        def own_families(self,p):
            result=[f for f in own[p] if f not in expanded]
            expanded.update(result)
            return result
    adapter=LayoutModel(); adapter.families=families; adapter.children=kids
    def draw(node,left,y):
        cx=left+node['cx']; p=node['person']
        def box(person,x):
            boxes.append((person,x-95,y,person in seen)); seen.add(person)
        box(p,cx); bottom=y+64
        for i,g in enumerate(node['groups']):
            px=cx+g['offset']; j=cx; start=y+64
            if g['partner']:
                box(g['partner'],px); emit((cx,y+32,px,y+32), [(p,g['partner'],'spouse')]); j=(cx+px)/2; start=y+32
            if g['kids']:
                route=y+110+i*18; ky=y+max(195,145+18*len(node['groups'])); kx=left+g['left']; centers=[]
                for child in g['kids']:
                    centers.append(kx+child['cx']); bottom=max(bottom,draw(child,kx,ky)); kx+=child['width']
                parents=[q for q in families[g['f']] if q is not None]
                links=[(q,k['person'],'parent') for q in parents for k in g['kids'] if q!=k['person']]
                emit((j,start,j,route),links,(g["f"],None))
                emit((min([j]+centers),route,max([j]+centers),route),links,(g["f"],None))
                for c,k in zip(centers,g['kids']):
                    emit((c,route,c,ky),[(q,k['person'],'parent') for q in parents if q!=k['person']],(g["f"],k["person"]))
        return bottom
    y=0; x=0; shelf_bottom=0
    for group in sorted(components,key=lambda g:(-len(g),min(g))):
        roots=sorted(group-children)+sorted(group & children)
        for p in roots:
            if p in seen and not any(f not in expanded for f in own[p]): continue
            node=build_branch(adapter,p,None,set())
            if x and x+node['width']>2200: x=0; y=shelf_bottom+140
            first_box,first_line=len(boxes),len(tagged)
            shelf_bottom=max(shelf_bottom,draw(node,x,y)); x+=node['width']+100
            drawing_groups.append((first_box,len(boxes),first_line,len(tagged)))
        if len(group)>1: x=0; y=shelf_bottom+180
    assert seen==ids, 'Overview omitted profiles'
    if include_groups: return boxes,tagged if editable else lines,drawing_groups
    return boxes,tagged if editable else lines

# REV010C7 — only wholly transferred, unattached components belong on the workbench.
def floating_geometry(model, visible):
    from types import SimpleNamespace
    ids=set(model.people); transferred=set(getattr(model,'transferred_records',{})) & ids
    adjacency={p:set() for p in ids}; memberships={}
    for f,pair in model.families.items():
        members=(set(pair)|set(model.children.get(f,[]))) & ids
        memberships[f]=members
        for p in members: adjacency[p].update(members)
    remaining=set(transferred)
    while remaining:
        seed=min(remaining); group={seed}; todo=[seed]
        while todo:
            for q in adjacency[todo.pop()]-group: group.add(q); todo.append(q)
        remaining-=group
        if not group <= transferred or group & visible: continue
        families={f:model.families[f] for f,m in memberships.items() if m and m <= group}
        subset=SimpleNamespace(people={p:model.people[p] for p in group},families=families,children={f:model.children.get(f,[]) for f in families})
        yield overview_geometry(subset)


def initial_scale(width, height):
    """Readable initial viewport, with the entire tree in the scene."""
    from math import sqrt
    return max(0.15, min(1.0, sqrt(max(1, width*height)/(30*240*195))))

# REV011A3L — experimental format-independent connected component layout.
def connected_overview_geometry(model, editable=False, include_groups=False, repair_keys=False, engine="Our Layout"):
    if engine == "Graphviz":
        from external_tree_layout import full_geometry
        return full_geometry(model, editable, include_groups, repair_keys)
    from sandbox_layout import arrange, component, pack_components
    ids=set(model.people); links=set(); families=[]
    for f,pair in model.families.items():
        ps=tuple(dict.fromkeys(p for p in pair if p in ids))
        ks=tuple(dict.fromkeys(p for p in model.children.get(f,[]) if p in ids))
        if not ps: continue
        families.append((f,ps,ks))
        if len(ps)==2: links.add((*ps,'spouse'))
        links.update((p,k,'parent') for p in ps for k in ks if p!=k)
    remaining=set(ids); blocks=[]; groups=[]
    while remaining:
        seed=min(remaining); group=component(seed,links)&ids; remaining-=group
        local=[l for l in links if l[0] in group and l[1] in group]
        # Reuse established generation solver; inconsistent ancestry must not be silently changed.
        positions=arrange(group,local,seed,{seed:(0,0)})
        fs=[(f,ps,ks) for f,ps,ks in families if ps[0] in group]
        # REV011A3M: spouse blocks stay together; alternating barycentric sweeps
        # order blocks by their relatives in adjacent generations.
        rows=defaultdict(list); spouse_links=[l for l in local if l[2]=='spouse']
        todo=set(group); owner={}; blocks_row=[]
        while todo:
            p=min(todo); members=component(p,spouse_links)&todo; todo-=members
            block=sorted(members); idx=len(blocks_row); blocks_row.append(block)
            for q in block: owner[q]=idx
            rows[positions[p][1]].append(idx)
        levels=sorted(rows); neighbors=defaultdict(set)
        for p,q,k in local:
            if k=='parent': neighbors[owner[p]].add(owner[q]); neighbors[owner[q]].add(owner[p])
        def horizontal():
            out={}
            for row in rows.values():
                width=sum(len(blocks_row[i])*250+40 for i in row)-40
                x=-width/2
                for i in row:
                    for p in blocks_row[i]: out[p]=x; x+=250
                    x+=40
            return out
        for sweep in range(12):
            for level in (levels if sweep%2==0 else levels[::-1]):
                xs=horizontal(); centers={i:sum(xs[p] for p in block)/len(block) for i,block in enumerate(blocks_row)}
                def score(i):
                    ns=[centers[j] for j in neighbors[i] if (positions[blocks_row[j][0]][1]<level if sweep%2==0 else positions[blocks_row[j][0]][1]>level)]
                    return sum(ns)/len(ns) if ns else centers[i]
                rows[level].sort(key=score)
        xs=horizontal()
        if engine == 'Graphviz':
            from external_tree_layout import horizontal_positions
            xs=horizontal_positions(rows,blocks_row,neighbors)
        lanes={}; heights={}; y=0
        for level in levels:
            heights[level]=y; used=[]
            for f,ps,ks in fs:
                if positions[ps[0]][1]!=level: continue
                coords=[xs[p]+95 for p in (*ps,*ks)]; lo,hi=min(coords),max(coords)
                lane=next((i for i,intervals in enumerate(used) if all(hi+12<a or lo-12>b for a,b in intervals)),len(used))
                if lane==len(used): used.append([])
                used[lane].append((lo,hi)); lanes[f]=lane
            y+=max(195,135+24*len(used))
        blocks.append({p:(xs[p],heights[positions[p][1]]) for p in group}); groups.append((group,fs,lanes))
    pos=pack_components(blocks); boxes=[]; lines=[]; tagged=[]; ranges=[]
    def emit(x,y,u,v,tags,key=None):
        if (x,y)==(u,v): return
        lines.append((x,y,u,v,key) if repair_keys else (x,y,u,v))
        tagged.append((x,y,u,v,tuple(tags)))
    for group,fs,lanes in groups:
        a,c=len(boxes),len(lines)
        for p in sorted(group):
            x,y=pos[p]; boxes.append((p,x,y,False))
        for i,(f,ps,ks) in enumerate(fs):
            centers=[(pos[p][0]+95,pos[p][1]) for p in ps]
            j=sum(x for x,y in centers)/len(centers); top=max(y for x,y in centers)
            route=top+105+24*lanes[f]; start=top+64
            if len(ps)==2:
                (x,y),(u,v)=centers; tags=[(*ps,'spouse')]
                # Nonadjacent spouses route below the cards instead of through intervening profiles.
                between=any(min(x,u)<pos[p][0]+95<max(x,u) and pos[p][1]==y for p in group if p not in ps)
                if between:
                    lane=top+78+24*lanes[f]
                    emit(x,y+64,x,lane,tags); emit(x,lane,u,lane,tags); emit(u,lane,u,v+64,tags); start=lane
                else:
                    emit(x,y+32,u,v+32,tags); start=top+32
            if ks:
                tags=[(p,k,'parent') for p in ps for k in ks if p!=k]
                if not tags: continue
                emit(j,start,j,route,tags,(f,None))
                xs=[pos[k][0]+95 for k in ks]
                emit(min([j]+xs),route,max([j]+xs),route,tags,(f,None))
                for k,x in zip(ks,xs):
                    emit(x,route,x,pos[k][1],[(p,k,'parent') for p in ps if p!=k],(f,k))
        ranges.append((a,len(boxes),c,len(lines)))
    assert len(boxes)==len(ids)
    result=(boxes,tagged if editable else lines)
    return (*result,ranges) if include_groups else result
