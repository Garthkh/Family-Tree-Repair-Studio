from PySide6.QtCore import Qt, Signal, QTimer, QPointF
from PySide6.QtGui import QColor, QPen, QBrush, QPainter, QFontMetricsF
from PySide6.QtWidgets import (QSizePolicy,QWidget,QVBoxLayout,QHBoxLayout,QLineEdit,QListWidget,QListWidgetItem,QGraphicsView,QGraphicsScene,QGraphicsRectItem,QGraphicsLineItem,QGraphicsSimpleTextItem,QPushButton,QLabel,QSplitter,QSpinBox,QCheckBox)

from tree_navigator import TreeNavigator

class PersonBox(QGraphicsRectItem):
    def __init__(self, x,y,p,model,callback,selected=False):
        super().__init__(0,0,190,64)
        self.setPos(x,y); self.setBrush(QBrush(QColor('#d8ebff' if selected else '#ffffff'))); self.setPen(QPen(QColor('#45627b'),2))
        self.p=p; self.callback=callback
        name,years=model.people.get(p,(f'Missing person #{p}' if p else 'Unknown parent',''))
        from profile_places import profile_details
        birth,bapt,extra,display_id=profile_details(model,p)
        def town(place): return place.split(',')[0].strip()
        lines=[name, f'{years} · ID {display_id}' if display_id else years]
        if birth and bapt and birth.casefold()==bapt.casefold():
            lines.append('Birth/Bapt: '+town(birth))
        else:
            if birth: lines.append('Birth: '+town(birth))
            if bapt: lines.append('Bapt: '+town(bapt))
        for i,text in enumerate(lines):
            item=QGraphicsSimpleTextItem(text,self)
            font=item.font(); font.setPixelSize(12); item.setFont(font)
            item.setText(QFontMetricsF(font).elidedText(text,Qt.TextElideMode.ElideRight,174))
            item.setBrush(QBrush(QColor('#172b40'))); item.setPos(8,2+i*15)
        self.setToolTip('\n'.join(filter(None,[name,years, f'ID {display_id}' if display_id else '', 'Birth: '+birth if birth else '', 'Baptism: '+bapt if bapt else '',extra])))
        if p in getattr(model,'synthetic',()):
            self.setPen(QPen(QColor('#633080'),2,Qt.PenStyle.DashLine))
    def mouseDoubleClickEvent(self,event):
        if self.p: self.callback(self.p)
        event.accept()

class ParentLink(QGraphicsLineItem):
    def __init__(self,x,y,X,Y,pen,key,callback):
        super().__init__(x,y,X,Y)
        self.setPen(pen); self.key=key; self.callback=callback
        self.setZValue(-1); self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setToolTip(f'Select all children and descendants: family #{key[0]}' if key[1] is None else f'Select parental connection: family #{key[0]}, child ID {key[1]}')
    def boundingRect(self):
        return super().boundingRect().united(self.shape().boundingRect())

    def shape(self):
        from PySide6.QtGui import QPainterPath, QPainterPathStroker
        path=QPainterPath(); path.moveTo(self.line().p1()); path.lineTo(self.line().p2())
        stroker=QPainterPathStroker(); stroker.setWidth(20); stroker.setCapStyle(Qt.PenCapStyle.FlatCap)
        return stroker.createStroke(path)
    def mousePressEvent(self,event):
        event.accept()
        self.callback(self.key)

class BranchControl(QGraphicsRectItem):
    def __init__(self, x, y, path, collapsed, callback):
        super().__init__(0, 0, 28, 26)
        self.setPos(x, y)
        self.setBrush(QBrush(QColor('#ffffff')))
        self.setPen(QPen(QColor('#45627b'), 2))
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('Expand branch' if collapsed else 'Collapse branch')
        text = QGraphicsSimpleTextItem('+' if collapsed else '−', self)
        text.setPos(8, 3)
        text.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
        self.path = path
        self.callback = callback
    def mousePressEvent(self, event):
        event.accept()
    def mouseReleaseEvent(self, event):
        event.accept()
        self.callback(self.path)

class Canvas(QGraphicsView):
    def __init__(self, scene):
        super().__init__(scene)
        self.navigator=TreeNavigator(self)
    def pad_bounds(self):
        bounds=self.scene().sceneRect(); scale=max(self.transform().m11(),0.000001)
        x=self.viewport().width()/scale+40; y=self.viewport().height()/scale+40
        self.setSceneRect(bounds.adjusted(-x,-y,x,y))
    def zoom(self,factor,anchor=None):
        anchor=self.viewport().rect().center() if anchor is None else anchor
        point=self.mapToScene(anchor)
        scale=self.transform().m11()
        if scale*factor>3 or (factor<1 and scale*factor<0.00001):return
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.scale(factor,factor); self.pad_bounds()
        center=self.mapToScene(self.viewport().rect().center())
        self.centerOn(center+point-self.mapToScene(anchor))
        self.navigator.update()
    def wheelEvent(self,event):
        delta=event.angleDelta().y()
        if delta:
            self.zoom(1.15**(delta/120),event.position().toPoint())
        event.accept()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'navigator'): self.navigator.reposition()

class TreeView(QWidget):
    def __init__(self,model,compact=False,select_link=None,background="#e2edf7"):
        super().__init__(); self.select_link=select_link or self.inspect_connection; self.model=model; self.focal=None; self.collapsed=set(); self._pending=False; self._reset_zoom=False; self._generation=0; self._anchor_path=None; self._positions={}; self._focal_pos=None
        layout=QVBoxLayout(self); layout.setContentsMargins(3,3,3,3); layout.setSpacing(3)
        hint=QLabel('Click parental line to select; double-click person to navigate.' if select_link else 'READ ONLY — double-click a person to navigate; drag background to pan.')
        hint.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed)
        layout.addWidget(hint,0)
        split=QSplitter(); layout.addWidget(split,1)
        left=QWidget(); l=QVBoxLayout(left); self.given=QLineEdit(); self.given.setPlaceholderText("Given name(s)"); l.addWidget(QLabel("Given name(s)")); l.addWidget(self.given); self.surname=QLineEdit(); self.surname.setPlaceholderText("Surname"); l.addWidget(QLabel("Surname")); l.addWidget(self.surname); self.results=QListWidget(); l.addWidget(self.results,1); left.setMinimumWidth(150 if compact else 250); split.addWidget(left)
        right=QWidget(); r=QVBoxLayout(right); r.setContentsMargins(2,2,2,2); r.setSpacing(3); self.heading=QLabel('Select a person'); self.heading.setSizePolicy(QSizePolicy.Policy.Preferred,QSizePolicy.Policy.Fixed); r.addWidget(self.heading,0); self.scene=QGraphicsScene(self); self.view=Canvas(self.scene); self.view.setBackgroundBrush(QBrush(QColor(background))); self.view.setRenderHint(QPainter.RenderHint.Antialiasing); self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag); r.addWidget(self.view,1); split.addWidget(right); split.setStretchFactor(0,0); split.setStretchFactor(1,1); split.setSizes([170,600] if compact else [300,1100]); split.setChildrenCollapsible(False)
        controls=QHBoxLayout(); r.insertLayout(1,controls)
        controls.addWidget(QLabel('Above:')); self.above=QSpinBox(); self.above.setRange(0,20); self.above.setValue(1); controls.addWidget(self.above)
        controls.addWidget(QLabel('Below:')); self.below=QSpinBox(); self.below.setRange(0,50); self.below.setValue(2); controls.addWidget(self.below)
        self.all_desc=QCheckBox('All descendants'); controls.addWidget(self.all_desc); controls.addStretch()
        self.above.valueChanged.connect(self.redraw); self.below.valueChanged.connect(self.redraw); self.all_desc.toggled.connect(self.redraw)
        buttons=QHBoxLayout(); buttons.setSpacing(3); r.addLayout(buttons); buttons.addStretch()
        for label,fn in [('Zoom +',lambda:self.view.zoom(1.15)),('Zoom −',lambda:self.view.zoom(1/1.15)),('Fit tree',self.fit),('Return to focal',self.return_focal)]:
            b=QPushButton(label); b.setMinimumHeight(26); b.setMaximumWidth(140); b.clicked.connect(fn); buttons.addWidget(b)
        buttons.addStretch()
        self.given.textChanged.connect(self.refresh); self.surname.textChanged.connect(self.refresh); self.results.itemClicked.connect(lambda item:self.show_person(item.data(Qt.ItemDataRole.UserRole))); self.refresh()
    # REV010C1 — INDEPENDENT WS2 ALL-TREES OVERVIEW (display only).
    # Keep separate from the research forest and native focal renderer.
    def enable_ws2_overview(self, label="Show all WS2 trees", local_transfer=True):
        self._local_transfer_enabled = local_transfer
        self._overview_label = label
        button=QPushButton(label)
        button.setStyleSheet('background:#205b91;color:white;font-weight:bold;padding:3px;')
        button.clicked.connect(self.open_all_trees)
        self.layout().addWidget(button)

    def open_all_trees(self):
        self.focal = None
        self.collapsed.clear()
        self.results.clearSelection()
        self.show_ws2_overview()

    def show_ws2_overview(self, preserve_view=False):
        transform = self.view.transform()
        center = self.view.mapToScene(self.view.viewport().rect().center())
        from common_tree_layout import initial_scale
        from repair_overview_layout import repair_overview_geometry
        boxes, lines, warnings = repair_overview_geometry(self.model, getattr(self,'_local_transfer_enabled',False))
        self._ws2_overview_active=True
        self._generation += 1
        self.scene.clear(); self._positions={}; self._focal_pos=None
        self.heading.setText(f'All trees — {len(self.model.people)} profiles; double-click a person to navigate')
        self.heading.setToolTip('\n'.join(warnings))
        if warnings:
            self.heading.setText(self.heading.text()+' — review inconsistent ancestry (see tooltip)')
        pen=QPen(QColor('#34495e'),3)
        for a,b,c,d,key in lines:
            if key is not None:
                self.scene.addItem(ParentLink(a,b,c,d,pen,key,self.select_link))
            else:
                self.scene.addLine(a,b,c,d,pen).setZValue(-1)
        for p,x,y,repeated in boxes:
            item=PersonBox(x,y,p,self.model,self.show_person,p==self.focal)
            item.setData(0,p); self.scene.addItem(item)
            if repeated:
                item.setToolTip(item.toolTip()+'\nRepeated display of the same profile (not a duplicate record).')
            if p in getattr(self.model,'transferred_records',{}):
                item.setPen(QPen(QColor('#a64b00'),4,Qt.PenStyle.DashLine))
                item.setBrush(QBrush(QColor('#fff0c2')))
            if p==self.focal and self._focal_pos is None:
                self._focal_pos=QPointF(x+95,y+32)
        self.scene.setSceneRect(self.scene.itemsBoundingRect().adjusted(-30,-30,30,30) if boxes else self.view.mapToScene(self.view.viewport().rect()).boundingRect())
        self.view.navigator.focal=self._focal_pos
        if preserve_view:
            self.view.setTransform(transform); self.view.pad_bounds(); self.view.centerOn(center)
        else:
            # REV010D2: fit the entire overview, without a focal zoom override.
            self.view.resetTransform()
            # REV010D3: full scene, readable initial viewport, no profile limit.
            from math import sqrt
            viewport = self.view.viewport().rect()
            scale = initial_scale(viewport.width(), viewport.height())
            self.view.scale(scale, scale)
            self.view.pad_bounds()
            bounds = self.scene.itemsBoundingRect()
            self.view.centerOn(self._focal_pos if self._focal_pos is not None else bounds.topLeft() + QPointF(min(bounds.width()/2, viewport.width()/(2*scale)), min(bounds.height()/2, viewport.height()/(2*scale))))
        self.view.navigator.reposition()
        if hasattr(self,"selection_state"): self.highlight_selection(*self.selection_state)
    # END REV010C1 — INDEPENDENT WS2 ALL-TREES OVERVIEW.

    def show_forest(self):
        self.focal=None; self.scene.clear(); self._focal_pos=None
        self.heading.setText('All provisional trees — double-click a profile to explore')
        from branch_layout import build_branch
        pen=QPen(QColor('#633080'),2,Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        def draw(node,left,y):
            cx=left+node['cx']; p=node['person']
            def box(x,person):
                item=PersonBox(x-95,y,person,self.model,self.show_person)
                if person in self.model.synthetic:item.setPen(pen)
                else:
                    r=self.model.records[person]; item.setToolTip('\n'.join(f'{k}: {v}' for k,v in r.items() if v))
                self.scene.addItem(item)
            box(cx,p)
            for i,g in enumerate(node['groups']):
                px=cx+g['offset']; j=cx
                if g['partner']:
                    box(px,g['partner']); self.scene.addLine(cx,y+32,px,y+32,pen).setZValue(-1); j=(cx+px)/2
                if g['kids']:
                    route=y+110+i*18; ky=y+max(195,145+18*len(node['groups'])); kx=left+g['left']; centers=[]
                    for child in g['kids']:
                        centers.append(kx+child['cx']); draw(child,kx,ky); kx+=child['width']
                    self.scene.addLine(j,y+64,j,route,pen).setZValue(-1)
                    self.scene.addLine(min([j]+centers),route,max([j]+centers),route,pen).setZValue(-1)
                    for c in centers:self.scene.addLine(c,route,c,ky,pen).setZValue(-1)
        x=y=height=0
        for p in self.model.roots:
            root=build_branch(self.model,p,None,set())
            if x and x+root['width']>2200:x=0; y=height+120
            draw(root,x,y); x+=root['width']+100; height=max(height,self.scene.itemsBoundingRect().bottom())
        self.scene.setSceneRect(self.scene.itemsBoundingRect().adjusted(-30,-30,30,30)); self.fit()
        if not hasattr(self,'forest_button'):
            self.forest_button=QPushButton('Show all little trees'); self.forest_button.clicked.connect(self.show_forest); self.layout().addWidget(self.forest_button)

    def refresh(self):
        self.results.clear()
        for p in self.model.search(self.given.text(), self.surname.text()):
            n,y=self.model.people[p]; item=QListWidgetItem(f'{n}\n{y}  ·  ID {p}'); item.setData(Qt.ItemDataRole.UserRole,p); self.results.addItem(item)
    def return_focal(self):
        if self._focal_pos is not None:
            self.view.resetTransform(); self.view.pad_bounds(); self.view.centerOn(self._focal_pos); self.view.navigator.update()
    def fit(self):
        if self.scene.items():
            bounds=self.scene.sceneRect(); self.view.fitInView(bounds,Qt.AspectRatioMode.KeepAspectRatio); self.view.pad_bounds(); self.view.centerOn(bounds.center()); self.view.navigator.update()
    def show_person(self,p):
        if p not in self.model.people:return
        self._ws2_overview_active=False
        self._anchor_path=None; self.focal=p; self.collapsed.clear(); self._generation+=1; self._reset_zoom=True; self.redraw()
    def toggle_branch(self,path):
        self._anchor_path=path
        if path in self.collapsed:self.collapsed.remove(path)
        else:self.collapsed.add(path)
        self.redraw()
    def fit_after_redraw(self):
        if self.focal is not None:
            self._fit_after_redraw = True
            self.redraw()

    def redraw(self,*args):
        if getattr(self,"_ws2_overview_active",False) or self.focal is None or self._pending:return
        self._pending=True
        if getattr(self, '_local_transfer_enabled', False):
            # REV010D3: use the common renderer directly for WS2.
            # Avoid a queued redraw being lost during overview/mode transitions.
            self._render()
        else:
            QTimer.singleShot(0, self, self._render)
    def _render(self):
        self._pending=False
        if getattr(self,"_ws2_overview_active",False) or self.focal is None:return
        old_center=self.view.mapToScene(self.view.viewport().rect().center())
        anchor=self._anchor_path if self._anchor_path is not None else ()
        old_anchor=self._positions.get(anchor)
        self._anchor_path=None; self._positions={}
        reset=self._reset_zoom
        self._reset_zoom=False
        p=self.focal; self.scene.clear(); self.heading.setText('Focal person: '+self.model.people[p][0]); pen=QPen(QColor('#34495e'),3)
        self.below.setEnabled(not self.all_desc.isChecked())
        family_sites = []
        def box(x,y,p,sel=False,transplanted=False):
            item=PersonBox(x-95,y,p,self.model,self.show_person,sel); self.scene.addItem(item)
            item.setData(0,p)
            item.transplanted = transplanted
        def parent_link(x,y,X,Y,f,child,style=None):
            if self.select_link:
                self.scene.addItem(ParentLink(x,y,X,Y,style or pen,(f,child),self.select_link))
            else: line(x,y,X,Y,style)
        def line(x,y,X,Y,style=None):
            if hasattr(self.model,'records'): style=QPen(QColor('#633080'),2,Qt.PenStyle.DashLine)
            self.scene.addLine(x,y,X,Y,style or pen).setZValue(-1)
        palette=['#1764a3','#237a45','#8246a0','#b45b12','#087f83','#78512d']
        def family_pen(g):
            colour=palette[g['colour_index']%len(palette)] if g['partner'] and g['multiple'] else '#34495e'
            result=QPen(QColor(colour),4)
            if hasattr(self.model,'records'): return QPen(QColor('#633080'),2,Qt.PenStyle.DashLine)
            if not g['partner']: result.setStyle(Qt.PenStyle.DashLine)
            return result
        def label(x,y,t):
            item=self.scene.addSimpleText(t); item.setBrush(QBrush(QColor('#172b40'))); item.setPos(x,y)
        from branch_layout import build_branch, LEVEL
        root=build_branch(self.model,p,None if self.all_desc.isChecked() else self.below.value(),self.collapsed)
        # Reserve extra routing lanes globally for multiple partnerships.
        def group_max(n):
            return max([len(n['groups'])]+[group_max(k) for g in n['groups'] for k in g['kids']])
        step=max(LEVEL,165+18*group_max(root))
        def draw(node,left,y, incoming=None, transplanted=False):
            marks, side = getattr(self, "arrival_marks", ()), "destination"
            transplanted = transplanted or (side == "destination" and any(incoming in {(m["destination"], p) for p in m.get("roots", (m["person"],))} for m in marks if m["destination"] is not None))
            cx=left+node['cx']; person=node['person']; self._positions[node['path']]=QPointF(cx,y+32); box(cx,y,person,node is root,transplanted)
            if node['cycle']: label(cx-95,y+65,'Repeated ancestor — stopped')
            if node['expandable']:
                self.scene.addItem(BranchControl(cx+100,y-30,node['path'],node['path'] in self.collapsed,self.toggle_branch))
            for i,g in enumerate(node['groups']):
                off=g['offset']; partner=g['partner']; kids=g['kids']; f=g['f']; style=family_pen(g)
                if partner:
                    px=cx+off; box(px,y,partner,False,transplanted)
                    # Distinct horizontal lanes, behind intervening opaque boxes.
                    ly=y+12+(i%5)*10
                    sign=1 if off>0 else -1
                    line(cx+sign*95,ly,px-sign*95,ly,style)
                    j=px-sign*150
                    start=ly
                else:
                    j=cx; start=y+64
                route=y+118+i*18
                family_sites.append((f,j,route))
                label(j+5,route-16,f'#{f}')
                if kids:
                    ky=y+step; kx=left+g['left']; centers=[]
                    for child in kids:
                        centers.append(kx+child['cx']); draw(child,kx,ky,(f,child['person']),transplanted); kx+=child['width']
                    parent_link(j,start,j,route,f,None,style)
                    line(min([j]+centers),route,max([j]+centers),route,style)
                    for c,child in zip(centers,kids):parent_link(c,route,c,ky,f,child['person'],style)
        draw(root,0,0)
        # Ancestor subtrees occupy independent horizontal slots above the focal person.
        def ancestor_width(person,depth,seen):
            fs=self.model.parent_families(person) if depth and person and person not in seen else []
            return max(240,sum(ancestor_width(a,depth-1,seen|{person})+ancestor_width(b,depth-1,seen|{person}) for f in fs for a,b in [self.model.families[f]]))
        def ancestors(person,cx,y,depth,seen):
            if not depth or not person or person in seen:return
            fs=self.model.parent_families(person); seen=seen|{person}
            widths=[(ancestor_width(a,depth-1,seen),ancestor_width(b,depth-1,seen)) for f in fs for a,b in [self.model.families[f]]]
            x=cx-sum(a+b for a,b in widths)/2
            for i,(f,(wa,wb)) in enumerate(zip(fs,widths)):
                a,b=self.model.families[f]; ax=x+wa/2; bx=x+wa+wb/2; py=y-210; j=(ax+bx)/2
                if a and b:
                    box(ax,py,a); box(bx,py,b); line(ax+95,py+32,bx-95,py+32); start=py+32
                else:
                    j=ax if a else bx; start=py+64
                    if a or b: box(j,py,a or b)
                    else: x+=wa+wb; continue
                label(j-65,py+70,f'Family #{f}')
                route=y-75-i*10; parent_link(j,start,j,route,f,None); line(j,route,cx,route); parent_link(cx,route,cx,y,f,person)
                ancestors(a,ax,py,depth-1,seen); ancestors(b,bx,py,depth-1,seen); x+=wa+wb
        ancestors(p,root['cx'],0,self.above.value(),set())
        if getattr(self, 'repair_mark', None):
            from repair_visualisation import draw_departures
            draw_departures(self.scene, (getattr(self, "departure_marks", ()), "source"), family_sites)
        if getattr(self.model, 'transferred_records', {}):
            self.draw_local_transfers()
        bounds=self.scene.itemsBoundingRect().adjusted(-30,-30,30,30)
        self.scene.setSceneRect(bounds)
        self._focal_pos=QPointF(root['cx'],32)
        state = getattr(self, "_restore_state", None)
        self._restore_state = None
        if reset or state is not None:self.view.resetTransform()
        if state is not None:self.view.scale(state["scale"], state["scale"])
        self.view.pad_bounds()
        if state is not None:
            center=self._focal_pos + QPointF(*state["offset"])
        elif reset:
            center=self._focal_pos
        elif old_anchor is not None and anchor in self._positions:
            center=old_center+self._positions[anchor]-old_anchor
        else:
            center=self._focal_pos
        self.view.centerOn(center)
        # REV010D2: repeat focal positioning after Qt settles scene scrollbars.
        if reset and getattr(self, '_local_transfer_enabled', False):
            generation = self._generation
            def settle_focal():
                if generation == self._generation and not getattr(self, '_ws2_overview_active', False) and self._focal_pos is not None:
                    self.view.pad_bounds(); self.view.centerOn(self._focal_pos)
                    self.view.navigator.update()
            QTimer.singleShot(0, self, settle_focal)
        if self.select_link and hasattr(self,"selection_state"): self.highlight_selection(*self.selection_state)
        self.view.navigator.focal=self._focal_pos
        self.view.navigator.reposition()
        if getattr(self, '_local_transfer_enabled', False):
            print(f'WS2 focal={self.focal} items={len(self.scene.items())} bounds={self.scene.sceneRect()} center={self.view.mapToScene(self.view.viewport().rect().center())}', flush=True)

        if getattr(self, '_fit_after_redraw', False):
            self._fit_after_redraw = False
            self.fit()

    def inspect_connection(self,key):
        from branch_selection import inspect_branch, inspect_junction
        family, person = key
        try:
            if person is None:
                _, people, warnings = inspect_junction(self.model, family)
            else:
                people, warnings = inspect_branch(self.model, family, person)
        except ValueError:
            return
        self.selection_state = (key, people)
        self.highlight_selection(key, people)
        self.heading.setText(f'Selected {len(people)} people; {len(warnings)} external connections — read only')

    def highlight_selection(self,key,people):
        for item in self.scene.items():
            if isinstance(item,PersonBox):
                item.setBrush(QBrush(QColor('#ffe0a3' if item.p in people else '#fff0c2' if getattr(item,'_local_transfer',False) else '#d8ebff' if item.p==self.focal else '#ffffff')))
            elif isinstance(item,ParentLink):
                if not hasattr(item,'original_pen'): item.original_pen=QPen(item.pen())
                item.setPen(QPen(QColor('#c62828'),6) if item.key==key else item.original_pen)
        from repair_visualisation import colour_insertions
        saved = getattr(self, "repair_mark", None)
        self.repair_mark = (getattr(self, "arrival_marks", ()), "destination")
        try:
            colour_insertions(self, key, people, PersonBox, ParentLink)
        finally:
            self.repair_mark = saved


    def capture_view(self):
        center = self.view.mapToScene(self.view.viewport().rect().center())
        offset = center - self._focal_pos if self._focal_pos is not None else QPointF()
        return dict(focal=self.focal, overview=getattr(self, '_ws2_overview_active', False), scale=self.view.transform().m11(),
                    offset=(offset.x(),offset.y()), above=self.above.value(),
                    below=self.below.value(), all_desc=self.all_desc.isChecked(),
                    collapsed=set(self.collapsed))

    def restore_view(self, state):
        self._ws2_overview_active = False
        self.refresh()
        self._fit_after_redraw = False
        self._anchor_path = None
        self._positions = {}
        self.focal = state['focal'] if state['focal'] in self.model.people else None
        self.collapsed = set(state['collapsed'])
        self.above.setValue(state['above'])
        self.below.setValue(state['below'])
        self.all_desc.setChecked(state['all_desc'])
        if state.get('overview', False):
            self._restore_state = None
            self.show_ws2_overview()
            return
        if self.focal is None:
            self._restore_state = None
            self._focal_pos = None
            self.scene.clear()
            self.heading.setText('Select a person')
            self.view.navigator.focal = None
            self.view.navigator.update()
        else:
            self._restore_state = state
            self.redraw()

    # BEGIN REV010C7 — LOCAL FLOATING TRANSFER WORKBENCH (display only).
    def draw_local_transfers(self):
        if not getattr(self, '_local_transfer_enabled', False): return
        if getattr(self, '_ws2_overview_active', False): return
        from common_tree_layout import floating_geometry
        for item in list(self.scene.items()):
            if item.parentItem() is None and getattr(item, '_local_transfer', False):
                self.scene.removeItem(item)
        visible={item.p for item in self.scene.items() if isinstance(item,PersonBox)}
        occupied=self.scene.itemsBoundingRect()
        viewport=self.view.mapToScene(self.view.viewport().rect()).boundingRect()
        pen=QPen(QColor('#a64b00'),3)
        for boxes,lines in floating_geometry(self.model,visible):
            left=min(x for p,x,y,r in boxes); top=min(y for p,x,y,r in boxes)
            right=max(x+190 for p,x,y,r in boxes); bottom=max(y+64 for p,x,y,r in boxes)
            w=right-left; h=bottom-top
            x,y=(occupied.left(),occupied.top()-h-100) if not occupied.isEmpty() else (viewport.left()+30,viewport.top()+30)
            dx=x-left; dy=y-top
            for a,b,c,d in lines:
                item=self.scene.addLine(a+dx,b+dy,c+dx,d+dy,pen); item.setZValue(-1); item._local_transfer=True
            for p,a,b,repeated in boxes:
                item=PersonBox(a+dx,b+dy,p,self.model,self.show_person)
                item.setData(0,p); item._local_transfer=True
                item.setPen(QPen(QColor('#a64b00'),4,Qt.PenStyle.DashLine))
                item.setBrush(QBrush(QColor('#fff0c2')))
                item.setToolTip(item.toolTip()+'\nFloating Sandbox transfer — not attached to this family.')
                self.scene.addItem(item)
            occupied=self.scene.itemsBoundingRect()
    def reveal_new_transfer(self, focal):
        """Append only unseen floating components, preserving existing scene coordinates."""
        from common_tree_layout import floating_geometry
        self.refresh()
        visible={item.p for item in self.scene.items() if isinstance(item,PersonBox)}
        occupied=self.scene.itemsBoundingRect()
        pen=QPen(QColor('#a64b00'),3)
        for boxes,lines in floating_geometry(self.model,visible):
            if focal not in {p for p,x,y,r in boxes}: continue
            left=min(x for p,x,y,r in boxes); bottom=max(y+64 for p,x,y,r in boxes)
            dx=(occupied.left() if not occupied.isEmpty() else 0)-left
            dy=(occupied.top()-100 if not occupied.isEmpty() else bottom)-bottom
            for a,b,c,d in lines:
                item=self.scene.addLine(a+dx,b+dy,c+dx,d+dy,pen); item.setZValue(-1); item._local_transfer=True
            for p,x,y,r in boxes:
                item=PersonBox(x+dx,y+dy,p,self.model,self.show_person,p==focal)
                item.setData(0,p); item._local_transfer=True
                item.setPen(QPen(QColor('#a64b00'),4,Qt.PenStyle.DashLine))
                item.setBrush(QBrush(QColor('#fff0c2'))); self.scene.addItem(item)
        target=next((item for item in self.scene.items() if isinstance(item,PersonBox) and item.p==focal),None)
        if target is None: return
        self.focal=focal; self._focal_pos=target.sceneBoundingRect().center()
        self.heading.setText('Transferred tree — '+self.model.people[focal][0])
        self.scene.setSceneRect(self.scene.itemsBoundingRect().adjusted(-30,-30,30,30))
        self.view.navigator.focal=self._focal_pos
        self.view.pad_bounds(); self.view.centerOn(self._focal_pos); self.view.navigator.update()

    # END REV010C7 — LOCAL FLOATING TRANSFER WORKBENCH.

    # REV010C4 — floating copy/undo must not navigate to a different tree.
    def refresh_after_floating_copy(self, fallback=None):
        self.refresh()
        if getattr(self, '_ws2_overview_active', False):
            if self.focal not in self.model.people: self.focal = None
            # Only update an overview the user already has open; never enter it.
            self.show_ws2_overview(preserve_view=True)
            return
        if self.focal is not None and self.focal not in self.model.people:
            self._generation += 1
            self._restore_state = None
            self.focal = None; self._focal_pos = None; self._positions = {}
            self.collapsed.clear(); self.scene.clear()
            self.heading.setText('Select a person')
            self.view.navigator.focal = None; self.view.navigator.update()
            if fallback in self.model.people: self.show_person(fallback)
        if getattr(self, '_local_transfer_enabled', False):
            transform=self.view.transform()
            center=self.view.mapToScene(self.view.viewport().rect().center())
            self._fit_after_redraw=False
            self.draw_local_transfers()
            if self.scene.items():
                self.scene.setSceneRect(self.scene.itemsBoundingRect().adjusted(-30,-30,30,30))
            self.view.setTransform(transform); self.view.pad_bounds(); self.view.centerOn(center)
            self.view.navigator.update()
        # Existing focal trees are unchanged by an unattached copy or its undo.
        # Leave the scene and viewport alone, including an initially empty view.
    # END REV010C4

    def refresh_model(self):
        self.refresh()
        if getattr(self, '_ws2_overview_active', False):
            if self.focal not in self.model.people:
                self.focal = None
            self.show_ws2_overview()
            return
        self.collapsed.clear()
        self._positions = {}
        self._anchor_path = None

        if self.focal not in self.model.people:
            self.focal = None
            self._focal_pos = None
            self.scene.clear()
            self.heading.setText('Select a person')
            self.view.navigator.focal = None
            self.view.navigator.update()
        else:
            self.redraw()
