"""Optional Graphviz horizontal ordering; genealogy ranks remain authoritative."""
import subprocess, shlex

def horizontal_positions(rows, blocks, neighbors):
    levels=sorted(rows)
    statements=['digraph G {', 'graph [rankdir=TB, nodesep=0.55, ranksep=1];', 'node [shape=box, fixedsize=true, height=0.7, label=""];']
    rank={i:r for r,level in enumerate(levels) for i in rows[level]}
    for i,block in enumerate(blocks):
        statements.append(f'b{i} [width={len(block)*250/72:.6f}];')
    for level in levels:
        statements.append('{rank=same; '+'; '.join(f'b{i}' for i in rows[level])+';}')
    for i,ns in sorted(neighbors.items()):
        for j in sorted(ns):
            if rank[i]<rank[j]: statements.append(f'b{i} -> b{j};')
    statements.append('}')
    result=subprocess.run(['dot','-Tplain'],input='\n'.join(statements),text=True,capture_output=True,timeout=30,check=True)
    centers={}
    for line in result.stdout.splitlines():
        parts=shlex.split(line)
        if parts and parts[0]=='node': centers[int(parts[1][1:])]=float(parts[2])*72
    if set(centers)!=set(range(len(blocks))): raise ValueError('Graphviz omitted layout blocks')
    return {p:centers[i]-len(block)*125+j*250 for i,block in enumerate(blocks) for j,p in enumerate(block)}


def full_geometry(model, editable=False, include_groups=False, repair_keys=False):
    from collections import defaultdict
    ids=set(model.people); adj=defaultdict(set); fs=[]
    for f,pair in model.families.items():
        ps=tuple(dict.fromkeys(p for p in pair if p in ids)); ks=tuple(dict.fromkeys(k for k in model.children.get(f,[]) if k in ids and k not in ps))
        if not ps: continue
        fs.append((f,ps,ks))
        for p in (*ps,*ks): adj[p].update((*ps,*ks))
    todo=set(ids); boxes=[]; lines=[]; ranges=[]; offset=0
    while todo:
        group={min(todo)}; pending=list(group)
        while pending:
            for p in adj[pending.pop()]-group: group.add(p); pending.append(p)
        todo-=group
        local=[(f,ps,ks) for f,ps,ks in fs if ps[0] in group]
        names={p:f'p{i}' for i,p in enumerate(sorted(group))}; reverse={v:k for k,v in names.items()}
        statements=['digraph G {','graph [rankdir=TB, nodesep=0.35, ranksep=0.65, splines=polyline];','node [shape=box, fixedsize=true, width=2.638889, height=0.888889, label=""];','edge [dir=none];']
        statements += [n+';' for n in names.values()]; tags={}
        for i,(f,ps,ks) in enumerate(local):
            j=f'f{i}'; statements.append(j+' [shape=point,width=0.04,height=0.04];')
            statements.append('{rank=same; '+'; '.join([j]+[names[p] for p in ps])+';}')
            alltags=[(p,k,'parent') for p in ps for k in ks]
            for p in ps:
                n=names[p]; statements.append(f'{n} -> {j} [constraint=false];'); tags[n,j]=([(*ps,'spouse')] if len(ps)==2 else alltags,(f,None))
            for k in ks:
                n=names[k]; statements.append(f'{j} -> {n};'); tags[j,n]=([(p,k,'parent') for p in ps],(f,k))
        statements.append('}')
        result=subprocess.run(['dot','-Tplain'],input='\n'.join(statements),text=True,capture_output=True,timeout=30,check=True)
        parsed=[shlex.split(l) for l in result.stdout.splitlines() if l.strip()]; height=float(parsed[0][3])*72; width=float(parsed[0][2])*72
        def point(x,y): return float(x)*72+offset,height-float(y)*72
        a,b=len(boxes),len(lines); seen=set(); seen_edges=set()
        for row in parsed:
            if row[0]=='node' and row[1] in reverse:
                p=reverse[row[1]]; x,y=point(*row[2:4]); boxes.append((p,x-95,y-32,False)); seen.add(p)
            elif row[0]=='edge':
                key=tuple(row[1:3]); ls,rkey=tags[key]; seen_edges.add(key)
                n=int(row[3]); pts=[point(*row[4+2*i:6+2*i]) for i in range(n)]
                # Graphviz polyline control points are collinear along each straight segment.
                for (x,y),(u,v) in zip(pts,pts[1:]):
                    if (x,y)==(u,v) or not ls: continue
                    lines.append((x,y,u,v,tuple(ls)) if editable else (x,y,u,v,rkey) if repair_keys else (x,y,u,v))
        if seen!=group or seen_edges!=set(tags): raise ValueError('Graphviz omitted profiles or family edges')
        ranges.append((a,len(boxes),b,len(lines))); offset+=width+180
    print(f'Graphviz full layout: {len(boxes)} profiles, {len(fs)} families, {len(ranges)} components',flush=True)
    return (boxes,lines,ranges) if include_groups else (boxes,lines)
