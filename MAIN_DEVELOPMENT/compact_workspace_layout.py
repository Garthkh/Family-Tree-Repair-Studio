"""Q10G: one standard compact projection per genuine connected component.

Uses FocalTree.reset, the established family geometry and Sandbox packing.
No data changes; hidden relatives and native family IDs remain in the model.
"""
from copy import copy
from family_tree_geometry import family_geometry
from sandbox_layout import pack_components


def geometry_bounds(boxes, lines=()):
    """Common card/arrow/connector extent for both repair and Sandbox."""
    xs=[x for _,x,y,_ in boxes]+[x+190 for _,x,y,_ in boxes]
    ys=[y-26 for _,x,y,_ in boxes]+[y+90 for _,x,y,_ in boxes]
    for line in lines:
        x,y,u,v=line[:4]; xs.extend((x,u)); ys.extend((y,v))
    return min(xs),min(ys),max(xs),max(ys)


def packed_origins(rectangles,left,top):
    """Common shelf origins; rectangles are in geometry_bounds coordinates."""
    blocks=[{(i,0):(x,y),(i,1):(max(x,u-190),max(y,v-76))}
            for i,(x,y,u,v) in enumerate(rectangles)]
    coords=pack_components(blocks)
    return [(left+coords[i,0][0],top+coords[i,0][1]) for i in range(len(blocks))]


def isolated_positions(boxes,lines,ids):
    """Place isolated cards below the visible tree using the repair packing rule.

    ids are supplied in source order. The top of a card's reserved extent is
    26 units above its origin, just as in compact_blocks.
    """
    if not ids: return {}
    left,_,_,bottom=geometry_bounds(boxes,lines) if boxes else (0,0,0,-100)
    rect=(0,-26,190,90)
    return {p:(x,y+26) for p,(x,y) in zip(ids,packed_origins([rect]*len(ids),left,bottom+100))}


def replay(controller, state):
    """Replay display requests against current relationships, not saved visible IDs."""
    _, requests, _, filters = state
    controller.sibling_filters = {
        f: set(ks) & set(controller.children[f]) for f, ks in filters.items()
        if f in controller.children and set(ks) & set(controller.children[f])}
    controller.visible, controller.requests = controller._resolve(
        [(p,d) for p,d in requests if p in controller.ids])


def component_projections(primary, states=()):
    """Share the already built graph; each component owns its own view state."""
    rank = {p:i for i,p in enumerate(primary.model.people)}
    saved = {s[0]: s for s in states if s[0] in primary.ids}
    result = []
    for group in sorted(primary.components,key=lambda g:(-len(g),min(rank[p] for p in g))):
        if primary.focal in group:
            result.append(primary)
            continue
        p = min(group, key=rank.__getitem__)
        old = next((saved[q] for q in sorted(group) if q in saved), None)
        c = copy(primary)
        c.reset(old[0] if old else p)
        if old:
            replay(c, old)
        result.append(c)
    return result


def compact_blocks(primary, states=(), local_transfer=False):
    """Return blocks (controller, subset, boxes, segments, fallback, transferred).

    Place independent groups with space for arrows. Keep the largest ordinary
    group at its usual coordinates and put transferred groups above the others.
    Only inconsistent *visible* generations use the existing diagnostic fallback.
    """
    transferred = set(getattr(primary.model, 'transferred_records', {})) if local_transfer else set()
    blocks, warnings = [], []
    for c in component_projections(primary, states):
        subset = c.subset()
        floating = c.owner[c.focal] <= transferred
        fallback = None
        try:
            boxes, lines = family_geometry(subset, focal=c.focal)
        except ValueError as exc:
            from common_tree_layout import overview_geometry
            boxes, fallback = overview_geometry(subset, repair_keys=True)
            lines = []
            warnings.append(f'Component {c.focal}: {exc}')
        if not boxes:
            raise RuntimeError('Nonempty component has no display cards')
        blocks.append((c, subset, boxes, lines, fallback, floating))
    if not blocks:
        return [], warnings
    def bounds(block):
        _,_,boxes,lines,fallback,_=block
        return geometry_bounds(boxes,lines if fallback is None else fallback)
    def shift(block,dx,dy):
        c,sub,boxes,lines,fallback,floating=block
        boxes=[(p,x+dx,y+dy,r) for p,x,y,r in boxes]
        lines=[(x+dx,y+dy,u+dx,v+dy,tags,f) for x,y,u,v,tags,f in lines]
        if fallback is not None:
            fallback=[(x+dx,y+dy,u+dx,v+dy,key) for x,y,u,v,key in fallback]
        return c,sub,boxes,lines,fallback,floating
    # Anchor the largest ordinary component. Other ordinary groups are packed
    # below it, independent of the currently selected focal person's group.
    normal=[b for b in blocks if not b[-1]]
    floating=[b for b in blocks if b[-1]]
    out=[]
    def pack(items,left,top):
        rectangles=[bounds(b) for b in items]
        origins=packed_origins(rectangles,left,top)
        return [shift(b,x-r[0],y-r[1]) for b,r,(x,y) in zip(items,rectangles,origins)]
    if normal:
        anchor=normal[0]; x,y,u,v=bounds(anchor)
        out=[anchor]+pack(normal[1:],x,v+100)
    if floating:
        left=min((bounds(b)[0] for b in out),default=0)
        top=min((bounds(b)[1] for b in out),default=0)
        stack=pack(floating,left,0)
        bottom=max(bounds(b)[3] for b in stack)
        out=[shift(b,0,top-100-bottom) for b in stack]+out
    # Every real component represented once; not every hidden profile drawn.
    shown=set().union(*(b[0].visible for b in out))
    assert {p for b in out for p,_,_,_ in b[2]} == shown
    assert len(out)==len(primary.components)
    return out,warnings
