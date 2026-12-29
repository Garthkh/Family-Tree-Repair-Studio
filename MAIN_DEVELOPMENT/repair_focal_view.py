"""REV011A3Q8A — adapt the accepted Sandbox focal projection to Repair Mode.

Keep native IDs, TreeView's existing connector/repair contracts, search, overview,
transfer workbench and navigator. No Sandbox editing or database writes here.
"""
from copy import deepcopy
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QBrush, QColor, QPen
from PySide6.QtWidgets import QGraphicsSimpleTextItem
from tree_view import TreeView, PersonBox, ParentLink
from focal_tree import FocalTree
from focal_tree_ui import ClickBox
from family_tree_geometry import family_geometry, routing_crossings, crossing_gaps, visible_strokes


from repair_overview_layout import repair_key
from compact_workspace_layout import compact_blocks, replay


class RepairTreeView(TreeView):
    def __init__(self, *args, **kwargs):
        self._projection = None
        self._projection_state = None
        self._focus_anchor = None
        self._classic = False
        self._other_states = []
        self._component_views = {}
        self._transfer_highlight = set()  # display only, never persisted in genealogy
        super().__init__(*args, **kwargs)
        # Q8A: no alternate layout toggle. Keep the inherited depth controls
        # hidden unless an inconsistent generation graph needs diagnostic fallback.
        row = self.above.parentWidget().layout().itemAt(1).layout()
        self._depth_widgets = [row.itemAt(i).widget() for i in range(row.count()) if row.itemAt(i).widget() is not None]
        self._sync_controls()

    def _sync_controls(self):
        for widget in self._depth_widgets:
            widget.setVisible(self._classic)
        for control in (self.above,self.below,self.all_desc):
            control.blockSignals(not self._classic)

    def open_initial_tree(self):
        """Same initial component and focal projection as a fresh Sandbox load.

        Native IDs stay intact. Sandbox numbers its independent copies in the
        input model's order; mirror that ordering when picking the initial focal.
        Never dispatch a nonempty initial load to the legacy all-trees overview.
        """
        self._transfer_highlight.clear()
        self._classic = False
        self._sync_controls()
        self._projection_state = None
        self._other_states = []
        self._component_views = {}
        self._focus_anchor = None
        self._restore_state = None
        self._fit_after_redraw = False
        self.results.clearSelection()
        c = FocalTree(self.model)
        self._projection = c
        if c.focal is None:
            self.focal = None
            self._ws2_overview_active = False
            self._generation += 1
            self._positions = {}
            self._focal_pos = None
            self._pending = False
            self.scene.clear()
            self.heading.setText('Empty database — no profiles')
            self.view.navigator.focal = None
            self.view.navigator.update()
            return
        rank = {p:i for i,p in enumerate(self.model.people)}
        group = min(c.components, key=lambda g:(-len(g), min(rank[p] for p in g)))
        focal = min(group, key=rank.__getitem__)
        if focal != c.focal:
            c.reset(focal)
        # Call the base navigation directly so it does not discard the new
        # controller. Both initial loads and later navigation reach _render.
        super().show_person(focal)

    def fit(self):
        if self._classic or getattr(self, '_ws2_overview_active', False):
            return super().fit()
        if self.scene.items():
            # Match Q7 Sandbox's initial fit margin, not the legacy overview scale.
            bounds = self.scene.itemsBoundingRect().adjusted(-25,-25,25,25)
            self.view.fitInView(bounds, Qt.AspectRatioMode.KeepAspectRatio)
            self.view.pad_bounds()
            self.view.centerOn(bounds.center())
            self.view.navigator.update()

    def show_person(self,p):
        if p not in self.model.people: return
        self._transfer_highlight.clear()
        old=self._projection
        if old is not None and old.focal in old.owner and p not in old.owner[old.focal]:
            self._other_states=[s for s in self._other_states if s[0] not in old.owner[old.focal]]
            self._other_states.append(deepcopy(old.snapshot()))
        self._classic = False
        self._sync_controls()
        self._projection = None
        self._projection_state = None
        self._focus_anchor = None
        super().show_person(p)

    def open_all_trees(self):
        # Q10G: exactly the standard initial presentation, on the live model.
        # Do not reopen a file or touch repair history.
        self.open_initial_tree()

    def show_ws2_overview(self,preserve_view=False):
        # Older callers may still request an overview (e.g. restore/undo).
        if preserve_view and self.focal in self.model.people:
            self._ws2_overview_active=False
            self._projection_state=deepcopy(self._projection.snapshot()) if self._projection is not None else None
            self._projection=None
            self.redraw()
        else:
            self.open_initial_tree()

    def _bind_repair_links(self):
        # Mode changes can replace select_link after cards are drawn.
        for item in self.scene.items():
            if isinstance(item,ParentLink): item.callback=lambda key:self.select_link(key)

    def refresh_model(self):
        self._projection = None
        self._projection_state = None
        if self.focal not in self.model.people:
            self.refresh()
            self.open_initial_tree()
        else:
            super().refresh_model()

    def capture_view(self):
        state = super().capture_view()
        state['classic'] = self._classic
        state['other_projections'] = deepcopy(self._other_states)
        c = self._projection
        if not self._classic and c is not None and c.focal == self.focal and not state['overview']:
            state['projection'] = deepcopy(c.snapshot())
        return state

    def restore_view(self,state):
        # TreeView.restore_view can emit synchronous redraws when a spin box
        # changes. Set the legacy values silently before calling it so the
        # restored projection and viewport are always consumed together.
        self._transfer_highlight.clear()
        self._pending = False
        self._reset_zoom = False
        self._classic = False
        self._sync_controls()
        self._projection = None
        self._projection_state = deepcopy(state.get('projection'))
        self._other_states = deepcopy(state.get('other_projections', []))
        self._component_views = {}
        self._focus_anchor = None
        for control,key,setter in ((self.above,'above','setValue'),(self.below,'below','setValue'),(self.all_desc,'all_desc','setChecked')):
            blocked=control.blockSignals(True)
            try: getattr(control,setter)(state[key])
            finally: control.blockSignals(blocked)
        super().restore_view(state)
        if self.focal is None and self.model.people:
            self.open_initial_tree()

    def finish_transfer_redraw(self):
        # WS1 normally queues a redraw; a copy/undo must finish against the
        # current model even when the WS1 panel is hidden in Sandbox Mode.
        if self._pending:
            self._render()

    def clear_transfer_highlight(self):
        self._transfer_highlight.clear()

    def highlight_selection(self,key,people):
        if key is not None or people:
            self._transfer_highlight.clear()
        super().highlight_selection(key, set(people) | self._transfer_highlight)

    def refresh_after_floating_copy(self,fallback=None):
        # Preserve the current focal projection and viewport when a copy is
        # added/undone; reproject every component from the current graph.
        self._transfer_highlight.clear()
        self._pending=False
        self._reset_zoom=False
        self.refresh()
        c=self._projection
        self._projection_state=deepcopy(c.snapshot()) if c is not None else None
        self._projection=None
        self._component_views={}
        if self.focal not in self.model.people:
            if fallback in self.model.people:
                self.show_person(fallback)
            else:
                self.open_initial_tree()
            self.finish_transfer_redraw()
            return
        self._focus_anchor=self.focal
        self._ws2_overview_active=False
        self.redraw()
        self.finish_transfer_redraw()

    def reveal_new_transfer(self,focal):
        # Use the same initial focal as the other workspace for this group.
        fresh=FocalTree(self.model)
        group=fresh.owner[focal]
        rank={p:i for i,p in enumerate(self.model.people)}
        self._pending=False
        self.refresh()
        self.show_person(min(group,key=rank.__getitem__))
        self.finish_transfer_redraw()
        self._transfer_highlight=set(group)
        self.selection_state=(None,set())
        self.highlight_selection(*self.selection_state)

    def _controller(self):
        if self._projection is not None and self._projection.focal == self.focal and self._projection.model is self.model:
            return self._projection
        c=FocalTree(self.model)
        c.reset(self.focal)
        state,self._projection_state=self._projection_state,None
        if state is not None and state[0] == self.focal:
            # Replay requests against the current graph, not obsolete visible
            # IDs. Undo recovers the saved projection; repairs retain valid routes.
            replay(c,state)
        # A newly inserted branch must be visible at its destination when the
        # selected destination parent is in this projection.
        for mark in getattr(self,'arrival_marks',()):
            f=mark.get('destination')
            if f not in c.families: continue
            roots=set(mark.get('roots',(mark['person'],)))
            if roots <= c.visible: continue
            for p in c.families[f]:
                if p in c.visible:
                    c.sibling_filters.pop(f,None)
                    if (p,'down') in c.requests:
                        c.visible,c.requests=c._resolve(c.requests)
                    else: c.expand(p,'down')
                    break
        self._projection=c
        return c

    def _toggle_focal(self,p,direction):
        if self._classic or getattr(self,'_ws2_overview_active',False): return
        c=self._component_views.get(p)
        if c is None or p not in c.visible:
            # A copied tree may have become focal while old cards are retained.
            # Refocus explicitly before interpreting an arrow from that old view.
            self.show_person(p)
            return
        arrow=c.sibling_arrow(p) if direction=='siblings' else c.arrow(p,direction)
        if arrow is None: return
        if direction=='siblings':
            if not c.toggle_siblings(p): return
        elif arrow[0]: c.collapse(p,direction)
        elif not c.expand(p,direction): return
        self._other_states=[deepcopy(v.snapshot()) for v in {id(c):c for c in self._component_views.values()}.values() if v is not self._projection]
        self._focus_anchor=p
        self.redraw()

    def _render(self):
        if self._classic:
            super()._render()
            self._bind_repair_links()
            return
        self._pending=False
        if getattr(self,'_ws2_overview_active',False) or self.focal not in self.model.people: return
        c=self._controller()
        # Placement follows the shared model, not the workspace identity.
        blocks,warnings=compact_blocks(c,self._other_states,True)
        self._other_states=[deepcopy(v.snapshot()) for v,_,_,_,_,_ in blocks if v is not c]
        self._component_views={p:v for v,_,_,_,_,_ in blocks for p in v.visible}
        old_center=self.view.mapToScene(self.view.viewport().rect().center())
        anchor=self._focus_anchor
        old_anchor=self._positions.get(anchor)
        self._focus_anchor=None
        state=getattr(self,'_restore_state',None)
        self._restore_state=None
        reset=self._reset_zoom
        self._reset_zoom=False
        self._anchor_path=None
        self._positions={}
        self.scene.clear()
        for controller,subset,boxes,lines,fallback,floating in blocks:
            self._draw_component(controller,subset,boxes,lines,fallback,floating)
        from repair_visualisation import draw_departures
        draw_departures(self.scene,(getattr(self,'departure_marks',()),'source'),[])
        self.scene.setSceneRect(self.scene.itemsBoundingRect().adjusted(-30,-30,30,30))
        self._focal_pos=self._positions[self.focal]
        if reset or state is not None: self.view.resetTransform()
        if state is not None: self.view.scale(state['scale'],state['scale'])
        self.view.pad_bounds()
        if state is not None: center=self._focal_pos+QPointF(*state['offset'])
        elif reset: center=self._focal_pos
        elif old_anchor is not None and anchor in self._positions: center=old_center+self._positions[anchor]-old_anchor
        else: center=old_center
        self.view.centerOn(center)
        if reset and state is None:
            self.fit()
            if len(blocks)==1 and len(self._positions)>30 and self.view.transform().m11()<.48:
                self.view.resetTransform(); self.view.scale(.55,.55)
                self.view.pad_bounds(); self.view.centerOn(self._focal_pos)
        stats=c.stats()
        self.heading.setText(f"{self.model.people[self.focal][0]} — {stats['shown']} shown / {stats['connected']} in tree")
        if len(blocks)>1:
            self.heading.setText(f"All trees — {len(self._positions)} shown / {stats['total']} profiles; {len(blocks)} groups")
        if warnings:
            self.heading.setText(self.heading.text()+' — review ancestry')
        self.heading.setToolTip(f"{stats['total']} total profiles; {stats['components']} connected components; {stats['floaters']} isolated profiles. Hidden relatives remain in the model."+('\n'+'\n'.join(warnings) if warnings else ''))
        self.highlight_selection(*getattr(self,'selection_state',(None,set())))
        self.view.navigator.focal=self._focal_pos
        self.view.navigator.reposition()
        if getattr(self,'_fit_after_redraw',False):
            self._fit_after_redraw=False; self.fit()

    def _draw_component(self,c,subset,boxes,lines,fallback,floating):
        positions={p:(x,y) for p,x,y,_ in boxes}
        # Reuse Q7 crossing-gap geometry and the same deterministic colour
        # scheme, but retain ParentLink's native repair selection contract.
        if fallback is not None:
            pen=QPen(QColor('#34495e'),2)
            for x,y,u,v,key in fallback:
                if key is None:
                    self.scene.addLine(x,y,u,v,pen).setZValue(-1)
                else:
                    self.scene.addItem(ParentLink(x,y,u,v,pen,key,lambda key:self.select_link(key)))
        crossings=routing_crossings(lines)
        gaps=crossing_gaps(lines,crossings)
        conflicts={}
        for p in sorted(subset.people):
            fs=[f for f in c.down_families[p] if f in subset.families and len(c.families[f])==2]
            for f in fs:
                if len(fs)>1: conflicts.setdefault(f,set()).update(q for q in fs if q!=f)
        for i,j,_,_ in crossings:
            f,g=lines[i][-1],lines[j][-1]
            conflicts.setdefault(f,set()).add(g); conflicts.setdefault(g,set()).add(f)
        palette=('#245b86','#a45b12','#36424b','#007d83','#734d94','#a12e46','#386423')
        colours={}
        for f in sorted(conflicts,key=lambda f:(-len(conflicts[f]),f)):
            used={colours[q] for q in conflicts[f] if q in colours}
            colours[f]=next((colour for colour in palette if colour not in used),palette[len(colours)%len(palette)])
        for i,segment in enumerate(lines):
            x,y,u,v,tags,f=segment
            key=repair_key(segment,positions)
            colour=colours.get(f,'#795329' if tags and tags[0][2]=='spouse' else '#245b86')
            pen=QPen(QColor(colour),2); pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            for a,b,d,e in visible_strokes(segment,gaps.get(i,())):
                if key is None:
                    self.scene.addLine(a,b,d,e,pen).setZValue(-1)
                else:
                    item=ParentLink(a,b,d,e,pen,key,lambda key:self.select_link(key))
                    self.scene.addItem(item)
                    if key[1] is None:
                        if tags and tags[0][2]=='siblings':
                            item.setToolTip(f'Detached sibling group — family #{f}: select ALL siblings and their descending branches')
                        else:
                            item.setToolTip(f'Family #{f}: select ALL children and descending branches, including hidden children')
        transplanted=set().union(*(set(m['members']) for m in getattr(self,'arrival_marks',()) if m.get('destination') is not None))
        for p,x,y,_ in boxes:
            card=PersonBox(x,y,p,self.model,self.show_person,p==self.focal)
            card.setData(0,p); card.transplanted=p in transplanted
            if floating:
                # A copied component is an ordinary connected tree. Keep its
                # provenance tooltip, but not a persistent special pen/brush.
                card.setToolTip(card.toolTip()+'\nFloating Sandbox transfer — not attached to this family.')
            self.scene.addItem(card)
            self._positions[p]=QPointF(x+95,y+32)
            for direction,dy,symbol in [('up',-22,'▲'),('down',64,'▼'),('siblings',-22,'◀▶')]:
                if p not in c.visible: continue
                arrow=c.sibling_arrow(p) if direction=='siblings' else c.arrow(p,direction)
                if arrow is None: continue
                expanded,hidden=arrow
                caption=('−' if expanded else '+')+' '+symbol
                if hidden and not expanded: caption+='  '+str(hidden)
                label=QGraphicsSimpleTextItem(caption)
                width=max(46,label.boundingRect().width()+12)
                button=ClickBox((0,0,width,22),lambda p=p,d=direction:self._toggle_focal(p,d))
                button.setParentItem(card); button.setPos(0 if direction=='siblings' else 190-width,dy)
                button.setZValue(2); button.setBrush(QBrush(QColor('#e7dfc8' if expanded else '#dceaf5')))
                button.setPen(QPen(QColor('#245b86'),1)); label.setParentItem(button); label.setPos(6,1)
                label.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                button.setToolTip(('Collapse' if expanded else 'Expand')+' '+direction+' — display only')
