"""REV011A3Q4: direct whole-tree dragging and expanding Sandbox working area."""
from copy import deepcopy
from types import SimpleNamespace
from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
from PySide6.QtGui import QBrush, QColor, QPen, QFontMetrics, QPixmap, QPainter, QPainterPathStroker, QPainterPath
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QGraphicsScene, QGraphicsView, QGraphicsRectItem, QGraphicsSimpleTextItem,
    QInputDialog, QMessageBox, QMenu, QGraphicsLineItem, QApplication)
from focal_tree import FocalTree
from sandbox_relationship_ui import RelationshipActions
from family_tree_geometry import family_geometry, routing_crossings, crossing_gaps, visible_strokes


class ClickBox(QGraphicsRectItem):
    def __init__(self, rect, action, double=None):
        super().__init__(*rect)
        self.action = action
        self.double = double
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        event.accept()
        QTimer.singleShot(0, self.action)

    def mouseDoubleClickEvent(self, event):
        event.accept()
        if self.double:
            QTimer.singleShot(0, self.double)


class FamilyConnector(QGraphicsLineItem):
    def __init__(self,panel,coords,tags,f,colour):
        super().__init__(*coords)
        self.panel=panel; self.tags=tuple(tags); self.normal_colour=QColor(colour)
        kind=tags[0][2]; self.key=(f,kind,frozenset(b for a,b,k in tags if k=='parent'))
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setZValue(-1)

    def shape(self):
        stroker=QPainterPathStroker(); stroker.setWidth(10)
        path=QPainterPath(); path.moveTo(self.line().p1()); path.lineTo(self.line().p2())
        return stroker.createStroke(path)

    def boundingRect(self):
        return super().boundingRect().adjusted(-6,-6,6,6)

    def mousePressEvent(self,event):
        event.accept(); self.panel.select_connector(self.key)

    def mouseReleaseEvent(self,event):
        event.accept()


class ProfileCard(QGraphicsRectItem):
    """Q4: drag any member to move its complete connected component. No topology writes."""
    def __init__(self, panel, p):
        super().__init__(0,0,190,64)
        self.panel, self.p = panel, p
        self.setAcceptedMouseButtons(Qt.MouseButton.LeftButton)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.drag = None

    def mousePressEvent(self, event):
        panel = self.panel
        panel.select_card(self.p,event.modifiers())
        self.drag = None
        group = panel.movable_component(self.p, event.modifiers())
        if group:
            self.drag = (event.scenePos(), event.screenPos(), group, None)
        event.accept()

    def mouseMoveEvent(self, event):
        if self.drag is not None:
            start, screen_start, group, state = self.drag
            delta = event.scenePos()-start
            if state is None:
                if (event.screenPos()-screen_start).manhattanLength() < QApplication.startDragDistance():
                    event.accept(); return
                state = self.panel.begin_tree_drag(group)
                self.drag = (start, screen_start, group, state)
            self.panel.preview_tree_drag(state, delta.x(), delta.y())
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.drag is not None:
            start, _, group, state = self.drag
            self.drag = None
            if state is not None:
                delta = event.scenePos()-start
                self.panel.finish_tree_drag(state, delta.x(), delta.y())
        event.accept()

    def mouseDoubleClickEvent(self, event):
        self.drag = None
        event.accept()
        QTimer.singleShot(0, lambda panel=self.panel,p=self.p:panel.refocus(p))


class FocusView(QGraphicsView):
    def __init__(self, scene):
        super().__init__(scene)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setBackgroundBrush(QBrush(QColor('#f7ebd0')))
        self.relaxed = False
        self.beach = QPixmap()
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)

    def drawBackground(self, painter, rect):
        super().drawBackground(painter, rect)
        if self.relaxed and not self.beach.isNull():
            painter.save()
            painter.resetTransform()
            viewport=QRectF(self.viewport().rect())
            scale=max(viewport.width()/self.beach.width(),viewport.height()/self.beach.height())
            w,h=self.beach.width()*scale,self.beach.height()*scale
            painter.setOpacity(1.0)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            painter.drawPixmap(QRectF((viewport.width()-w)/2,(viewport.height()-h)/2,w,h),self.beach,QRectF(self.beach.rect()))
            painter.restore()

    def ensure_working_space(self, center=None):
        # Q4: reserve at least two viewport widths/heights of empty space
        # around both the drawing and the working viewport, at any zoom.
        # Extents grow as needed; do not fit or rescale the tree to the sand.
        scene = self.scene()
        if scene is None:
            return
        visible = self.mapToScene(self.viewport().rect()).boundingRect()
        if center is None:
            center = visible.center()
        else:
            visible.moveCenter(center)
        mx = max(1600., 2*visible.width())
        my = max(1600., 2*visible.height())
        bounds = visible.united(scene.itemsBoundingRect()) if scene.items() else visible
        needed = bounds.adjusted(-mx,-my,mx,my)
        current = scene.sceneRect()
        if not current.contains(needed):
            scene.setSceneRect(current.united(needed))
            self.centerOn(center)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.ensure_working_space()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.ensure_working_space()

    def wheelEvent(self, event):
        current = self.transform().m11()
        target = max(.035, min(3., current * 1.2 ** (event.angleDelta().y()/120)))
        self.scale(target/current, target/current)
        self.ensure_working_space()
        event.accept()


class FocalPanel(QWidget, RelationshipActions):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.board = parent
        self.controller = None
        self.mapping = {}
        self.records = {}
        self.selected = None
        self.multi=set(); self.tree_selection=set(); self.cut=None; self.branch=set()
        self.extra_visible=set(); self.drawn_lines=[]; self.drawn_model=None
        self.cards = {}
        self.coords = {}
        self.manual = {}
        # Uniform translation for every member, including hidden relatives.
        self.tree_offsets = {}
        self.show_floaters = True
        self.edit_history = []
        self.edit_redo = []
        self.base_coords = {}
        self.base_lines = []
        self.line_items = []
        self.line_timer = QTimer(self)
        self.line_timer.setSingleShot(True)
        self.line_timer.timeout.connect(self.refresh_lines)
        from safety_information import colour_button
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        from responsive_layout import compact_screen
        if compact_screen(self): layout.setSpacing(3)
        # REV011A3P1: the panel itself is entirely drawing space. Its compact
        # controls live in the Sandbox banner; infrequent actions are popups.
        self.status_text = ''
        self.scene = QGraphicsScene(self)
        self.view = FocusView(self.scene)
        layout.addWidget(self.view, 1)
        row = QHBoxLayout()
        if compact_screen(self): row.setSpacing(3)
        self.connectivity = QLabel('No tree loaded')
        self.connectivity.setWordWrap(True)
        row.addWidget(self.connectivity, 1)
        for caption, action in [('Create profile', self.create_profile), ('Edit profile', self.edit_profile),
                                ('↶', self.undo_edit), ('↷', self.redo_edit)]:
            button = QPushButton(caption); button.clicked.connect(action); row.addWidget(button)
            colour_button(button, "amber" if caption in ("↶", "↷") else "green" if caption == "Create profile" else "blue")
            button.setStyleSheet(button.styleSheet() + " QPushButton { padding: 3px 6px; }")
            if caption == '↶': self.undo_button = button
            if caption == '↷': self.redo_button = button
        layout.addLayout(row)
        edit_row=QHBoxLayout()
        if compact_screen(self): edit_row.setSpacing(3)
        for caption,action in [('Select connected tree',self.select_tree),('Attach',self.attach),('Detach',self.detach),
                               ('Move branch',self.move_branch),('Delete',self.delete_selected),('Delete branch',self.delete_branch),('Clear selection',self.clear_selection)]:
            button=QPushButton(caption); button.setMinimumWidth(0); button.clicked.connect(action); edit_row.addWidget(button)
            colour_button(button, "red" if caption.startswith("Delete") else "green" if caption in ("Attach", "Move branch") else "blue")
            button.setStyleSheet(button.styleSheet() + " QPushButton { padding: 3px 5px; }")
            if caption == 'Select connected tree': button.setToolTip('Highlight the entire connected tree, including hidden relatives, for selection. Not required for dragging.')
        layout.addLayout(edit_row)
        self.update_edit_buttons()

    def build_toolbar(self, open_database):
        toolbar = QWidget(self)
        row = QHBoxLayout(toolbar)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        # Q6B: restore visible database access without changing the import handler.
        # Both this button and the View menu call SandboxBoard.open_db, including
        # its existing Clear Sandbox & Open / Add Database / Cancel dialogue.
        from safety_information import colour_button
        self.open_database_button = QPushButton('Open Database or GEDCOM…', toolbar)
        self.open_database_button.setToolTip('Open RootsMagic (.rmtree), Legacy (.fdb) or GEDCOM (.ged); choose whether to clear or add to existing Sandbox work.')
        self.open_database_button.clicked.connect(open_database)
        colour_button(self.open_database_button, 'blue')
        row.addWidget(self.open_database_button)
        self.find = QPushButton('Find…', toolbar)
        self.find.setToolTip('Find a person and make them the focal profile')
        self.find.clicked.connect(self.find_person)
        colour_button(self.find, "blue")
        row.addWidget(self.find)
        fit = QPushButton('Fit visible', toolbar)
        fit.setToolTip('Fit the displayed tree into the drawing area')
        fit.clicked.connect(self.fit)
        colour_button(fit, "blue")
        row.addWidget(fit)
        self.menu_button = QPushButton('View', toolbar)
        menu = QMenu(self.menu_button)
        self.focus_action = menu.addAction('Focus selected profile', lambda: self.refocus(self.selected))
        self.focus_action.setEnabled(False)
        menu.addAction('Reset view', lambda: self.refocus(self.controller.focal) if self.controller else None)
        menu.addAction('Show all trees', self.show_all_trees)
        menu.addAction('Other connected trees…', lambda: self.choose_tree())
        menu.addAction('Bring another tree alongside…', lambda: self.choose_tree(alongside=True))
        self.floater_action = menu.addAction('Show floating profiles', self.toggle_floaters)
        self.floater_action.setCheckable(True); self.floater_action.setChecked(True)
        menu.addAction('Tree information…', self.show_information)
        menu.addSeparator()
        menu.addAction('Open Database or GEDCOM…', open_database)
        menu.addAction('Navigation help…', self.show_help)
        self.menu_button.setMenu(menu)
        self.menu_button.setToolTip('Interactive Sandbox view options')
        colour_button(self.menu_button, "blue")
        for button in (self.open_database_button, self.find, fit, self.menu_button):
            button.setStyleSheet(button.styleSheet() + " QPushButton { padding: 3px 6px; }")
        row.addWidget(self.menu_button)
        return toolbar

    def show_information(self):
        QMessageBox.information(self, 'Tree information', self.status_text or 'No tree loaded.')

    def show_help(self):
        QMessageBox.information(self, 'Focused navigation',
            'Mouse wheel: zoom. Drag the background to pan.\n'
            'Double-click a profile to refocus, or select it and use View > Focus selected profile.\n'
            '+ ▲ / + ▼ expand; − ▲ / − ▼ collapse. + ◀▶ / − ◀▶ show or hide siblings.\n'
            'Use Find to locate any profile, and Fit visible to fit the current view.\n'
            'Use View for other trees and tree information.\n\n'
            'Drag any profile directly to move its whole connected tree, including the main tree. An isolated profile moves alone. No Select connected tree step is needed. All members and connectors move together; hidden relatives belong to the same tree. Select connected tree is for highlighting, not a movement prerequisite. Pan the empty Sandbox to make more working space. Individual connected profiles and attached branches cannot be dragged independently. Ctrl-click selects profiles for Attach, not movement. Click a parental connector for Detach / Move branch / Delete branch. Undo / Redo include whole-tree movement. Select connected tree, then Copy selected tree to WS2 or Delete selected tree. Copy leaves Sandbox intact; use Undo WS2 copy for the destination. Delete affects Sandbox only; use Sandbox Undo to restore it. Clear Sandbox removes all trees and floating profiles after confirmation; Sandbox Undo restores them.')

    def update_edit_buttons(self):
        self.undo_button.setEnabled(bool(self.edit_history))
        self.redo_button.setEnabled(bool(self.edit_redo))

    def edit_snapshot(self):
        c = self.controller
        return (deepcopy(self.board.records), set(self.board.links), deepcopy(c.model),
                c.snapshot(), dict(self.manual), self.selected, self.show_floaters,
                self.view.transform(), self.view.mapToScene(self.view.viewport().rect().center()),
                set(self.extra_visible),set(self.multi),set(self.tree_selection),self.cut,set(self.branch),
                dict(self.coords),dict(self.base_coords),list(self.base_lines),dict(self.tree_offsets))

    def remember_edit(self, before):
        self.edit_history.append(before); self.edit_history = self.edit_history[-30:]
        self.edit_redo.clear(); self.update_edit_buttons()

    def restore_edit(self, state):
        records, links, model, projection, manual, selected, floaters, transform, center, extra, multi, tree, cut, branch, coords, base, lines, offsets = state
        board = self.board
        board.records, board.links = deepcopy(records), set(links)
        self.records = board.records
        self.controller = FocalTree(deepcopy(model))
        self.controller.restore(deepcopy(projection))
        self.mapping = {p:p for p in model.people}
        self.manual = dict(manual); self.tree_offsets = dict(offsets); self.selected = selected; self.show_floaters = floaters
        self.extra_visible=set(extra); self.multi=set(multi); self.tree_selection=set(tree); self.cut=cut; self.branch=set(branch)
        self.floater_action.setChecked(floaters)
        self.redraw(saved_geometry=(coords,base,lines)); self.view.setTransform(transform); self.expand_bounds(center); self.view.centerOn(center)
        self.update_edit_buttons()

    def undo_edit(self):
        if not self.edit_history: return
        self.edit_redo.append(self.edit_snapshot()); self.restore_edit(self.edit_history.pop())

    def redo_edit(self):
        if not self.edit_redo: return
        self.edit_history.append(self.edit_snapshot()); self.restore_edit(self.edit_redo.pop())

    def load(self, model, mapping, records, add=False):
        # Preserve original family membership, including multiple parental families.
        # Sandbox IDs are unique even when source databases have overlapping IDs.
        prior = self.controller if add else None
        people = dict(prior.model.people) if prior else {}
        families = dict(prior.model.families) if prior else {}
        children = dict(prior.model.children) if prior else {}
        people.update({mapping[p]:value for p,value in model.people.items()})
        key = max(families,default=0)
        for f,pair in model.families.items():
            key += 1
            families[key] = tuple(mapping.get(p) for p in pair)
            children[key] = [mapping[p] for p in model.children.get(f,()) if p in mapping]
        self.controller = FocalTree(SimpleNamespace(people=people,families=families,children=children))
        self.mapping = {p:p for p in people}; self.records = records
        if not add:
            self.manual.clear(); self.tree_offsets.clear(); self.edit_history.clear(); self.edit_redo.clear(); self.extra_visible.clear()
        self.multi=set(); self.tree_selection=set(); self.cut=None; self.branch=set()
        if prior and prior.focal in people:
            self.controller.restore(prior.snapshot())
        self.selected = self.controller.focal
        if add:
            self.manual.update(self.coords)
        self.redraw(reset=not add, preserve=add)
        self.show_missing_components()
        if people:
            QTimer.singleShot(0,self.fit if len(self.controller.components)>1 else self.initial_view)
        self.update_edit_buttons()

    def show_missing_components(self):
        """Q10U: bring every independent connected tree alongside automatically.

        Keep existing card positions and use the accepted compact focal projection
        for each missing component. Never change genealogical relationships.
        """
        c = self.controller
        if not c or not c.ids:
            return
        self.manual.update(self.coords)
        occupied = set(self.coords)
        right = max((x for x,y in self.coords.values()), default=-330) + 330
        top = min((y for x,y in self.coords.values()), default=0)
        changed = False
        for group in c.components:
            if len(group) < 2 or group & occupied:
                continue
            projection = FocalTree(c.model)
            projection.reset(min(group))
            boxes,_ = family_geometry(projection.subset(), focal=projection.focal)
            left = min(x for _,x,y,_ in boxes)
            upper = min(y for _,x,y,_ in boxes)
            for q,x,y,_ in boxes:
                self.manual[q] = (x-left+right,y-upper+top)
            right += max(x for _,x,y,_ in boxes)-left+330
            self.extra_visible.update(projection.visible)
            occupied.update(projection.visible)
            changed = True
        if changed:
            self.redraw(preserve=True)

    def show_all_trees(self):
        if self.controller:
            self.show_floaters = True
            self.floater_action.setChecked(True)
            self.redraw(preserve=True)
            self.show_missing_components()
            self.fit()

    def name(self, p):
        return self.records.get(p, {}).get('Name', self.controller.model.people[p][0])

    def dates(self, p):
        record = self.records.get(p,{})
        if 'Birth Date' in record or 'Death Date' in record:
            return ' – '.join(str(record.get(k,'') or '') for k in ('Birth Date','Death Date')).strip(' –')
        return self.controller.model.people[p][1]

    def label(self, p):
        source = self.records.get(p,{}).get('Source profile ID','')
        return f'{self.name(p)} — {self.dates(p)} [Sandbox ID {p}]' + (f' [Source ID {source}]' if source else '')

    def create_profile(self, record=None):
        board = self.board
        if not isinstance(record,dict): record = board.form({})
        if record is None: return
        before = self.edit_snapshot()
        p = max(board.records,default=0)+1
        board.records[p] = record
        c = self.controller
        model = deepcopy(c.model); model.people[p] = (record['Name'],'')
        self.controller = FocalTree(model)
        if c.focal is not None: self.controller.restore(c.snapshot())
        self.mapping[p] = p; self.records = board.records
        self.show_floaters = True; self.floater_action.setChecked(True)
        self.manual[p] = self.free_position()
        self.selected = p; self.multi={p}; self.tree_selection=set(); self.cut=None; self.branch=set()
        self.redraw(preserve=True); self.remember_edit(before)
        x,y=self.coords[p]; self.view.centerOn(x+95,y+32)

    def edit_profile(self):
        p = self.selected
        if p not in self.cards or len(self.multi)>1 or self.tree_selection or self.cut: return self.board.warn('Select one visible profile first.')
        record = self.board.form(self.records[p])
        if record is None: return
        before = self.edit_snapshot()
        self.records[p] = record
        self.controller.model.people[p] = (record['Name'],self.dates(p))
        self.redraw(preserve=True); self.remember_edit(before)

    def free_position(self):
        center = self.view.mapToScene(self.view.viewport().rect().center())
        x,y = center.x()-95,center.y()-32
        occupied = list(self.coords.values())
        while any(abs(x-a)<210 and abs(y-b)<90 for a,b in occupied): y += 100
        return x,y

    def toggle_floaters(self, checked):
        self.show_floaters = checked; self.redraw(preserve=True)

    def find_person(self):
        if not self.controller:
            return
        term, ok = QInputDialog.getText(self, 'Find focal person', 'Enter part of a name or a Sandbox ID:')
        if not ok:
            return
        term = term.strip().casefold()
        ids = sorted((p for p in self.controller.ids if not term or term in self.name(p).casefold() or term == str(p)), key=lambda p:(self.name(p).casefold(), p))
        if not ids:
            return QMessageBox.information(self, 'Find focal person', 'No matching profiles.')
        if len(ids) > 500:
            return QMessageBox.information(self, 'Find focal person', 'More than 500 matches. Enter a more specific name.')
        labels = [self.label(p) for p in ids]
        choice, ok = QInputDialog.getItem(self, 'Find focal person', 'Choose a profile:', labels, 0, False)
        if ok:
            self.refocus(ids[labels.index(choice)])

    def choose_tree(self,alongside=False):
        if not self.controller:
            return
        groups = [g for g in self.controller.components if len(g)>1 and (not alongside or self.controller.focal not in g)]
        ids = [min(g) for g in groups]
        labels = [f'{len(g)} profile(s) — {self.label(p)}' for g,p in zip(groups,ids)]
        if not labels:
            return QMessageBox.information(self,'Connected trees','No connected family groups.')
        choice, ok = QInputDialog.getItem(self, 'Connected trees', 'Choose a connected family tree:', labels, 0, False)
        if ok:
            p=ids[labels.index(choice)]
            if not alongside: return self.refocus(p)
            c=FocalTree(self.controller.model); c.reset(p)
            if c.visible<=self.extra_visible:
                x,y=self.coords[p]; self.view.centerOn(x+95,y+32); return
            # Bring the other tree beside the current board without moving it.
            boxes,_=family_geometry(c.subset(),focal=p)
            left=min(x for _,x,y,_ in boxes); top=min(y for _,x,y,_ in boxes)
            right=max((x for x,y in self.coords.values()),default=0)+330
            y0=min((y for x,y in self.coords.values()),default=0)
            self.manual.update(self.coords)
            for q,x,y,_ in boxes: self.manual[q]=(x-left+right,y-top+y0)
            self.extra_visible.update(c.visible); self.multi={p}; self.selected=p; self.tree_selection=set(); self.cut=None; self.branch=set()
            self.redraw(preserve=True); x,y=self.coords[p]; self.view.centerOn(x+95,y+32)

    def refocus(self, p):
        if not self.controller or p is None:
            return
        c = self.controller
        self.multi={p}; self.tree_selection=set(); self.cut=None; self.branch=set()
        if len(c.owner.get(p,())) == 1 and c.focal != p:
            self.show_floaters = True; self.floater_action.setChecked(True)
            self.selected = p; self.redraw(preserve=True)
            if p in self.coords:
                x,y=self.coords[p]; self.view.centerOn(x+95,y+32)
            return
        before, selected = c.snapshot(), self.selected
        manual_before=dict(self.manual)
        try:
            c.reset(p)
            self.manual.update({q:xy for q,xy in self.coords.items() if q not in c.owner[p]})
            for q in c.owner[p]: self.manual.pop(q,None)
            self.extra_visible = {q for q in self.coords if q not in c.owner[p] and len(c.owner[q])>1}
            self.selected = p
            self.redraw(reset=True)
            self.show_missing_components()
        except Exception as exc:
            c.restore(before); self.selected = selected; self.manual=manual_before
            QMessageBox.information(self, 'Focal view', str(exc))

    def select(self,p):
        self.selected=p if p in self.cards else None
        self.multi.intersection_update(self.cards)
        if not self.multi and not self.cut and not self.tree_selection and self.selected is not None: self.multi={self.selected}
        self.paint_selection()

    def toggle(self, p, direction):
        c = self.controller
        if not c or p not in c.visible:
            return
        arrow = c.sibling_arrow(p) if direction == 'siblings' else c.arrow(p, direction)
        if arrow is None:
            return
        before, selected = c.snapshot(), self.selected
        if direction == 'siblings':
            if not c.toggle_siblings(p):
                QMessageBox.information(self, 'Siblings', 'This group is retained by other visible family connections. Try another focal person.')
                return
        elif arrow[0]:
            c.collapse(p, direction)
        elif not c.expand(p, direction):
            return
        if self.selected not in c.visible:
            self.selected = c.focal
        self.multi={self.selected}; self.tree_selection=set(); self.cut=None; self.branch=set()
        manual_before=dict(self.manual); offsets_before=dict(self.tree_offsets)
        try:
            self.manual.update({q:xy for q,xy in self.coords.items() if q not in c.owner[p]})
            for q in c.owner[p]: self.manual.pop(q,None)
            self.redraw(anchor=p, preserve=True, layout_anchor=p)
        except Exception as exc:
            c.restore(before); self.selected = selected; self.manual=manual_before; self.tree_offsets=offsets_before
            QMessageBox.information(self, 'Focal view', str(exc))

    def update_status(self):
        if not self.controller:
            return
        s = self.controller.stats()
        self.status_text = f"Sandbox total: {s['total']} | This tree: {s['connected']} | Displayed in this tree: {s['shown']} | Hidden in this tree: {s['hidden']}\nConnected components: {s['components']} | Genuine isolated profiles: {s['floaters']} | Focal: {self.name(self.controller.focal) if self.controller.focal is not None else 'None'}"
        self.menu_button.setToolTip(self.status_text)
        connected = sum(len(g)>1 for g in self.controller.components)
        floating_trees = max(0,connected-1)
        self.connectivity.setText(f"{s['total']} profiles | {connected} connected trees | {floating_trees} other trees | {s['floaters']} floating profiles")
        self.connectivity.setStyleSheet('font-weight:bold; color:#704000; background:#ffe6a6;' if floating_trees or s['floaters'] else 'font-weight:bold;')
        self.board.heading.setText(f"ARCHITUX’S SANDBOX | {s['total']} profiles | Interactive view")
        self.board.clear_sandbox_button.setEnabled(bool(s['total']))
        self.focus_action.setEnabled(self.selected is not None and self.selected != self.controller.focal)

    def redraw(self, reset=False, anchor=None, preserve=False, saved_geometry=None, layout_anchor=None, reflow=None):
        c = self.controller
        old_center = self.view.mapToScene(self.view.viewport().rect().center())
        old_anchor = self.coords.get(anchor)
        subset = self.display_model()
        old_coords=dict(self.coords); old_lines=list(self.drawn_lines); old_model=self.drawn_model
        boxes, lines = family_geometry(subset, focal=c.focal)
        # Apply a uniform component offset to the automatic layout. On explicit
        # expansion or attachment, anchor the fresh layout to the working card.
        if layout_anchor in old_coords:
            fresh=next(((x,y) for p,x,y,_ in boxes if p==layout_anchor),None)
            if fresh is not None:
                ax,ay=old_coords[layout_anchor]; dx,dy=ax-fresh[0],ay-fresh[1]
                for p in c.owner[layout_anchor]: self.tree_offsets[p]=(dx,dy)
        def offset(p): return self.tree_offsets.get(p,(0,0))
        boxes=[(p,x+offset(p)[0],y+offset(p)[1],flag) for p,x,y,flag in boxes]
        lines=[(x+offset(tags[0][0])[0],y+offset(tags[0][0])[1],
                u+offset(tags[0][0])[0],v+offset(tags[0][0])[1],tags,f)
               if tags else (x,y,u,v,tags,f) for x,y,u,v,tags,f in lines]
        self.line_timer.stop()
        self.scene.clear()
        self.cards = {}
        self.coords = {}
        self.base_coords = {p:(x,y) for p,x,y,_ in boxes}
        self.base_lines = lines
        self.line_items = []
        # Display genuine isolated profiles alongside the current family, not instead of it.
        from compact_workspace_layout import isolated_positions
        extras = [p for p in c.model.people if len(c.owner[p])==1 and p not in subset.people] if self.show_floaters else []
        # Q10J: same initial shelf below the main tree as WS1/WS2. Existing
        # user-placed coordinates and Undo/Redo geometry remain authoritative.
        occupied = [self.manual.get(p,(x,y)) for p,x,y,_ in boxes]
        occupied.extend(self.manual[p] for p in extras if p in self.manual)
        anchors=[(p,*self.manual.get(p,(x,y)),flag) for p,x,y,flag in boxes]
        defaults=isolated_positions(anchors,lines,extras)
        for p in extras:
            if p in self.manual:
                x,y=self.manual[p]
            else:
                x,y=defaults[p]; dx,dy=offset(p); x+=dx; y+=dy
                while any(abs(x-a)<215 and abs(y-b)<100 for a,b in occupied): y+=190
                occupied.append((x,y))
            boxes.append((p,x,y,False))
        if reflow:
            from sandbox_edit_layout import separate_components
            positions={p:self.manual.get(p,(x,y)) for p,x,y,_ in boxes}
            positions, shifts=separate_components(c,positions,old_coords,reflow,
                                                  layout_anchor if layout_anchor in c.ids else c.focal)
            # Rigid translations are applied to the entire component, including
            # hidden profiles, so a later expansion or drag stays coherent.
            for group,dx,dy in shifts:
                for p in group:
                    x,y=self.tree_offsets.get(p,(0,0))
                    self.tree_offsets[p]=(x+dx,y+dy)
            # Keep final positions until an explicit focal/expansion re-layout.
            self.manual.update({p:xy for p,xy in positions.items() if p in reflow})
        for p,x,y,_ in boxes:
            x,y = self.manual.get(p,(x,y))
            if saved_geometry is not None: x,y=saved_geometry[0].get(p,(x,y))
            card = ProfileCard(self,p)
            self.scene.addItem(card)
            card.setPos(x,y)
            self.cards[p] = card
            self.coords[p] = (x,y)
            card.setToolTip(self.label(p))
            text = QGraphicsSimpleTextItem(card)
            metrics = QFontMetrics(text.font())
            text.setText(metrics.elidedText(self.name(p), Qt.TextElideMode.ElideRight, 174)+'\n'+self.dates(p)+f'  [SB {p}]')
            text.setPos(7,8)
            text.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            for direction, dy, symbol in [('up',-22,'▲'),('down',64,'▼'),('siblings',-22,'◀▶')]:
                if p not in c.visible: continue
                arrow = c.sibling_arrow(p) if direction == 'siblings' else c.arrow(p,direction)
                if arrow is None:
                    continue
                expanded, hidden = arrow
                caption = ('−' if expanded else '+')+' '+symbol
                if hidden and not expanded:
                    caption += '  '+str(hidden)
                label = QGraphicsSimpleTextItem(caption)
                width = max(46, label.boundingRect().width()+12)
                button = ClickBox((0,0,width,22), lambda p=p,d=direction:self.toggle(p,d))
                button.setParentItem(card)
                button.setPos(0 if direction=='siblings' else 190-width,dy)
                button.setZValue(2)
                button.setBrush(QBrush(QColor('#dceaf5' if not expanded else '#e7dfc8')))
                button.setPen(QPen(QColor('#245b86'),1))
                label.setParentItem(button)
                label.setPos(6,1)
                label.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                button.setToolTip(('Collapse' if expanded else f'Expand ({hidden} hidden)')+' '+{'up':'ancestors / family','down':'descendants','siblings':'siblings'}[direction])
        if saved_geometry is not None:
            self.base_coords=dict(saved_geometry[1]); self.base_lines=list(saved_geometry[2])
        elif preserve:
            from interactive_family_routes import moved_routes
            routed=moved_routes(subset,self.base_lines,self.base_coords,self.coords)
            # Reuse exact old routes for families with unchanged membership and card positions.
            stable=set()
            if old_model is not None:
                for f,pair in subset.families.items():
                    kids=subset.children[f]; ids={p for p in (*pair,*kids) if p in subset.people}
                    if pair==old_model.families.get(f) and kids==old_model.children.get(f) and all(self.coords.get(p)==old_coords.get(p) for p in ids): stable.add(f)
            self.base_lines=[l for l in routed if l[-1] not in stable]+[l for l in old_lines if l[-1] in stable]
            self.base_coords={p:self.coords[p] for p in subset.people}
        self.refresh_lines()
        # Preserve the available working area across redraws and relationship
        # edits. Extend it before restoring the viewport, not afterwards.
        self.selected = self.selected if self.selected in self.cards else (None if self.cut or saved_geometry is not None else c.focal)
        self.select(self.selected)
        if reset:
            self.expand_bounds()
            self.initial_view()
        else:
            center = old_center
            if old_anchor and anchor in self.coords:
                x,y = self.coords[anchor]
                center = QPointF(old_center.x()+x-old_anchor[0],old_center.y()+y-old_anchor[1])
            self.expand_bounds(center)
            self.view.centerOn(center)
        self.update_status()

    def movable_component(self, p, modifiers):
        """The complete model, never the displayed subset, decides eligibility."""
        if self.controller is None or p not in self.cards or self.cut:
            return set()
        if modifiers & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier):
            return set()
        # Q4: selection for an operation is separate from physical movement.
        # A plain drag moves exactly the connected component of the grabbed
        # profile (even the main tree), never a partial selection.
        return set(self.controller.owner.get(p,()))

    def begin_tree_drag(self, group):
        self.line_timer.stop()
        return (self.edit_snapshot(), set(group), dict(self.coords), list(self.drawn_lines))

    def preview_tree_drag(self, state, dx, dy):
        _, group, origins, lines = state
        # Use the original geometry on every mouse event: no cumulative drift,
        # no re-layout, no connector stretching, and no relationship edits.
        for p in group & origins.keys():
            x,y=origins[p]; pos=(x+dx,y+dy)
            self.cards[p].setPos(*pos); self.coords[p]=pos
        self.base_coords=dict(self.coords)
        self.base_lines=[(x+dx,y+dy,u+dx,v+dy,tags,f)
                         if tags and all(a in group and b in group for a,b,k in tags)
                         else (x,y,u,v,tags,f) for x,y,u,v,tags,f in lines]
        self.refresh_lines()

    def finish_tree_drag(self, state, dx, dy):
        before, group, origins, _ = state
        self.preview_tree_drag(state,dx,dy)
        if abs(dx)+abs(dy)<1e-7:
            return
        # All members share the same displacement, even if not currently shown.
        for p in group:
            x,y=self.tree_offsets.get(p,(0,0)); self.tree_offsets[p]=(x+dx,y+dy)
            if p in self.manual and p not in origins:
                x,y=self.manual[p]; self.manual[p]=(x+dx,y+dy)
        # Freeze the visible arrangement, including unrelated floaters, until
        # the user deliberately requests a new focal layout or expansion.
        self.manual.update(self.coords)
        self.remember_edit(before); self.expand_bounds()

    def schedule_lines(self):
        if not self.line_timer.isActive(): self.line_timer.start(35)

    def expand_bounds(self, center=None):
        self.view.ensure_working_space(center)

    def refresh_lines(self):
        self.line_timer.stop()
        for item in self.line_items: self.scene.removeItem(item)
        self.line_items = []
        c = self.controller
        if not c: return
        subset = self.display_model()
        from interactive_family_routes import moved_routes
        lines = moved_routes(subset,self.base_lines,self.base_coords,self.coords)
        self.drawn_lines=list(lines); self.drawn_model=subset
        # Distinguish marriages of the same person without adding controls.
        # Family IDs, not names or the position of a card, identify each line.
        palette = ('#245b86', '#a45b12', '#36424b', '#007d83', '#734d94', '#a12e46', '#386423')
        conflicts = {}
        for p in sorted(subset.people):
            fs = [f for f in c.down_families[p] if f in subset.families and len(c.families[f]) == 2]
            if len(fs) > 1:
                for f in fs:
                    conflicts.setdefault(f,set()).update(q for q in fs if q != f)
        crossings = routing_crossings(lines)
        gaps = crossing_gaps(lines,crossings)
        for i,j,_,_ in crossings:
            f,g = lines[i][-1],lines[j][-1]
            conflicts.setdefault(f,set()).add(g)
            conflicts.setdefault(g,set()).add(f)
        colours = {}
        for f in sorted(conflicts,key=lambda f:(-len(conflicts[f]),f)):
            used = {colours[q] for q in conflicts[f] if q in colours}
            colours[f] = next((colour for colour in palette if colour not in used),palette[len(colours)%len(palette)])
        for i,segment in enumerate(lines):
            x,y,u,v,tags,f = segment
            if tags:
                colour = colours.get(f, '#795329' if tags[0][2]=='spouse' else '#245b86')
                pen = QPen(QColor(colour),2)
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                names = ' / '.join(self.name(p) for p in c.families[f]) or 'Sibling group (parents not included)'
                for a,b,d,e in visible_strokes(segment,gaps.get(i,())):
                    item = FamilyConnector(self,(a,b,d,e),tags,f,colour)
                    item.setPen(pen); self.scene.addItem(item)
                    item.setToolTip(f'Family {f}: {names} — click to select relationship')
                    self.line_items.append(item)
        self.paint_selection()
    def initial_view(self):
        self.fit()
        # Small trees must fit in their entirety, even on a short window.
        if self.controller and len(self.cards) > 30 and self.view.transform().m11() < .48 and self.controller.focal in self.coords:
            self.view.resetTransform()
            self.view.scale(.55,.55)
            x,y=self.coords[self.controller.focal]
            center=QPointF(x+95,y+32)
            self.expand_bounds(center)
            self.view.centerOn(center)

    def fit(self):
        if self.cards:
            self.view.fitInView(self.scene.itemsBoundingRect().adjusted(-25,-25,25,25), Qt.AspectRatioMode.KeepAspectRatio)
            self.expand_bounds()
