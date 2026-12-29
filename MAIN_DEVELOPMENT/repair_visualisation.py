"""Display-only annotations derived from committed in-memory repairs."""
from pathlib import Path
from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QPen, QBrush, QPixmap
from PySide6.QtWidgets import QGraphicsRectItem, QGraphicsSimpleTextItem, QGraphicsPixmapItem


def make_mark(model, before, person, source, destination, branch):
    old = before['children']
    departures = {f for f, kids in old.items() if person in kids and person not in model.children.get(f, [])}
    if destination is None:
        removed = set(before['people']) - set(model.people)
        if not departures:
            departures = {f for f, parents in before['families'].items() if person in parents}
        members = removed
    else:
        members = {person}
        if branch:
            from branch_selection import inspect_branch
            members, _ = inspect_branch(model, destination, person)
    return dict(person=person, name=before['people'][person][0], departures=departures,
                destination=destination, members=members, branch=branch,
                parents={f: before['families'].get(f, ()) for f in departures})


def visible_departure_marks(history):
    """Project repair history into current display marks, without mutating it.

    A later incoming branch replaces earlier deleted-branch ghosts at that
    exact native family ID. Other family sites and move-source ghosts remain.
    Undo removes the latest history entry, naturally revealing the old ghost.
    """
    replaced = set()
    visible = []
    for mark in reversed(history):
        if mark is None:
            continue
        sites = mark['departures']
        if mark['branch'] and mark['destination'] is None:
            sites = sites - replaced
        if sites:
            visible.append(dict(mark, departures=set(sites)))
        if mark['branch'] and mark['destination'] is not None:
            replaced.add(mark['destination'])
    return tuple(reversed(visible))


def draw_departures(scene, state, sites):
    marks, side = state
    if side != 'source': return
    for mark in marks:
        draw_one(scene, mark, sites)

def draw_one(scene, mark, sites):
    for family in sorted(mark['departures']):
        parent_box = None
        for parent in mark['parents'].get(family, ()):
            if not parent: continue
            parent_box = next((i for i in scene.items() if hasattr(i, 'p') and i.p == parent), None)
            if parent_box is not None: break
        if parent_box is None: continue
        anchor = parent_box.sceneBoundingRect()
        x, y = anchor.center().x(), anchor.bottom()
        w,h=280,88
        occupied=[i.sceneBoundingRect().adjusted(-8,-8,8,8) for i in scene.items()]
        # Keep the marker vertically aligned with the surviving parent.
        rect=QRectF(x-w/2,y+16,w,h)
        while any(rect.intersects(o) for o in occupied):
            rect.translate(0,12)
        item=QGraphicsRectItem(0,0,w,h)
        item.setPos(rect.topLeft()); item.setBrush(QBrush(QColor('#f4eaff')))
        pen=QPen(QColor('#9449c9'),2); pen.setStyle(Qt.PenStyle.DashLine); item.setPen(pen)
        item.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        scene.addItem(item)
        pix=QPixmap(str(Path(__file__).with_name('ghost_tux_family.png' if mark['branch'] else 'ghost_tux.png')))
        if not pix.isNull():
            art=QGraphicsPixmapItem(pix.scaled(100,80,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation),item)
            art.setPos(3,4); art.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        action='MOVED' if mark['destination'] is not None else 'DELETED'
        for text,dy in [(action+(' BRANCH' if mark['branch'] else ''),6),(mark['name'],28),(f"Family #{family}" if 'roots' in mark else f"ID {mark['person']}  |  Family #{family}",48)]:
            label=QGraphicsSimpleTextItem(text,item); label.setPos(108,dy); label.setBrush(QBrush(QColor('#64248d')))
            if label.boundingRect().width()>166: label.setScale(166/label.boundingRect().width())
            label.setAcceptedMouseButtons(Qt.MouseButton.NoButton)


def colour_insertions(view,key,people,box_type,link_type):
    state=getattr(view,'repair_mark',None)
    if not state: return
    marks,side=state
    if side!='destination': return
    for item in view.scene.items():
        if isinstance(item,box_type) and getattr(item,'transplanted',False) and item.p not in people:
            item.setBrush(QBrush(QColor('#d9f5d2')))
        elif isinstance(item,link_type) and any(item.key in {(m['destination'], p) for p in m.get('roots', (m['person'],))} for m in marks if m['destination'] is not None) and item.key!=key:
            item.setPen(QPen(QColor('#238b35'),5))
