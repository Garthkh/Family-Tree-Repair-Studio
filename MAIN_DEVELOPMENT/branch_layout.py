"""Qt-independent descendant layout. Coordinates relative to subtree left edge."""
BOX=190
PITCH=300
GAP=60
LEVEL=195

def build_branch(model, person, depth, collapsed, path=(), ancestors=frozenset()):
    cycle=person in ancestors
    families=model.own_families(person) if not cycle else []
    expanded=depth != 0 and path not in collapsed
    groups=[]
    for f in families:
        a,b=model.families[f]; partner=(b if a==person else a)
        kids=[build_branch(model,k,None if depth is None else depth-1,collapsed,path+((f,i,k),),ancestors|{person}) for i,k in enumerate(model.children.get(f,[]))] if expanded else []
        groups.append(dict(f=f,partner=partner,kids=kids))
    known=[g for g in groups if g['partner']]
    for i,g in enumerate(known):
        g['offset']=PITCH if i==0 else -(i)*PITCH
        g['colour_index']=i
    for g in groups: g['multiple']=len(known)>1
    for g in groups:
        if not g['partner']:g['offset']=0
    # Keep child groups in the same left-to-right order as their union junctions.
    groups.sort(key=lambda g:g['offset'])
    lo=min([0]+[g['offset'] for g in groups])-125
    hi=max([0]+[g['offset'] for g in groups])+150
    total=sum(sum(k['width'] for k in g['kids']) for g in groups)
    width=max(hi-lo,total,260)+GAP
    cx=(width-(hi-lo))/2-lo
    x=(width-total)/2
    for g in groups:
        g['left']=x
        x+=sum(k['width'] for k in g['kids'])
    return dict(person=person,path=path,cycle=cycle,expandable=bool(any(model.children.get(f) for f in families)) and depth!=0,groups=groups,width=width,cx=cx)
