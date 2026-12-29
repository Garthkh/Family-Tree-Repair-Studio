from copy import deepcopy
from pathlib import Path
from datetime import date
import re
from sandbox_layout import component, arrange, families, pack_components
from PySide6.QtCore import Qt, QRectF, Signal, QTimer
from PySide6.QtGui import QColor,QBrush,QPen,QPixmap,QPainterPathStroker,QPainter,QShortcut,QKeySequence
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QGraphicsScene,QGraphicsView,QGraphicsRectItem,QGraphicsLineItem,QGraphicsSimpleTextItem,QGraphicsItem,QInputDialog,QMessageBox,QDialog,QFormLayout,QLineEdit,QDialogButtonBox,QFileDialog,QComboBox,QStackedWidget)
from tree_model import TreeModel
from safety_information import colour_button
from responsive_layout import ActivePageStack, compact_screen, compact_layout, compact_button

FIELDS=('Name','Sex','Birth Date','Birth Place','Baptism Date','Baptism Place','Death Date','Death Place','Burial Date','Burial Place')
from genealogy_dates import normal_date

class Card(QGraphicsRectItem):
    def __init__(self,board,p,record):
        super().__init__(0,0,190,76); self.board=board; self.p=p
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setBrush(QBrush(QColor('#fff9e9'))); self.setPen(QPen(QColor('#70552b'),2))
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable|QGraphicsItem.GraphicsItemFlag.ItemIsSelectable|QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        text=QGraphicsSimpleTextItem(record['Name'][:29]+'\n'+record.get('Birth Date','')[:22]+' — '+record.get('Death Date','')[:22],self); text.setPos(8,8)
        self.setToolTip('\n'.join(k+': '+v for k,v in record.items() if v))
    def paint(self,painter,option,widget=None):
        if self.p in self.board.branch_people or (self.p in self.board.highlighted_tree and (self.board.highlight_group is None or getattr(self,"drawing_group",None)==self.board.highlight_group)):
            painter.setBrush(QBrush(QColor('#ffe08a')))
            painter.setPen(QPen(QColor('#182e48'),6))
            painter.drawRect(self.rect())
        else:
            super().paint(painter,option,widget)
    def mousePressEvent(self,event):
        self.board.drag_before=None if self.board.pending_move else self.board.snapshot(); self.press_point=event.scenePos(); self.press_position=self.pos()
        if self.board.pending_move:
            self.board.scene.clearSelection(); self.setSelected(True); event.accept(); return
        super().mousePressEvent(event)
    def mouseMoveEvent(self,event):
        if not self.board.pending_move: self.setPos(self.press_position+event.scenePos()-self.press_point)
        event.accept()
    def mouseReleaseEvent(self,event):
        if self.board.pending_move:
            event.accept(); return
        super().mouseReleaseEvent(event)
        before=self.board.drag_before; self.board.drag_before=None
        if before and before[2]!=self.board.positions(): self.board.remember(before)
        self.board.view.expand_bounds()
    def itemChange(self,change,value):
        if change==QGraphicsItem.GraphicsItemChange.ItemPositionChange and not self.board.rendering and not self.board.moving and self.p in self.board.cards:
            self.board.moving=True
            try:
                delta=value-self.pos()
                if delta.isNull(): return super().itemChange(change,value)
                ids=self.board.movement_component(self.p)
                for card in self.board.appearances:
                    if card is not self and card.p in ids:
                        card.moveBy(delta.x(),delta.y())
            finally: self.board.moving=False
        if change==QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged and not self.board.moving and not self.board.rendering: self.board.lines()
        return super().itemChange(change,value)
class Connector(QGraphicsLineItem):
    def __init__(self,x,y,u,v,colour,links,board):
        super().__init__(x,y,u,v); self.links=frozenset(links); self.colour=colour; self.board=board
        self.setPen(QPen(QColor(colour),2)); self.setZValue(-1)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('Select relationship or branch, then choose an operation')
    def boundingRect(self):
        return super().boundingRect().adjusted(-12,-12,12,12)
    def shape(self):
        stroker=QPainterPathStroker(); stroker.setWidth(12)
        return stroker.createStroke(super().shape()) | super().shape()
    def paint(self,painter,option,widget=None):
        highlight=(self.board.highlight_group is None or getattr(self,"drawing_group",None)==self.board.highlight_group) and bool(self.links) and all(a in self.board.highlighted_tree and b in self.board.highlighted_tree for a,b,k in self.links)
        highlight = highlight or bool(self.links) and all((a,b,k) in self.board.branch_cuts or (a in self.board.branch_people and b in self.board.branch_people) for a,b,k in self.links)
        painter.setPen(QPen(QColor('#182e48' if highlight else '#b12672' if self.isSelected() else self.colour),7 if highlight else 5 if self.isSelected() else 2))
        painter.drawLine(self.line())

class SandboxView(QGraphicsView):
    def __init__(self,scene):
        super().__init__(scene)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self._pan = None
        self._rubber = False
        self._card_drag = None
        self.beach = QPixmap()
        self.relaxed = False
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)

    def drawBackground(self,painter,rect):
        super().drawBackground(painter,rect)
        if self.relaxed and not self.beach.isNull():
            painter.save()
            painter.resetTransform()
            viewport=QRectF(self.viewport().rect())
            scale=max(viewport.width()/self.beach.width(),viewport.height()/self.beach.height())
            w,h=self.beach.width()*scale,self.beach.height()*scale
            target=QRectF((viewport.width()-w)/2,(viewport.height()-h)/2,w,h)
            painter.setOpacity(1.0)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.drawPixmap(target,self.beach,QRectF(self.beach.rect()))
            painter.restore()

    def expand_bounds(self):
        scale=max(self.transform().m11(),0.001)
        x=self.viewport().width()/scale; y=self.viewport().height()/scale
        bounds=self.scene().itemsBoundingRect().united(self.mapToScene(self.viewport().rect()).boundingRect())
        center=self.mapToScene(self.viewport().rect().center())
        self.scene().setSceneRect(self.scene().sceneRect().united(bounds.adjusted(-x,-y,x,y)))
        self.centerOn(center)

    def wheelEvent(self,event):
        steps=event.angleDelta().y()/120
        if steps:
            current=self.transform().m11()
            target=max(0.03,min(5.0,current*1.2**steps))
            self.scale(target/current,target/current)
            self.expand_bounds()
            event.accept()
        else:
            super().wheelEvent(event)

    def mousePressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:
            item=self.itemAt(event.position().toPoint())
            while item is not None and not isinstance(item,(Card,Connector)):
                item=item.parentItem()
            # REV011A3K: route profile drags explicitly, including clicks on text.
            # Ctrl selection and pending branch moves retain their existing handlers.
            if isinstance(item,Card) and not item.board.pending_move and not (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
                board=item.board
                board.scene.clearSelection(); item.setSelected(True)
                self._card_drag=(item,self.mapToScene(event.position().toPoint()),item.pos(),board.snapshot())
                event.accept(); return
            if item is None:
                if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                    self._rubber=True
                    self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
                else:
                    self._pan=event.position().toPoint()
                    self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self,event):
        if self._card_drag is not None:
            card,start,origin,before=self._card_drag
            card.setPos(origin+self.mapToScene(event.position().toPoint())-start)
            event.accept(); return
        if self._pan is not None:
            point=event.position().toPoint()
            delta=point-self._pan
            self._pan=point
            self.expand_bounds()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value()-delta.y())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton and self._card_drag is not None:
            card,start,origin,before=self._card_drag; self._card_drag=None
            board=card.board
            if before[2]!=board.positions(): board.remember(before)
            self.expand_bounds(); event.accept(); return
        if event.button()==Qt.MouseButton.LeftButton and self._pan is not None:
            self._pan=None
            self.viewport().unsetCursor()
            event.accept()
            return
        super().mouseReleaseEvent(event)
        if event.button()==Qt.MouseButton.LeftButton and self._rubber:
            self._rubber=False
            self.setDragMode(QGraphicsView.DragMode.NoDrag)

class SandboxBoard(QWidget):
    focused_changed = Signal(bool)
    def __init__(self,parent=None):
        super().__init__(parent); self.records={}; self.links=set(); self.cards={}; self.edges=[]; self.history=[]; self.redo_history=[]; self.drag_before=None; self.rendering=False; self.moving=False
        self._focus_active=False; self._focus_source=None; self._deferred_database=None; self._edit_buttons=[]; self._edit_rows=[]
        self._compact_chrome = compact_screen(self)
        self.setStyleSheet('SandboxBoard {background:#f7ebd0;}'); layout=QVBoxLayout(self); self.heading=QLabel('SANDBOX | Empty drawing board'); self.heading.setStyleSheet('background:#65451d;color:white;font-weight:bold;padding:%dpx' % (3 if self._compact_chrome else 8)); layout.addWidget(self.heading)
        if self._compact_chrome: compact_layout(layout, 3, 3)
        banner=QHBoxLayout(); self.mascot=QLabel(); self._mascot_pixmap=QPixmap(str(Path(__file__).with_name('ArchiTUX.png'))); self._resize_mascot(40 if self._compact_chrome else 75); banner.addWidget(self.mascot); self.banner_title=QLabel('The ArchiTUX’s Sandbox — Proudly developed on Linux'); self.banner_title.setWordWrap(True); banner.addWidget(self.banner_title,1)
        self.layout_choice=QComboBox(); self.layout_choice.addItems(['Our Layout','Graphviz']); self.layout_choice.setToolTip('Choose layout; existing imported trees can be rearranged with confirmation.'); banner.addWidget(self.layout_choice); self.layout_choice.currentTextChanged.connect(self.change_layout)
        self.appearance=QPushButton('Relax'); self.appearance.setCheckable(True); self.appearance.toggled.connect(self.toggle_appearance); banner.addWidget(self.appearance)
        colour_button(self.appearance, 'blue')
        self.focus_toggle=QPushButton('Focused view'); self.focus_toggle.setEnabled(False); self.focus_toggle.clicked.connect(self.toggle_focal_view); banner.addWidget(self.focus_toggle)
        self.scene=QGraphicsScene(self); self.view=SandboxView(self.scene); self.view.setBackgroundBrush(QBrush(QColor('#f7ebd0')))
        from focal_tree_ui import FocalPanel
        self.focus_panel=FocalPanel(self)
        self.focus_toolbar=self.focus_panel.build_toolbar(self.open_db)
        banner.addWidget(self.focus_toolbar); self.focus_toolbar.hide()
        self.clear_sandbox_button = QPushButton("Clear Sandbox")
        colour_button(self.clear_sandbox_button, "red")
        self.clear_sandbox_button.setToolTip("Clear every Sandbox tree and floating profile; confirmation and Sandbox Undo. WS1 and WS2 are unaffected.")
        self.clear_sandbox_button.setEnabled(False)
        self.clear_sandbox_button.clicked.connect(self.clear_sandbox)
        banner.addWidget(self.clear_sandbox_button)
        if self._compact_chrome:
            banner.setSpacing(3)
            compact_button(self.appearance)
            compact_button(self.clear_sandbox_button)
            for button in self.focus_toolbar.findChildren(QPushButton): compact_button(button)
        layout.addLayout(banner)
        self.view_stack=ActivePageStack() if self._compact_chrome else QStackedWidget(); self.view_stack.addWidget(self.view); self.view_stack.addWidget(self.focus_panel); layout.addWidget(self.view_stack,1)
        self.info=QLabel('Mouse wheel: zoom. Drag background: pan. Ctrl-click or Ctrl-drag background: select multiple profiles. Drag a profile: move its connected tree. Select a child or main parental connector, then choose Detach, Delete branch or Move branch.'); self.info.setWordWrap(True); self._full_info=self.info.text(); layout.addWidget(self.info)
        if self._compact_chrome:
            self.info.setToolTip(self._full_info)
            self.info.setText("Wheel: zoom. Drag background: pan. Ctrl-click/drag: select. Drag profile: move tree. Select connector for branch actions.")
        for actions in [[('Create profiles',self.create),('Edit',self.edit),('Delete',self.delete),('Attach',self.attach),('Detach',self.detach),('Delete branch',self.delete_branch),('Move branch',self.move_branch),('↶',self.undo),('↷',self.redo)], [('Complete move',self.complete_move),('Cancel move',self.cancel_move),('Zoom +',lambda:self.view.scale(1.2,1.2)),('Zoom −',lambda:self.view.scale(1/1.2,1/1.2)),('Fit all',self.fit)]]:
            row_widget=QWidget(self); row=QHBoxLayout(row_widget); row.setContentsMargins(0,0,0,0)
            if self._compact_chrome: row.setSpacing(3)
            layout.addWidget(row_widget); self._edit_rows.append(row_widget)
            for label,fn in actions:
                b=QPushButton(label); b.setMinimumHeight(30 if self._compact_chrome else 36); b.clicked.connect(fn); row.addWidget(b); self._edit_buttons.append(b)
                colour_button(b, 'amber' if label in ('↶','↷') else 'red' if label.startswith('Delete') else 'green' if label in ('Create profiles','Attach','Move branch','Complete move') else 'blue')
                if self._compact_chrome: compact_button(b)
                if label in ('↶','↷'):
                    b.setFixedWidth(40 if self._compact_chrome else 44); font=b.font(); font.setPixelSize(24); font.setBold(True); b.setFont(font)
                    if label=='↶': self.undo_button=b
                    else: self.redo_button=b
        self.undo_shortcut=QShortcut(QKeySequence('Ctrl+Z'),self); self.undo_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut); self.undo_shortcut.activated.connect(self.undo)
        self.redo_shortcut=QShortcut(QKeySequence('Ctrl+Shift+Z'),self); self.redo_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut); self.redo_shortcut.activated.connect(self.redo)
        self.common_blocks=[]; self.appearances=[]; self.highlighted_tree=set(); self.highlight_group=None; self._selecting_tree=False
        self.branch_people=set(); self.branch_cuts=set(); self.pending_move=None
        self.scene.selectionChanged.connect(self.clear_tree_highlight)
        self.scene.selectionChanged.connect(self.preview_branch)
        self.update_history()
        self.layout_choice.hide(); self.focus_toggle.hide()
    def _resize_mascot(self, size):
        self.mascot.setPixmap(self._mascot_pixmap.scaled(size,size,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))

    def _focused_chrome(self, focused):
        # REV011A3P1: hide whole rows, not merely disable buttons. All existing
        # editing widgets and callbacks remain alive and return unchanged.
        self.focus_toggle.hide()
        self.layout_choice.setEnabled(not focused)
        self.layout_choice.hide()
        self.banner_title.setVisible(not focused)
        self.focus_toolbar.setVisible(focused)
        self._resize_mascot(40 if focused or self._compact_chrome else 75)
        self.info.setVisible(not focused)
        for row in self._edit_rows: row.setVisible(not focused)
        for b in self._edit_buttons: b.setEnabled(not focused)
        self.undo_shortcut.setEnabled(True)
        self.redo_shortcut.setEnabled(True)
        self.focused_changed.emit(focused)
        if self.layout(): self.layout().activate()

    def toggle_appearance(self,relaxed):
        self.view.relaxed=relaxed
        if relaxed:
            self.view.beach=QPixmap(str(Path(__file__).with_name('SandBoxBeach.png')))
        self.appearance.setText('Formal' if relaxed else 'Relax')
        self.view.viewport().update()
        self.focus_panel.view.relaxed=relaxed; self.focus_panel.view.beach=self.view.beach; self.focus_panel.view.viewport().update()

    def change_layout(self,engine):
        if self._focus_active: return
        if not self.records: return
        if not self.common_blocks or any('source_families' not in b for b in self.common_blocks):
            self.warn('Layout selection applies to the next database import. Existing edited or research trees are preserved.'); return
        if QMessageBox.question(self,'Rearrange imported trees','Recalculate imported tree positions? Undo restores the previous arrangement.')!=QMessageBox.StandardButton.Yes: return
        from types import SimpleNamespace
        from common_tree_layout import connected_overview_geometry
        new=[]; pos=self.positions(); base=0
        try:
            for block in self.common_blocks:
                ids=set(block['positions']); fam,kids=block['source_families']
                model=SimpleNamespace(people={p:None for p in ids},families=fam,children=kids)
                boxes,lines,groups=connected_overview_geometry(model,editable=True,include_groups=True,engine=engine)
                def orient(l):
                    a,b,k=l
                    return (b,a,k) if k=='spouse' and l not in self.links else l
                geom={p:(x,y+base) for p,x,y,r in boxes}
                new.append(dict(block,positions=geom,boxes=[(p,x,y+base,r) for p,x,y,r in boxes],lines=[(x,y+base,u,v+base,[orient(l) for l in ls]) for x,y,u,v,ls in lines],groups=groups))
                pos.update(geom); base=max(y for x,y in geom.values())+240
        except Exception as exc:
            self.warn('Layout failed: '+str(exc)); return
        self.remember(); self.common_blocks=new; self.render(pos); self.fit()

    def movement_component(self,seed):
        # Sandbox only: current genealogical connectivity, never import/drawing groups.
        adjacency={}
        for a,b,k in self.links:
            adjacency.setdefault(a,set()).add(b)
            adjacency.setdefault(b,set()).add(a)
        seen={seed}; todo=[seed]
        while todo:
            for p in adjacency.get(todo.pop(),()):
                if p not in seen: seen.add(p); todo.append(p)
        return seen
    def positions(self): return {p:(c.x(),c.y()) for p,c in self.cards.items()}
    def snapshot(self): return deepcopy((self.records,self.links,self.positions(),self.common_blocks,self.view.transform(),self.view.mapToScene(self.view.viewport().rect().center())))
    def update_history(self):
        self.undo_button.setEnabled(bool(self.history)); self.redo_button.setEnabled(bool(self.redo_history))
        if self._focus_source:
            self.focus_toggle.setEnabled(set(self._focus_source[1].values()) <= self.records.keys())
        self.undo_button.setToolTip('Undo last amendment (Ctrl+Z)'); self.redo_button.setToolTip('Redo last undone amendment (Ctrl+Shift+Z)')
    def remember(self,state=None):
        self.pending_move=None
        self.branch_people.clear(); self.branch_cuts.clear(); self.scene.update()
        self.history.append(state if state is not None else self.snapshot()); self.history=self.history[-30:]; self.redo_history.clear(); self.update_history()
    def selected(self):
        if self._focus_active: return []  # Legacy transfer path is locked until Q2.
        return sorted({c.p for c in self.scene.selectedItems() if isinstance(c,Card)})
    def clear_tree_highlight(self):
        if self._selecting_tree or not self.highlighted_tree: return
        self.highlighted_tree.clear()
        self.scene.update()
    def little_tree_scope(self):
        if self._focus_active: raise ValueError('Tree selection and transfer in the new layout are deferred to Q2.')
        cards=[c for c in self.scene.selectedItems() if isinstance(c,Card)]
        if not cards: raise ValueError("Select one profile in the little tree first.")
        ids=component(cards[0].p,self.links) & self.records.keys()
        if any(c.p not in ids for c in cards): raise ValueError("Select just one connected tree.")
        return ids,None
    def highlight_tree(self,ids,group=None):
        # Selection is not a relationship amendment or transfer validation.
        self._selecting_tree=True
        try:
            self.scene.clearSelection()
            self.highlighted_tree=set(ids); self.highlight_group=group
            for card in self.appearances:
                card.setSelected(card.p in ids and (group is None or getattr(card,"drawing_group",None)==group))
        finally:
            self._selecting_tree=False
        self.scene.update()
    def refresh_imported_blocks(self, positions):
        # REV011A3E: retain untouched drawing groups; rebuild only changed connected components.
        from common_tree_layout import connected_overview_geometry as overview_geometry
        from types import SimpleNamespace
        old = self.common_blocks
        if not old: return
        imported = set().union(*(set(b['positions']) for b in old))
        dirty = set()
        for b in old:
            ids=set(b['positions'])
            dirty.update(p for l in b['links'] ^ {l for l in self.links if set(l[:2]) & ids} for p in l[:2])
            dirty.update(ids-self.records.keys())
        if not dirty: return
        affected=set(dirty)
        for p in list(dirty):
            if p in self.records: affected.update(component(p,self.links))
        # Include every old drawing group touching the changed component, including repeated cards.
        changed=True
        while changed:
            before=len(affected)
            for b in old:
                if set(b['positions']) & affected: affected.update(b['positions'])
            for p in list(affected & self.records.keys()): affected.update(component(p,self.links))
            changed=len(affected)!=before
        kept=[b for b in old if not set(b['positions']) & affected]
        remaining=affected & self.records.keys()
        occupied=[(x,y) for p,(x,y) in positions.items() if p not in affected]
        base=max((y for x,y in occupied),default=-220)+220
        while remaining:
            seed=min(remaining); ids=component(seed,self.links)&self.records.keys(); remaining-=ids
            ls={l for l in self.links if set(l[:2]) <= ids}
            # Reconstruct display families from the Sandbox's existing relationship representation.
            pairs={}; kids={}; parentsets={}
            for a,b,k in ls:
                if k=='parent': parentsets.setdefault(b,set()).add(a)
            for child,ps in sorted(parentsets.items()):
                if len(ps)>2:
                    # Preserve existing parental groups from the original drawing.
                    groups=set()
                    for block in old:
                        for x,y,u,v,tags in block['lines']:
                            if x!=u or y==v: continue
                            if tags and all(k=='parent' and b==child for a,b,k in tags):
                                group=frozenset(a for a,b,k in tags)
                                if group and len(group)<=2 and group<=ps: groups.add(group)
                    groups={g for g in groups if not any(g<h for h in groups)}
                    previous={a for block in old for a,b,k in block['links'] if b==child and k=='parent'}
                    if previous!=ps or set().union(*groups)!=ps:
                        raise ValueError('Multiple parental families for '+self.records[child]['Name']+' require explicit review before layout amendment.')
                    for group in sorted(tuple(sorted(g)) for g in groups): kids.setdefault(group,[]).append(child)
                else:
                    pair=tuple(sorted(ps)); kids.setdefault(pair,[]).append(child)
            for a,b,k in ls:
                if k=='spouse': kids.setdefault(tuple(sorted((a,b))),[])
            fam={i:tuple((list(pair)+[None,None])[:2]) for i,pair in enumerate(kids,1)}
            children={i:kids[pair] for i,pair in enumerate(kids,1)}
            model=SimpleNamespace(people={p:None for p in ids},families=fam,children=children)
            boxes,lines,groups=overview_geometry(model,editable=True,include_groups=True)
            def orient(l):
                a,b,k=l
                return (b,a,k) if k=='spouse' and l not in ls else l
            geom={}
            for p,x,y,rep in boxes: geom.setdefault(p,(x,y+base))
            kept.append(dict(groups=groups,positions=geom,boxes=[(p,x,y+base,rep) for p,x,y,rep in boxes],lines=[(x,y+base,u,v+base,[orient(l) for l in links]) for x,y,u,v,links in lines],links=ls))
            positions.update(geom); base=max(y for x,y in geom.values())+240
        self.common_blocks=kept

    def render(self,positions):
        center=self.view.mapToScene(self.view.viewport().rect().center())
        try: self.refresh_imported_blocks(positions)
        except ValueError as exc:
            if not self.history: raise
            self.records,self.links,positions,self.common_blocks,transform,center=self.history.pop()
            self.update_history(); self.warn(str(exc)+' No amendment retained.')
        self.highlighted_tree.clear(); self.branch_people.clear(); self.branch_cuts.clear()
        self.rendering=True; self.edges=[]; self.cards={}; self.appearances=[]; self.scene.clear()
        covered=set()
        for block in self.common_blocks:
            ids=set(block['positions'])
            if not ids <= self.records.keys() or {l for l in self.links if set(l[:2]) & ids} != block['links']:
                continue
            covered.update(ids)
            for index,(p,x,y,repeated) in enumerate(block['boxes']):
                ox,oy=block['positions'][p]; nx,ny=positions.get(p,(ox,oy))
                c=Card(self,p,self.records[p]); c.setRect(0,0,190,64)
                c.drawing_group=next(((id(block),i) for i,(a,b,_,__) in enumerate(block.get("groups",[])) if a<=index<b),None)
                if repeated: c.setToolTip(c.toolTip()+'\nRepeated appearance of the same profile')
                self.scene.addItem(c); self.appearances.append(c); self.cards.setdefault(p,c); c.setPos(x+nx-ox,y+ny-oy)
        for p,r in self.records.items():
            if p in covered: continue
            c=Card(self,p,r); self.scene.addItem(c); self.cards[p]=c; self.appearances.append(c); c.setPos(*positions.get(p,(0,0)))
        self.rendering=False; self.lines(); self.scene.setSceneRect(self.scene.itemsBoundingRect().adjusted(-250,-250,250,250)); self.heading.setText(f'ARCHITUX’S SANDBOX | {len(self.records)} profiles'); self.view.centerOn(center); self.view.expand_bounds()
        self.clear_sandbox_button.setEnabled(bool(self.records))
    def lines(self):
        if self.rendering:return
        for e in self.edges:self.scene.removeItem(e)
        self.edges=[]
        def line(x,y,u,v,colour,links=(),group=None):
            if links:
                e=Connector(x,y,u,v,colour,links,self); self.scene.addItem(e)
            else:
                e=self.scene.addLine(x,y,u,v,QPen(QColor(colour),2)); e.setZValue(-1)
            e.drawing_group=group
            self.edges.append(e)
        covered=set()
        for block in self.common_blocks:
            ids=set(block['positions'])
            if not ids <= self.records.keys() or {l for l in self.links if set(l[:2]) & ids} != block['links']: continue
            covered.update(ids)
            for index,(x,y,u,v,links) in enumerate(block['lines']):
                if not links: continue
                p=links[0][0]; ox,oy=block['positions'][p]; c=self.cards[p]; dx,dy=c.x()-ox,c.y()-oy
                line(x+dx,y+dy,u+dx,v+dy,'#795329' if links[0][2]=='spouse' else '#245b86',links,next(((id(block),i) for i,(_,__,a,b) in enumerate(block.get('groups',[])) if a<=index<b),None))
        for a,b,k in self.links:
            if a in covered: continue
            if k=='spouse':
                x,y=self.cards[a].sceneBoundingRect().center(),self.cards[b].sceneBoundingRect().center()
                line(x.x(),x.y(),y.x(),y.y(),'#795329',[(a,b,k)])
        for ps,kids in families({l for l in self.links if l[0] not in covered}).items():
            parents=[self.cards[p].sceneBoundingRect() for p in ps]; children=[self.cards[p].sceneBoundingRect() for p in kids]
            x=sum(r.center().x() for r in parents)/len(parents); y=max(r.bottom() for r in parents); mid=(y+min(r.top() for r in children))/2
            colour='#245b86'
            all_links=[(a,p,'parent') for a in ps for p in kids if (a,p,'parent') in self.links]
            if len(parents)==2 and any(k=='spouse' and {a,b}==set(ps) for a,b,k in self.links):
                top=parents[0].center().y(); line(x,top,x,mid,colour,all_links)
            else:
                for r in parents: line(r.center().x(),r.bottom(),r.center().x(),mid,colour,all_links)
                line(min(r.center().x() for r in parents),mid,max(r.center().x() for r in parents),mid,colour,all_links)
            xs=[r.center().x() for r in children]; line(min([x]+xs),mid,max([x]+xs),mid,colour,all_links)
            for p in kids:
                r=self.cards[p].sceneBoundingRect(); line(r.center().x(),mid,r.center().x(),r.top(),colour,[(a,p,'parent') for a in ps if (a,p,'parent') in self.links])
    def fit(self):
        if self.cards:self.view.fitInView(self.scene.itemsBoundingRect().adjusted(-30,-30,30,30),Qt.AspectRatioMode.KeepAspectRatio)
    def form(self,record):
        d=QDialog(self); d.setWindowTitle('Profile details'); f=QFormLayout(d); edits={}
        for k in ('Given names','Family name')+FIELDS[2:]:
            e=QLineEdit(str(record.get(k,''))); f.addRow(k,e); edits[k]=e
            if k.endswith('Date'): e.setPlaceholderText('dd/mm/yyyy, mm/yyyy, yyyy or Abt. yyyy')
        if 'Given names' not in record and 'Family name' not in record:
            edits['Given names'].setText(record.get('Given Names',record.get('Name','')))
            edits['Family name'].setText(record.get('Surname',''))
        sex=QComboBox(); sex.addItems(['Unknown','M','F']); sex.setCurrentText(record.get('Sex','Unknown')); f.addRow('Sex',sex)
        living=QComboBox(); living.addItems(['Unknown','Alive','Dead']); living.setCurrentText(record.get('Status','Unknown')); f.addRow('Status',living)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); f.addRow(buttons); buttons.accepted.connect(d.accept); buttons.rejected.connect(d.reject)
        while d.exec():
            values={k:e.text().strip() for k,e in edits.items()}; name=' '.join(filter(None,[values['Given names'],values['Family name']]))
            try:
                if not name: raise ValueError('Enter at least one name.')
                for k in values:
                    if k.endswith('Date'):
                        try: values[k]=normal_date(values[k])
                        except ValueError:
                            if values[k]!=record.get(k,''): raise
                if living.currentText()=='Alive' and (values['Death Date'] or values['Burial Date']): raise ValueError('A living profile cannot have a death or burial date.')
            except ValueError as exc: self.warn(str(exc)); continue
            result={**record,**values,'Name':name,'Sex':sex.currentText(),'Status':living.currentText()}
            if 'Given Names' in result: result['Given Names']=values['Given names']
            if 'Surname' in result: result['Surname']=values['Family name']
            return result
    def create(self):
        if self._focus_active: return self.focus_panel.create_profile()
        if not self.records:
            record=self.form({})
            if record is None: return
            from types import SimpleNamespace
            self._activate_interactive()
            self.focus_panel.load(SimpleNamespace(people={},families={},children={}),{},self.records)
            return self.focus_panel.create_profile(record)
        r=self.form({});
        if r is None:return
        self.remember(); pos=self.positions(); p=max(self.records,default=0)+1; self.records[p]=r; center=self.view.mapToScene(self.view.viewport().rect().center()); pos[p]=(center.x()-95,center.y()-38); self.render(pos)
    def edit(self):
        if self._focus_active: return self.focus_panel.edit_profile()
        ids=self.selected()
        if len(ids)!=1:return self.warn('Select one profile.')
        p=ids[0]; r=self.form(self.records[p]);
        if r is not None:self.remember(); self.records[p]=r; self.render(self.positions())
    def warn(self,msg): QMessageBox.information(self,'Sandbox',msg)
    def delete(self):
        if self._focus_active: return self.warn('Relationship editing in the new layout is scheduled for Q2.')
        ids=set(self.selected());
        if not ids:return self.warn('Select profiles first.')
        if QMessageBox.question(self,'Delete profiles',f'Delete {len(ids)} selected profiles and their incident relationships? Other profiles remain.')!=QMessageBox.StandardButton.Yes:return
        if not self.topology_notice(): return
        self.remember(); pos=self.positions(); self.links={l for l in self.links if not ids.intersection(l[:2])}; self.records={p:r for p,r in self.records.items() if p not in ids}; self.render(pos)
    def topology_notice(self):
        if not self.common_blocks: return True
        return QMessageBox.question(self,"Layout change","Affected connected families will be redrawn below the existing trees. Unaffected trees retain their layout. Continue?") == QMessageBox.StandardButton.Yes
    def attach(self):
        if self._focus_active: return self.warn('Relationship editing in the new layout is scheduled for Q2.')
        if self.pending_move: return self.complete_move()
        if len(self.selected())==1 or any(isinstance(e,Connector) for e in self.scene.selectedItems()): return self.move_branch()
        ids=self.selected()
        if len(ids)!=2:return self.warn('Select exactly two profiles.')
        a,b=ids; na=self.records[a]['Name']; nb=self.records[b]['Name']; choices=[f'Parent: {na} of {nb}',f'Child: {na} of {nb}','Spouse']; choice,ok=QInputDialog.getItem(self,'Attach','Relationship',choices,0,False)
        if not ok:return
        i=choices.index(choice); a,b=(b,a) if i==1 else (a,b); kind='spouse' if i==2 else 'parent'; link=(a,b,kind)
        if link in self.links or (kind=='spouse' and (b,a,kind) in self.links):return
        if kind=='parent':
            seen=set(); todo=[b]
            while todo:
                p=todo.pop()
                if p==a:return self.warn('That relationship would create an ancestry cycle.')
                if p not in seen:seen.add(p); todo.extend(y for x,y,k in self.links if x==p and k=='parent')
            if sum(y==b and k=='parent' for x,y,k in self.links)>=2:return self.warn('This profile already has two parents. Detach an existing relationship first.')
        pos=self.positions(); proposed=self.links|{link}
        try: new=arrange(component(a,proposed),proposed,a,pos)
        except ValueError as exc: return self.warn(str(exc))
        if not self.topology_notice(): return
        self.remember(); self.links=proposed; pos.update(new); self.render(pos)
    def preview_branch(self):
        if self.rendering or self._selecting_tree or self.pending_move: return
        scope=self.branch_scope(quiet=True)
        self.branch_cuts=set(scope[0]) if scope else set()
        self.branch_people=set(scope[2]) if scope else set()
        self.scene.update()
    def branch_scope(self,quiet=False):
        edges=[e for e in self.scene.selectedItems() if isinstance(e,Connector)]
        if len(edges)!=1 or any(k!='parent' for a,b,k in edges[0].links):
            if not quiet: self.warn('Select one parental connector first.')
            return None
        cuts=set(edges[0].links)&self.links
        roots={b for a,b,k in cuts}; people=set(); todo=list(roots)
        while todo:
            p=todo.pop()
            if p in people: continue
            people.add(p)
            todo.extend(b for a,b,k in self.links if a==p and k=='parent')
        # Include spouses, but do not follow their unrelated descendants.
        descendants=set(people)
        for a,b,k in self.links:
            if k=='spouse':
                if a in descendants: people.add(b)
                if b in descendants: people.add(a)
        if people & {a for a,b,k in cuts}:
            if not quiet: self.warn('Branch overlaps its source parents. Review manually.')
            return None
        external={l for l in self.links-cuts if (l[0] in people)!=(l[1] in people)}
        return cuts,roots,people,external
    def delete_branch(self):
        if self._focus_active: return self.warn('Relationship editing in the new layout is scheduled for Q2.')
        scope=self.branch_scope()
        if not scope:return
        cuts,roots,people,external=scope
        if external:
            return self.warn('External relationships exist. Review or detach them explicitly before deleting this branch. No changes made.')
        names='\n'.join(self.records[p]['Name'] for p in sorted(people))
        if QMessageBox.question(self,'Delete branch',f'Delete {len(people)} profiles?\n'+names)!=QMessageBox.StandardButton.Yes:return
        if not self.topology_notice(): return
        self.remember(); pos=self.positions(); self.links={l for l in self.links if not people.intersection(l[:2])}; self.records={p:r for p,r in self.records.items() if p not in people}; self.render(pos)
    def move_branch(self):
        if self._focus_active: return self.warn('Relationship editing in the new layout is scheduled for Q2.')
        if self.pending_move:
            return self.warn('A move is already prepared. Select the destination and press Complete move, or Cancel move.')
        edges=[e for e in self.scene.selectedItems() if isinstance(e,Connector)]
        if edges:
            scope=self.branch_scope()
        else:
            ids=self.selected()
            if len(ids)!=1: return self.warn('Select one leading profile or one parental connector.')
            root=ids[0]
            if any(b==root and k=='parent' for a,b,k in self.links):
                return self.warn('Select a leading profile without parents, or select its parental connector to move a branch.')
            scope=(set(),{root},component(root,self.links)&self.records.keys(),set())
        if not scope:return
        cuts,roots,people,external=scope
        self.pending_move=scope
        self.branch_cuts=set(cuts); self.branch_people=set(people)
        self.info.setText('Select the destination profile, then press Complete move. Cancel move abandons selection.')
        self.scene.clearSelection(); self.scene.update()
    def cancel_move(self):
        if self._focus_active: return self.warn('Relationship editing in the new layout is scheduled for Q2.')
        self.pending_move=None
        self.scene.clearSelection(); self.branch_people.clear(); self.branch_cuts.clear(); self.scene.update()
        self.info.setText('Select a parental connector to move, delete or detach a branch.')
    def complete_move(self):
        if self._focus_active: return self.warn('Relationship editing in the new layout is scheduled for Q2.')
        scope=getattr(self,'pending_move',None)
        if not scope:return self.warn('Select a leading profile or parental connector and press Move branch first.')
        cuts,roots,people,external=scope
        ids=self.selected()
        if len(ids)!=1 or ids[0] in people:return self.warn('Select one destination profile outside the branch.')
        if not cuts<=self.links or not people<=self.records.keys():return self.cancel_move()
        dest=ids[0]
        partners=sorted({b if a==dest else a for a,b,k in self.links if k=='spouse' and dest in (a,b)})
        parents={dest}
        if partners:
            options=[self.records[p]['Name']+f' (Sandbox ID {p})' for p in partners]
            if len(options)>1:
                choice,ok=QInputDialog.getItem(self,'Destination family','Choose the other parent:',options,0,False)
                if not ok:return
                partner=partners[options.index(choice)]
            else: partner=partners[0]
            if partner in people:return self.warn('Destination family overlaps the moving branch.')
            parents.add(partner)
        proposed=(self.links-cuts)|{(a,p,'parent') for a in parents for p in roots}
        if any(sum(b==p and k=='parent' for a,b,k in proposed)>2 for p in roots):return self.warn('Destination would create more than two parents.')
        pos=self.positions()
        try: new=arrange(component(dest,proposed),proposed,dest,pos)
        except ValueError as exc:return self.warn(str(exc))
        names=" / ".join(self.records[p]["Name"] for p in sorted(parents))
        if QMessageBox.question(self,'Move branch',f'Move {len(roots)} branch roots to {names} as parent(s)? External relationships retained: {len(external)}.')!=QMessageBox.StandardButton.Yes:return
        if not self.topology_notice(): return
        self.remember(); self.links=proposed; pos.update(new); self.render(pos); self.cancel_move()
    def detach(self):
        if self._focus_active: return self.warn('Relationship editing in the new layout is scheduled for Q2.')
        connectors=[e for e in self.scene.selectedItems() if isinstance(e,Connector)]
        if connectors:
            if len(connectors)!=1: return self.warn('Select exactly one relationship connector.')
            links=connectors[0].links & self.links
            if not links:return
            labels=[self.records[a]['Name']+' — '+k+' — '+self.records[b]['Name'] for a,b,k in sorted(links)]
            if QMessageBox.question(self,'Detach relationship','Remove these relationships?\n'+'\n'.join(labels))==QMessageBox.StandardButton.Yes:
                if not self.topology_notice(): return
                self.remember(); self.links.difference_update(links); self.render(self.positions())
            return
        ids=set(self.selected()); links=[l for l in self.links if set(l[:2])==ids]
        if len(ids)!=2 or not links:return self.warn('Select two connected profiles.')
        labels=[self.records[a]['Name']+' — '+k+' — '+self.records[b]['Name'] for a,b,k in links]; choice,ok=QInputDialog.getItem(self,'Detach','Remove relationship',labels,0,False)
        if ok and self.topology_notice():self.remember(); self.links.remove(links[labels.index(choice)]); self.render(self.positions())
    def undo(self):
        if self._focus_active: return self.focus_panel.undo_edit()
        self.pending_move=None
        if not self.history:return self.warn('Nothing to undo.')
        self.redo_history.append(self.snapshot()); self.records,self.links,pos,self.common_blocks,transform,center=self.history.pop(); self.render(pos); self.view.setTransform(transform); self.view.centerOn(center); self.update_history()
    def redo(self):
        if self._focus_active: return self.focus_panel.redo_edit()
        self.pending_move=None
        if not self.redo_history:return
        self.history.append(self.snapshot()); self.records,self.links,pos,self.common_blocks,transform,center=self.redo_history.pop(); self.render(pos); self.view.setTransform(transform); self.view.centerOn(center); self.update_history()
    def clear_sandbox(self):
        """Q7: clear only the active Sandbox, using its existing Undo history."""
        if not self.records:
            return
        if QMessageBox.question(self, 'Clear Sandbox',
                f'Clear all {len(self.records)} Sandbox profiles, including every connected tree and floating profile?\n'
                'WS1, WS2 and original files are unchanged. Sandbox Undo restores the work.',
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        if self._focus_active:
            from types import SimpleNamespace
            panel = self.focus_panel
            panel.commit_relationship(SimpleNamespace(people={}, families={}, children={}))
            if not self.records:
                panel.view.resetTransform()
                panel.scene.setSceneRect(QRectF(-500, -350, 1000, 700))
                panel.expand_bounds(QRectF(0, 0, 0, 0).center())
                panel.view.centerOn(0, 0)
        else:
            self.remember()
            self.records = {}; self.links = set(); self.common_blocks = []
            self.highlighted_tree.clear(); self.highlight_group = None
            self.drag_before = None; self.moving = False
            self.render({})
            self.view.resetTransform()
            self.scene.setSceneRect(QRectF(-500, -350, 1000, 700))
            self.view.centerOn(0, 0); self.view.expand_bounds()
            self.update_history()
        self.clear_sandbox_button.setEnabled(bool(self.records))

    def open_db(self):
        path,_=QFileDialog.getOpenFileName(self,'Open Database or GEDCOM','','Genealogy files (*.rmtree *.fdb *.ged);;RootsMagic (*.rmtree);;Legacy (*.fdb);;GEDCOM (*.ged)')
        if not path:return
        try:
            model=TreeModel(path)
            self.import_model(model,path,database=True)
        except Exception as exc:self.warn(str(exc))
    # REV011A3Q1: database imports use the interactive family-centred display.
    # Old database overview / full-board switch is retired. The legacy research
    # board remains intact until its spreadsheet regression and transfer tests.
    def _activate_interactive(self):
        self._focus_active=True
        self.view_stack.setCurrentWidget(self.focus_panel)
        self._focused_chrome(True)

    def toggle_focal_view(self):
        if self._focus_active: return
        self.warn('Open a database to use the interactive family-centred view.')

    def show_full_board(self):
        self.warn('The old database layout is retired. Q1 editing is available in the interactive view.')
        return False

    # RETIRED database layout helpers: retained temporarily for reference only.
    def database_geometry(self,model):
        raise RuntimeError("Retired database layout; use the interactive family-centred view.")

    def _retired_database_geometry(self,model):
        from common_tree_layout import connected_overview_geometry as overview_geometry
        try:
            boxes,tagged,drawing_groups=overview_geometry(model,editable=True,include_groups=True,engine=self.layout_choice.currentText())
        except (OSError, ValueError, __import__('subprocess').SubprocessError) as exc:
            if self.layout_choice.currentText() != 'Graphviz': raise
            raise ValueError('Graphviz layout failed: '+str(exc)) from exc
        geometry={}
        for p,x,y,repeated in boxes:
            geometry.setdefault(p,(x,y))
        if set(geometry)!=set(model.people):
            raise ValueError("Overview omitted profiles")
        return boxes,tagged,drawing_groups,geometry

    def _retired_finish_database_layout(self,model,mapping,base,pos,result):
        boxes,tagged,drawing_groups,geometry=result
        # Preserve every common-layout appearance and selectable connector.
        # Source IDs map to one editable record, even for repeated cards.
        def mapped_link(link):
            a,b,k=link; a,b=mapping[a],mapping[b]
            if k=='spouse' and (a,b,k) not in self.links: a,b=b,a
            return a,b,k
        ids=set(mapping.values())
        block=dict(
            groups=drawing_groups,
            positions={mapping[p]:(x,y+base) for p,(x,y) in geometry.items()},
            boxes=[(mapping[p],x,y+base,r) for p,x,y,r in boxes],
            lines=[(x,y+base,u,v+base,[mapped_link(l) for l in ls]) for x,y,u,v,ls in tagged],
            links={l for l in self.links if set(l[:2]) & ids})
        new_blocks=[]
        remaining=set(block['positions'])
        while remaining:
            ids=component(min(remaining),self.links)&remaining; remaining-=ids
            sub=dict(positions={p:v for p,v in block['positions'].items() if p in ids},boxes=[],lines=[],groups=[],links={l for l in self.links if set(l[:2]) & ids})
            for a,b,c,d in block['groups']:
                if not any(p in ids for p,x,y,rep in block['boxes'][a:b]): continue
                aa,cc=len(sub['boxes']),len(sub['lines'])
                sub['boxes'].extend(block['boxes'][a:b]); sub['lines'].extend(block['lines'][c:d]); sub['groups'].append((aa,len(sub['boxes']),cc,len(sub['lines'])))
            sub['source_families']=({f:tuple(mapping.get(p) for p in pair) for f,pair in model.families.items() if any(mapping.get(p) in ids for p in pair)}, {f:[mapping[p] for p in kids if p in mapping and mapping[p] in ids] for f,kids in model.children.items()})
            new_blocks.append(sub)
        pos.update({mapping[p]:(x,y+base) for p,(x,y) in geometry.items()})
        self.common_blocks.extend(new_blocks)
        self.render(pos)
        from common_tree_layout import initial_scale
        viewport=self.view.viewport().rect()
        scale=initial_scale(viewport.width(),viewport.height())
        self.view.resetTransform(); self.view.scale(scale,scale)
        bounds=self.scene.itemsBoundingRect()
        if bounds.width()*scale <= viewport.width() and bounds.height()*scale <= viewport.height():
            self.view.centerOn(bounds.center())
        elif geometry:
            x,y=min(geometry.values(),key=lambda xy:(xy[1],abs(xy[0]-bounds.center().x())))
            self.view.centerOn(x+95,y+base+viewport.height()/(4*scale))
        return

    def import_model(self,model,title,database=False):
        if self._focus_active and not database:
            return self.warn('Research import remains on the separate research board in Q1. Reopen from Welcome for that workflow.')
        if not database and len(model.people)>500:return self.warn('This initial drawing board supports up to 500 profiles per import. Select a smaller research group; large database selection will follow.')
        add=False; before=None; previous_records=self.records; previous_links=self.links
        previous_history=list(self.focus_panel.edit_history); previous_redo=list(self.focus_panel.edit_redo)
        if database:
            if not model.people: return self.warn('No profiles in the selected database. Sandbox unchanged.')
            if self.records:
                dialog=QMessageBox(self); dialog.setWindowTitle('Open Database or GEDCOM in ArchiTUX’s Sandbox')
                dialog.setText(f'{len(self.records)} profiles are already in the Sandbox. Clear discards unsaved Sandbox work after successful loading. The Repair Database is not affected.')
                clear=dialog.addButton('Clear Sandbox and Open',QMessageBox.ButtonRole.DestructiveRole)
                add_button=dialog.addButton('Add Database',QMessageBox.ButtonRole.ActionRole)
                dialog.addButton(QMessageBox.StandardButton.Cancel)
                add_button.setEnabled(self._focus_active)
                if not self._focus_active: add_button.setToolTip('Mixing legacy research groups with the new database board is deferred.')
                dialog.exec()
                if dialog.clickedButton() not in (clear,add_button): return
                add=dialog.clickedButton() is add_button
            if self._focus_active and self.focus_panel.controller: before=self.focus_panel.edit_snapshot()
            self.records=deepcopy(self.records) if add else {}
            self.links=set(self.links) if add else set()
            pos={}; base=0
        else:
            if self.records and QMessageBox.question(self,'Add to Sandbox','Add independent copies to existing Sandbox? Repeated imports can create duplicates.')!=QMessageBox.StandardButton.Yes:return
            self.remember(); pos=self.positions(); base=max((y for x,y in pos.values()),default=-140)+140
        start=max(self.records,default=0); mapping={p:start+i for i,p in enumerate(model.people,1)}
        was_interactive=self._focus_active
        try:
            for i,(p,(name,dates)) in enumerate(model.people.items()):
                r=dict(getattr(model,'records',{}).get(p,{})); r['Name']=name; years=dates.split(' – '); r.setdefault('Birth Date',years[0]); r.setdefault('Death Date',years[-1] if len(years)>1 else ''); places=getattr(model,'profile_places',{}).get(p,{}); r.setdefault('Birth Place',places.get('birth','')); r.setdefault('Baptism Place',places.get('bapt','')); r['Imported from']=title
                if 'Given Names' in r or 'Surname' in r:
                    r['Given names']=r.get('Given Names',''); r['Family name']=r.get('Surname','')
                else:
                    # Use known name parts, never guess from the last word alone.
                    for given,surname in getattr(model,'name_parts',{}).get(p,[]):
                        if ' '.join([*given,surname]).strip()==name.casefold().strip():
                            r['Family name']=name[-len(surname):] if surname else ''
                            r['Given names']=name[:-len(surname)].strip() if surname else name
                            break
                for k in FIELDS:
                    if k.endswith('Date') and k in r:
                        try: r[k]=normal_date(r[k])
                        except ValueError: pass  # Preserve unrecognised historical source text verbatim.
                if database: r['Source profile ID']=str(p)
                self.records[mapping[p]]=r; pos[mapping[p]]=((i%5)*235,base+(i//5)*125)
            for f,(a,b) in model.families.items():
                if a in mapping and b in mapping and a!=b:self.links.add((mapping[a],mapping[b],'spouse'))
                for p in model.children.get(f,[]):
                    for parent in (a,b):
                        if parent in mapping and p in mapping and parent!=p:self.links.add((mapping[parent],mapping[p],'parent'))
            if database:
                self._activate_interactive()
                self.focus_panel.load(model,mapping,self.records,add=add)
                if add and before is not None: self.focus_panel.remember_edit(before)
                return
        except Exception:
            if database:
                self.records,self.links=previous_records,previous_links
                if was_interactive and before is not None:
                    self.focus_panel.edit_history=previous_history; self.focus_panel.edit_redo=previous_redo
                    self.focus_panel.restore_edit(before)
                else:
                    self._focus_active=False; self.view_stack.setCurrentWidget(self.view); self._focused_chrome(False)
            raise
        seen=set(); blocks=[]
        for p in mapping.values():
            if p in seen: continue
            group=component(p,self.links); seen.update(group)
            try:
                new=arrange(group,self.links,p,pos)
            except ValueError:
                new={q:((i%5)*250,(i//5)*175) for i,q in enumerate(sorted(group))}
            blocks.append(new)
        pos.update(pack_components(blocks,base))
        self.render(pos); self.fit()
