"""Q10E: read-only complete repair overview using the accepted focal geometry.
No repair mutations, no replacement of the Sandbox renderer, no database I/O.
"""
from types import SimpleNamespace
from focal_tree import FocalTree
from family_tree_geometry import family_geometry, routing_crossings, crossing_gaps, visible_strokes
from sandbox_layout import pack_components


def repair_key(segment, positions):
    """Only the final drop into a real child card is an individual incision.

    A shared bus/stem (even with only one visible child) selects the entire
    original family junction, including hidden children. A parentless sibling
    connector selects its real family junction as a group, not an invented
    parent or an individual child incision. A spouse stroke is not selectable.
    """
    x,y,u,v,tags,f = segment
    if tags and all(k == 'siblings' for _,_,k in tags):
        return f,None
    if not tags or tags[0][2] != 'parent':
        return None
    kids = {b for a,b,k in tags if k == 'parent'}
    if len(kids) == 1 and abs(x-u)<1e-7 and abs(y-v)>1e-7:
        child = next(iter(kids))
        if child in positions:
            left,top = positions[child]
            if any(abs(h-top)<1e-7 and left < w < left+190 for w,h in ((x,y),(u,v))):
                return f,child
    return f,None


def repair_overview_geometry(model, local_transfer=False):
    """One complete drawing per real connected component, retaining native keys.

    The existing workbench convention puts wholly transferred components above
    the other trees and leaves their overview strokes nonselectable. A malformed
    generation graph uses the old diagnostic geometry, with a visible warning.
    """
    controller = FocalTree(model)
    transferred = set(getattr(model, 'transferred_records', {})) if local_transfer else set()
    main, floating, warnings = [], [], []
    for group in controller.components:
        # A family is owned by its real parent or by its parentless sibling group.
        fs = {f:model.families[f] for f,ps in controller.families.items()
              if (ps and ps[0] in group) or (not ps and controller.children[f] and controller.children[f][0] in group)}
        subset = SimpleNamespace(people={p:model.people[p] for p in sorted(group)},
                                 families=fs, children={f:model.children.get(f,[]) for f in fs})
        is_floating = group <= transferred
        try:
            boxes, segments = family_geometry(subset, focal=min(group))
            positions = {p:(x,y) for p,x,y,_ in boxes}
            gaps = crossing_gaps(segments, routing_crossings(segments))
            lines = []
            for i,segment in enumerate(segments):
                key = None if is_floating else repair_key(segment, positions)
                lines.extend((*stroke,key) for stroke in visible_strokes(segment,gaps.get(i,())))
        except ValueError as exc:
            # Match the existing focal renderer's diagnostic fallback, never
            # silently claim inconsistent source ancestry is a connected layout.
            from common_tree_layout import overview_geometry
            boxes, lines = overview_geometry(subset, repair_keys=True)
            if is_floating: lines = [(*line[:4],None) for line in lines]
            warnings.append(f'Component {min(group)}: {exc}')
        (floating if is_floating else main).append((boxes,lines))

    # Use the same shared packing routine as the Sandbox connected overview.
    # Layout rectangles are represented by private block IDs, not person IDs,
    # so even the diagnostic fallback's repeated cards receive a rigid shift.
    blocks = []
    bounds = []
    for i,(boxes,lines) in enumerate(main):
        xs = [x for _,x,y,_ in boxes]+[x+190 for _,x,y,_ in boxes]
        ys = [y for _,x,y,_ in boxes]+[y+64 for _,x,y,_ in boxes]
        for x,y,u,v,_ in lines: xs.extend((x,u)); ys.extend((y,v))
        left,top,right,bottom = min(xs),min(ys),max(xs),max(ys)
        bounds.append((left,top,right,bottom))
        # pack_components adds 190x76 to the extent of its input coordinates.
        blocks.append({(i,0):(left,top),(i,1):(max(left,right-190),max(top,bottom-76))})
    packed = pack_components(blocks)
    all_boxes, all_lines = [], []
    def append(boxes, lines, dx, dy):
        all_boxes.extend((p,x+dx,y+dy,r) for p,x,y,r in boxes)
        all_lines.extend((x+dx,y+dy,u+dx,v+dy,key) for x,y,u,v,key in lines)
    for i,(boxes,lines) in enumerate(main):
        x,y=packed[i,0]; left,top,_,_=bounds[i]
        append(boxes,lines,x-left,y-top)
    top=min((y for p,x,y,r in all_boxes),default=0)
    left=min((x for p,x,y,r in all_boxes),default=0)
    for boxes,lines in floating:
        dx=left-min(x for p,x,y,r in boxes)
        dy=top-100-max(y+64 for p,x,y,r in boxes)
        append(boxes,lines,dx,dy)
        top=min(y+dy for p,x,y,r in boxes)
    assert {p for p,x,y,r in all_boxes} == set(model.people), 'Overview omitted profiles'
    return all_boxes, all_lines, warnings
