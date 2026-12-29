"""REV011A3P4 — family-centred geometry for the focused Sandbox preview.

Pure display code. Input is a format-independent model (people, families,
children). No database, Qt, editing, or spreadsheet dependencies. A family ID
is retained on every segment, including when the same child has two recorded
parental families. All spouses supplied by the projection remain visible.

One card per person; spouse groups occupy a single generation. Long parental
links use reserved intermediate row slots, not vertical lines through cards.
This is a heuristic, not a guarantee of a crossing-free genealogy drawing.
"""
from collections import defaultdict, deque
from heapq import heappop, heappush
from bisect import bisect_left, bisect_right

CARD_W, CARD_H = 190, 64
PARTNER_GAP, GROUP_GAP = 64, 84


def _spouse_order(members, adjacency, pairs):
    """Keep a two-spouse hub in the middle, and ordinary couples side by side."""
    members = set(members)
    if len(members) <= 1:
        return sorted(members)
    if len(members) == 2:
        for pair in pairs:
            if set(pair) == members:
                return list(pair)
    # A chain of partnerships can be drawn without nonadjacent spouse links.
    ends = sorted(p for p in members if len(adjacency[p]) == 1)
    if ends and all(len(adjacency[p]) <= 2 for p in members):
        order = [ends[0]]
        while True:
            following = sorted(adjacency[order[-1]] - set(order))
            if not following:
                break
            order.append(following[0])
        if len(order) == len(members):
            return order
    # For larger spouse networks keep the most connected person central.
    hub = min(members, key=lambda p: (-len(adjacency[p]), p))
    order = deque([hub]); seen = {hub}; queue = deque([hub])
    while queue:
        for p in sorted(adjacency[queue.popleft()] - seen):
            if len(order) % 2:
                order.appendleft(p)
            else:
                order.append(p)
            seen.add(p); queue.append(p)
    return list(order)


def _separate(order, desired, widths):
    """Least-squares placement with a minimum gap, using pooled adjacent blocks."""
    if not order:
        return {}
    offsets = [0.0]
    for a, b in zip(order, order[1:]):
        offsets.append(offsets[-1] + (widths[a] + widths[b])/2 + GROUP_GAP)
    pools = []
    for i, node in enumerate(order):
        pools.append([i, i+1, desired[node]-offsets[i], 1])
        while len(pools) > 1 and pools[-2][2]/pools[-2][3] > pools[-1][2]/pools[-1][3]:
            a, b = pools[-2:]; pools[-2:] = [[a[0], b[1], a[2]+b[2], a[3]+b[3]]]
    return {order[i]: offsets[i]+total/count for a,b,total,count in pools for i in range(a,b)}


def _candidate_geometry(model, focal=None, variant=0):
    """Return (boxes, segments). Boxes match the common geometry convention.

    Segment = (x1,y1,x2,y2,relationship_tags,family_id). Coordinates are local
    to the view. Tags are actual source relationships, never inferred ones.
    """
    ids = set(model.people)
    if not ids:
        return [], []
    families = []
    spouses = {p:set() for p in ids}
    # Q6C: layout-only junction slots, never profile records or parent tags.
    real_ids = set(ids); sibling_groups = {}; virtual = set()
    slot = min(ids | {0}) - 1
    for f,pair in model.families.items():
        ps = tuple(dict.fromkeys(p for p in pair if p in ids))
        ks = tuple(dict.fromkeys(k for k in model.children.get(f,()) if k in ids and k not in ps))
        if not ps:
            if len(ks) < 2: continue
            sibling_groups[f] = ks
            ps = (slot,); virtual.add(slot); ids.add(slot); spouses[slot] = set(); slot -= 1
        families.append((f,ps,ks))
        if len(ps) == 2:
            a,b = ps; spouses[a].add(b); spouses[b].add(a)
    # Contract spouse-connected components to generation blocks.
    members, owner, offsets, widths = {}, {}, {}, {}
    todo = set(ids)
    pairs = [ps for _,ps,_ in families if len(ps)==2]
    while todo:
        seed = min(todo); group = {seed}; queue = [seed]
        while queue:
            for p in spouses[queue.pop()] - group:
                group.add(p); queue.append(p)
        todo -= group
        node = len(members)
        order = _spouse_order(group, spouses, pairs)
        members[node] = order
        widths[node] = len(order)*CARD_W + (len(order)-1)*PARTNER_GAP
        for i,p in enumerate(order):
            owner[p] = node
            offsets[p] = -widths[node]/2 + CARD_W/2 + i*(CARD_W+PARTNER_GAP)
    incoming = defaultdict(set); outgoing = defaultdict(set)
    for f,ps,ks in families:
        a = owner[ps[0]]
        for k in ks:
            b = owner[k]
            if a == b:
                raise ValueError('A parental relationship occurs within one spouse group. Review the source family before using this layout.')
            outgoing[a].add(b); incoming[b].add(a)
    # Topological ranks, followed by a reverse pass that brings otherwise
    # shallow maternal/paternal roots down to their first visible child.
    rank = dict.fromkeys(members,0); degree = {a:len(incoming[a]) for a in members}
    ready = [a for a in members if not degree[a]]
    import heapq
    heapq.heapify(ready); ordered = []
    while ready:
        a = heappop(ready); ordered.append(a)
        for b in sorted(outgoing[a]):
            rank[b] = max(rank[b],rank[a]+1); degree[b] -= 1
            if not degree[b]: heappush(ready,b)
    if len(ordered) != len(members):
        raise ValueError('Source relationships contain an inconsistent generation cycle. No relationships have been changed.')
    for a in reversed(ordered):
        if outgoing[a]: rank[a] = min(rank[b]-1 for b in outgoing[a])
    # Long edges get virtual slots in intervening rows. They are not profiles.
    rows = defaultdict(list)
    for a in members: rows[rank[a]].append(a)
    links = defaultdict(list); paths = {}; next_node = len(members)
    # A child's port is centred unless it has multiple recorded parental families.
    child_families = defaultdict(list)
    for f,ps,ks in families:
        for k in ks: child_families[k].append(f)
    port = {(f,k): (i-(len(fs)-1)/2)*min(24,120/max(1,len(fs)-1))
            for k,fs in child_families.items() for i,f in enumerate(fs)}
    # Separate bottom ports for different single-parent family records.
    single = defaultdict(list)
    for f,ps,ks in families:
        if len(ps)==1 and ks: single[ps[0]].append(f)
    departure = {f:(i-(len(fs)-1)/2)*min(24,72/max(1,len(fs)-1))
                 for fs in single.values() for i,f in enumerate(fs)}
    for f,ps,ks in families:
        a = owner[ps[0]]; parent_offset = sum(offsets[p] for p in ps)/len(ps)+departure.get(f,0)
        for k in ks:
            b = owner[k]; path = [a]
            for r in range(rank[a]+1,rank[b]):
                v = next_node; next_node += 1; rank[v] = r; widths[v] = 8
                rows[r].append(v); path.append(v)
            path.append(b); paths[f,k] = path
            for i,(u,v) in enumerate(zip(path,path[1:])):
                ou = parent_offset if i==0 else 0
                ov = offsets[k]+port[f,k] if v==b else 0
                links[u].append((v,ou,ov)); links[v].append((u,ov,ou))
    levels = sorted(rows)
    # Initial top-down order respects the source child order when siblings
    # share the same parent junction. Later sweeps reduce cross-family crossings.
    centers = {}
    first_child_order = {}
    for fi,(_,_,ks) in enumerate(families):
        for ki,k in enumerate(ks):
            first_child_order.setdefault(owner[k],(fi,ki))
    for r in levels:
        order = rows[r]
        def seed_score(a):
            ns = [centers[b]+ob-oa for b,oa,ob in links[a] if b in centers and rank[b]<r]
            return sum(ns)/len(ns) if ns else 0
        order.sort(key=lambda a:(seed_score(a),first_child_order.get(a,(len(families),a))))
        if variant == 1:
            order.reverse()
        elif variant == 2:
            order.sort(key=lambda a:(seed_score(a),tuple(-v for v in first_child_order.get(a,(len(families),a)))))
        elif variant == 3:
            order.sort(key=lambda a:(seed_score(a),-a))
        desired = {a:seed_score(a) for a in order}
        centers.update(_separate(order,desired,widths))
    # Preserve the child order within an ordinary sibling group where possible.
    # Sweeps only affect view geometry, not family records or child order data.
    for sweep in range(10):
        down = (sweep+int(variant==3))%2==0
        for r in (levels if down else levels[::-1]):
            order = rows[r]
            def desired(a):
                ns = [centers[b]+ob-oa for b,oa,ob in links[a] if (rank[b]<r if down else rank[b]>r)]
                return sum(ns)/len(ns) if ns else centers[a]
            targets = {a:desired(a) for a in order}
            order.sort(key=lambda a:targets[a])
            centers.update(_separate(order,targets,widths))
    # Refine alignment without further reordering. Both directions participate.
    for sweep in range(8):
        for r in (levels if sweep%2==0 else levels[::-1]):
            order = rows[r]; targets = {}
            for a in order:
                ns = [centers[b]+ob-oa for b,oa,ob in links[a]]
                targets[a] = (sum(ns)+centers[a])/(len(ns)+1)
            centers.update(_separate(order,targets,widths))
    x = {p:centers[owner[p]]+offsets[p] for p in ids}
    shift = x.get(focal,0)
    x = {p:v-shift for p,v in x.items()}; centers = {a:v-shift for a,v in centers.items()}
    # Allocate independent horizontal lanes for spouse links and family buses.
    # Intervals on the same lane may not overlap, even for different marriages.
    def allocate(used,lo,hi):
        lo,hi = sorted((lo,hi))
        for i,intervals in enumerate(used):
            if all(hi+12<a or lo-12>b for a,b in intervals):
                intervals.append((lo,hi)); return i
        used.append([(lo,hi)]); return len(used)-1
    spouse_lanes = defaultdict(list); bus_lanes = defaultdict(list)
    spouse_info = {}; buses = defaultdict(list)
    for f,ps,ks in families:
        r = rank[owner[ps[0]]]; j = sum(x[p] for p in ps)/len(ps)+departure.get(f,0)
        lane = None
        if len(ps)==2:
            a,b = ps
            if abs(x[a]-x[b]) > CARD_W+PARTNER_GAP+1:
                lane = allocate(spouse_lanes[r],x[a],x[b])
        spouse_info[f] = (r,j,lane)
        if ks:
            ends = []
            for k in ks:
                path = paths[f,k]; nxt = path[1]
                ends.append((k, x[k]+port[f,k] if len(path)==2 else centers[nxt],len(path)==2))
            buses[r].append((f,j,ends,ps))
            for k in ks:
                path = paths[f,k]
                for i in range(1,len(path)-1):
                    a,b = path[i:i+2]
                    last = i==len(path)-2
                    buses[rank[a]].append((f,centers[a],[(k,x[k]+port[f,k] if last else centers[b],last)],ps))
    lane_records = defaultdict(list)
    for r,entries in buses.items():
        for f,j,ends,ps in entries:
            xx = [j]+[u for _,u,_ in ends]
            lane = allocate(bus_lanes[r],min(xx),max(xx))
            lane_records[r].append((f,j,ends,ps,lane))
    y = {}; top = 0
    for r in levels:
        y[r] = top
        top += max(164, 126 + 18*len(spouse_lanes[r]) + 18*len(bus_lanes[r]))
    boxes = [(p,x[p]-CARD_W/2,y[rank[owner[p]]],False) for p in sorted(real_ids)]
    segments = []
    def emit(a,b,c,d,tags,f):
        if abs(a-c)+abs(b-d)>1e-7:
            segments.append((a,b,c,d,tuple(tags),f))
    for f,ps,ks in families:
        r,j,lane = spouse_info[f]; yy = y[r]
        if len(ps)==2:
            a,b = sorted(ps,key=x.get); tags = [(*ps,'spouse')]
            if lane is None:
                emit(x[a]+CARD_W/2,yy+32,x[b]-CARD_W/2,yy+32,tags,f)
            else:
                sy = yy+88+18*lane
                emit(x[a],yy+CARD_H,x[a],sy,tags,f)
                emit(x[a],sy,x[b],sy,tags,f)
                emit(x[b],sy,x[b],yy+CARD_H,tags,f)
    for r,entries in lane_records.items():
        for f,j,ends,ps,lane in entries:
            yy = y[r]; route = yy+100+18*len(spouse_lanes[r])+18*lane
            original_r,_,sl = spouse_info[f]
            if r==original_r:
                start = yy+(32 if len(ps)==2 and sl is None else CARD_H if sl is None else 88+18*sl)
            else:
                start = yy
            if f in sibling_groups:
                siblings = sibling_groups[f]
                tags = [(siblings[0],k,'siblings') for k in siblings[1:]]
                # Omit the fictitious parent's stem; only a sibling bus is drawn.
                if r != original_r: emit(j,start,j,route,tags,f)
                xx = ([j] if r != original_r else []) + [u for _,u,_ in ends]
                emit(min(xx),route,max(xx),route,tags,f)
                for k,u,last in ends: emit(u,route,u,y[r+1],tags,f)
            else:
                tags = [(p,k,'parent') for p in ps for k,_,_ in ends]
                emit(j,start,j,route,tags,f)
                xx = [j]+[u for _,u,_ in ends]
                emit(min(xx),route,max(xx),route,tags,f)
                for k,u,last in ends:
                    emit(u,route,u,y[r+1],[(p,k,'parent') for p in ps],f)
    return boxes,segments


# REV011A3P4 — crossing-aware layout selection and presentation.
# All candidate routes are computed from the same immutable visible projection.
# The focal person and expanded/collapsed branches are not changed to improve
# geometry. A crossing is not a family junction.
def routing_crossings(segments):
    """Return (vertical index, horizontal index, x, y) for different-family crossings.

    Indexed by horizontal lane height so large trees do not need a full
    all-pairs comparison. Shared endpoints are included for colour distinction.
    """
    horizontal = defaultdict(list)
    vertical = []
    for i,(x,y,u,v,tags,f) in enumerate(segments):
        if abs(y-v)<1e-7:
            horizontal[y].append((min(x,u),max(x,u),i,f))
        elif abs(x-u)<1e-7:
            vertical.append((x,min(y,v),max(y,v),i,f))
    heights = sorted(horizontal)
    result = []
    for x,lo,hi,i,f in vertical:
        for y in heights[bisect_left(heights,lo-1e-7):bisect_right(heights,hi+1e-7)]:
            for a,b,j,g in horizontal[y]:
                if f!=g and a-1e-7<=x<=b+1e-7:
                    result.append((i,j,x,y))
    return result


def family_geometry(model, focal=None):
    """Prefer the established layout; try alternatives only for ambiguous routes."""
    best = _candidate_geometry(model,focal)
    score = len(routing_crossings(best[1]))
    if not score:
        return best
    # Try deterministic alternative row orders. Keep the first equally good
    # candidate to avoid gratuitous rearrangement of the accepted baseline.
    for variant in (2,3,1):
        candidate = _candidate_geometry(model,focal,variant)
        n = len(routing_crossings(candidate[1]))
        if n < score:
            best,score = candidate,n
            if not score: break
    return best


def crossing_gaps(segments, crossings):
    """Break one stroke at a crossing, never at its endpoints or own junctions.

    The underlying geometry and relationship tags remain intact. A short gap
    makes the other stroke read as passing over, not joining, the first.
    """
    gaps = defaultdict(list)
    # Record same-family junctions so a gap never erases a real branch join.
    endpoints = defaultdict(list)
    for x,y,u,v,tags,f in segments:
        endpoints[f].extend(((x,y),(u,v)))
    for i,j,x,y in crossings:
        for index,point in ((i,y),(j,x)):
            a,b,c,d,tags,f = segments[index]
            is_vertical = abs(a-c)<1e-7
            lo,hi = sorted((b,d) if is_vertical else (a,c))
            radius = min(7.0,point-lo-2,hi-point-2)
            if radius < 3: continue
            if any(abs(px-x)<1e-7 and abs(py-y)<=radius+1 if is_vertical
                   else abs(py-y)<1e-7 and abs(px-x)<=radius+1
                   for px,py in endpoints[f]):
                continue
            gaps[index].append((point-radius,point+radius))
            break
    return gaps


def visible_strokes(segment, gaps):
    """Return the painted portions of one orthogonal segment."""
    x,y,u,v,_,_ = segment
    vertical = abs(x-u)<1e-7
    lo,hi = sorted((y,v) if vertical else (x,u))
    cursor = lo
    for a,b in sorted(gaps):
        if a>cursor:
            yield (x,cursor,x,a) if vertical else (cursor,y,a,y)
        cursor = max(cursor,b)
    if cursor<hi:
        yield (x,cursor,x,hi) if vertical else (cursor,y,hi,y)
# END REV011A3P4 crossing-aware layout selection and presentation.
