"""Two views of one read-only tree, with shared branch selection."""
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QSplitter,QPushButton,QDialog,QPlainTextEdit,QDialogButtonBox,QFileDialog,QStackedWidget
from PySide6.QtCore import Qt, Signal
from repair_focal_view import RepairTreeView
from branch_selection import inspect_branch
from repair_engine import RepairEngine, RepairError
from safety_information import colour_button
from PySide6.QtWidgets import QMessageBox, QInputDialog
from responsive_layout import ActivePageStack, compact_screen, compact_layout, compact_button

class RepairWorkspace(QWidget):
    mode_changed = Signal(str)
    def __init__(self,model):
        super().__init__(); self.model=model
        self.setStyleSheet("RepairWorkspace {background:#dbe7ef;}")
        self.engine = RepairEngine(model)
        self.repair_marks = []
        self.view_history = []
        self.individual = None
        self.source_family = None
        self.refresh_external = lambda: None
        layout=QVBoxLayout(self)
        # Gen-Y1A: compact workspace chrome on all platforms and screen sizes.
        compact_ui = True
        if compact_ui: compact_layout(layout, 3, 4)
        self.status=QLabel('Select a parental connection in either tree. No database changes.'); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.mode = 'repair'
        mode_row = QHBoxLayout(); mode_row.setSpacing(3)
        self.mode_buttons = {}
        for key, title in [('repair','Repair Mode'), ('sandbox','Sandbox Mode')]:
            button = QPushButton(title)
            button.setStyleSheet('QPushButton { background-color: #e4e7eb; color: #26323c; border: 2px solid #9ca5ad; border-radius: 5px; font-weight: bold; padding: 2px 6px; } QPushButton:hover:!checked { background-color: #f2f4f6; } QPushButton:checked, QPushButton:checked:hover, QPushButton:checked:pressed { background-color: #204f79; color: white; border: 3px solid #e5b83d; } QPushButton:focus:!checked { border: 2px solid #3975a8; }')
            button.setMinimumHeight(28)
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, k=key: self.set_mode(k))
            self.mode_buttons[key] = button
            mode_row.addWidget(button)
        self.mode_buttons['repair'].setChecked(True)
        layout.addLayout(mode_row)
        split=QSplitter(Qt.Orientation.Horizontal); layout.addWidget(split,1)
        self.source=RepairTreeView(model,compact=True,select_link=lambda key: self.select(key, 0))
        self.destination=RepairTreeView(model,compact=True,select_link=lambda key: self.select(key, 1),background="#e4f3ff")
        self.source.enable_ws2_overview("Show all WS1 trees", local_transfer=False)
        self.destination.enable_ws2_overview()
        for title,view in [('Tree Workspace 1',self.source),('Tree Workspace 2',self.destination)]:
            panel=QWidget(); panel.setStyleSheet("background:"+("#e2edf7" if view is self.source else "#e4f3ff")+";"); column=QVBoxLayout(panel); column.setContentsMargins(3,3,3,3); column.setSpacing(3); heading=QLabel(title); heading.setStyleSheet('font-weight:bold;font-size:13px;'); column.addWidget(heading); column.addWidget(view,1); split.addWidget(panel)
        split.setChildrenCollapsible(False); split.setSizes([750,750])
        self.research_groups = None
        self.left_panel = split.widget(0)
        self.original_panel = split.widget(1)
        self.ws2_history = []
        self.ws2_model = None
        self.ws2_view = None
        from independent_repair import IndependentControls
        self.independent_controls = IndependentControls(self)
        self.shared_redo = []
        self.ws2_label = QLabel('WS2 — Editing the same database as in WS1')
        self.ws2_label.setWordWrap(True)
        self.original_panel.layout().insertWidget(1, self.ws2_label)
        target_row = QHBoxLayout()
        if compact_ui: target_row.setSpacing(3)
        for title, action in [('Open a different Database in WS2', self.open_ws2), ('New empty WS2', self.new_ws2), ('Use same Repair Database as in WS1', self.restore_shared_ws2)]:
            button = QPushButton(title); colour_button(button, 'green' if title == 'New empty WS2' else 'blue'); button.clicked.connect(action); target_row.addWidget(button)
            if compact_ui:
                compact_button(button)
                button.setToolTip(title)
        self.original_panel.layout().insertLayout(2, target_row)
        self.ws2_stack = ActivePageStack() if compact_ui else QStackedWidget()
        self.original_panel.layout().removeWidget(self.destination)
        self.ws2_stack.addWidget(self.destination)
        self.original_panel.layout().addWidget(self.ws2_stack, 1)
        self.left_stack = ActivePageStack() if compact_ui else QStackedWidget()
        self.left_panel.setParent(None)
        split.insertWidget(0, self.left_stack)
        self.left_stack.addWidget(self.left_panel)
        self.sandbox_panel = QWidget()
        column = QVBoxLayout(self.sandbox_panel)
        if compact_ui: compact_layout(column, 3, 3)
        from sandbox_board import SandboxBoard
        self.board = SandboxBoard(self.sandbox_panel)
        column.addWidget(self.board, 1)
        # REV011A3P1: Sandbox-only rows collapse during focused navigation.
        research_controls = QWidget(self.sandbox_panel)
        research_row = QHBoxLayout(research_controls)
        research_row.setContentsMargins(0,0,0,0)
        if compact_ui: research_row.setSpacing(3)
        self.import_research = QPushButton('Import spreadsheet…')
        self.import_research.setToolTip('Import research spreadsheet (.xlsx)')
        self.import_research.clicked.connect(lambda: __import__('research_ui').open_research(self))
        self.select_research = QPushButton('Research groups…')
        self.select_research.clicked.connect(lambda: __import__('research_ui').show_groups(self))
        self.select_research.setEnabled(False)
        self.open_sandbox_db = QPushButton('Open database / GEDCOM…')
        self.open_sandbox_db.clicked.connect(self.board.open_db)
        self.open_sandbox_db.setToolTip('Open RootsMagic (.rmtree), Legacy (.fdb) or GEDCOM (.ged) in Sandbox.')
        self.create_template = QPushButton('Create template…')
        self.create_template.setToolTip('Save a blank FTRS Research Spreadsheet Template (.xlsx) to a location you choose')
        self.create_template.clicked.connect(lambda: __import__('research_template').save_template_dialog(self))
        for button in (self.import_research, self.open_sandbox_db, self.select_research, self.create_template):
            colour_button(button, 'blue'); button.setMinimumHeight(26)
            if compact_ui: compact_button(button)
            research_row.addWidget(button)
        column.addWidget(research_controls)
        transfer_controls = QWidget(self.sandbox_panel)
        transfer_row = QHBoxLayout(transfer_controls)
        transfer_row.setContentsMargins(0,0,0,0)
        if compact_ui: transfer_row.setSpacing(3)
        # Q5: one transfer row for both the research and interactive boards.
        for title, action, colour in [('Select connected tree', self.select_little_tree, 'blue'), ('Copy selected tree to WS2 →', self.transfer_little_tree, 'green'), ('Delete selected tree', self.delete_selected_tree, 'red'), ('← Undo WS2 copy', self.undo_ws2_transfer, 'amber')]:
            button = QPushButton(title); colour_button(button, colour); button.clicked.connect(action); transfer_row.addWidget(button)
            if compact_ui: compact_button(button)
            if action == self.select_little_tree: self.research_select_tree = button
            if action == self.transfer_little_tree: button.setToolTip('Copy the entire highlighted tree, including hidden relatives; Sandbox stays intact.')
            if action == self.delete_selected_tree: button.setToolTip('Delete only the highlighted connected tree from Sandbox; confirmation and Sandbox Undo.')
        column.addWidget(transfer_controls)
        def show_sandbox_edit_rows(focused):
            research_controls.setVisible(not focused)
            self.research_select_tree.setVisible(not focused)
            transfer_controls.setVisible(True)
            column.activate()
        self.board.focused_changed.connect(show_sandbox_edit_rows)
        self.left_stack.addWidget(self.sandbox_panel)
        split.setSizes([750,750])
        # REV010D1 — matching per-workspace repair controls.
        self.ws1_controls = QWidget(self.left_panel)
        self.ws2_controls = QWidget(self.original_panel)
        self.left_panel.layout().addWidget(self.ws1_controls)
        self.original_panel.layout().addWidget(self.ws2_controls)
        self.repair_controls = []
        self.direction_buttons = []
        def compact(row, title, action, colour, tooltip=None):
            button = QPushButton(title)
            colour_button(button, colour)
            button.setMinimumHeight(28)
            button.setMinimumWidth(0)
            font = button.font(); font.setPointSize(9); button.setFont(font)
            button.setToolTip(tooltip or title)
            if action is None:
                button.setEnabled(False)
                button.setToolTip((tooltip or title) + ' — not implemented yet')
            else:
                button.clicked.connect(action)
            from PySide6.QtWidgets import QSizePolicy
            if compact_ui:
                compact_button(button)
                button.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
                button.setMinimumHeight(max(28, button.sizeHint().height()))
            else:
                button.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
                button.setFixedHeight(28)
            if title in ('↶', '↷'):
                button.setFixedSize(28, 28)
                row.addWidget(button)
            else:
                row.addWidget(button, 1)
            return button
        for side, panel in enumerate((self.ws1_controls, self.ws2_controls)):
            column = QVBoxLayout(panel); column.setContentsMargins(0,0,0,0); column.setSpacing(2)
            row = QHBoxLayout(); row.setSpacing(3); column.addLayout(row)
            def action_for(action, side=side):
                return lambda checked=False: self.repair_button(side,action)
            review=compact(row,'Review',action_for('Review'),'blue','Review selected branch and external connections')
            if side==0: self.details=review
            compact(row,'Clear',action_for('Clear'),'blue','Clear selection')
            compact(row,'Select person',action_for('Select person'),'blue')
            compact(row,'↶',action_for('Undo'),'amber','Undo repair')
            compact(row,'↷',action_for('Redo'),'amber','Redo repair')
            row = QHBoxLayout(); row.setSpacing(3); column.addLayout(row)
            for title, colour in [('Move person','green'), ('Move branch','green'), ('Delete person','red'), ('Delete branch','red')]:
                button=compact(row, ('← ' if side==1 and title.startswith('Move') else '')+title,action_for(title),colour)
                if side==0 and title.startswith('Move'): self.direction_buttons.append((button,title))
            row = QHBoxLayout(); row.setSpacing(3); column.addLayout(row)
            for title in ('Copy person','Copy branch'):
                button=compact(row,title+' →' if side==0 else '← '+title,action_for(title),'green')
                if side==0: self.repair_controls.append(button)
        # Q10K: no disabled placeholders in Repair Mode. Every displayed
        # action is routed to its actual workspace, including independent WS2.
        self.clear()
        self.set_mode('repair')

    def set_mode(self, mode):
        if mode not in self.mode_buttons:
            return
        if getattr(self, 'research_dialog', None) and mode != self.mode:
            self.research_dialog.close()
        if self.mode == 'repair' and mode == 'sandbox':
            self._repair_status = self.status.text()
        self.mode = mode
        for key, button in self.mode_buttons.items():
            button.setChecked(key == mode)
        self.left_stack.setCurrentWidget(self.left_panel if mode == 'repair' else self.sandbox_panel)
        independent = self.ws2_model is not None
        self.ws1_controls.setVisible(mode == 'repair')
        self.ws2_controls.setVisible(mode == 'repair' and independent)
        for button in self.repair_controls:
            button.setVisible(mode == 'repair' and independent)
        for button, title in self.direction_buttons:
            button.setText(title + (' →' if independent else ''))
            button.setEnabled(True)
        self.details.setEnabled(True)
        if mode == 'sandbox':
            self.destination.select_link = self.destination.inspect_connection
            self.status.setText('Sandbox — build independently. WS2 stays visible; repair controls in Repair Mode.')
        else:
            self.destination.select_link = lambda key: self.select(key, 1)
            self.destination.selection_state = (None,set()) if independent else (self.key,self.people)
            self.destination.highlight_selection(*self.destination.selection_state)
            self.status.setText(getattr(self, '_repair_status', self.status.text()))
        if independent:
            self.ws2_view.select_link = (lambda key: self.select(key,1)) if mode=='repair' else self.ws2_view.inspect_connection
            # Do not apply independent WS2 IDs to the hidden shared view.
            self.destination.selection_state=(None,set())
            self.destination.highlight_selection(None,set())
            self.status.setText('Independent WS2 — both working databases editable in Repair Mode. Transfers are in memory. Use SAVE / EXPORT to write a new file; check output limitations.')
        self.mode_changed.emit(mode)

    def repair_button(self,side,action):
        if self.mode!='repair': return
        try:
            if self.ws2_model is not None:
                control=self.independent_controls
                if action=='Clear': return self.clear()
                if action=='Select person': return control.individual(side)
                if action=='Review': return control.review(side)
                if action in ('Undo','Redo'): return control.history_action(redo=action=='Redo')
                return control.operate(side,action)
            if action=='Review' and self.key is None:
                if self.individual in self.model.people:
                    QMessageBox.information(self,'Review individual',self.individual_report(self.individual)); return
                raise RepairError('Select a parental connector or individual first.')
            if action=='Undo': return self.shared_history_action(False)
            if action=='Redo': return self.shared_history_action(True)
            handler={'Review':self.review,'Clear':self.clear,'Select person':self.select_individual,
                     'Move person':self.move_individual,'Move branch':self.move_branch,
                     'Delete person':self.delete_individual,'Delete branch':self.delete_branch}.get(action)
            if handler:
                before=len(self.engine.history)
                result=handler()
                if len(self.engine.history)!=before: self.shared_redo.clear()
                return result
            raise RepairError('The two workspaces already share the same working database.')
        except Exception as exc:
            QMessageBox.warning(self,action,str(exc))

    def shared_history_action(self,redo):
        # Shared Undo is the proven routine; save the complete pre-Undo state
        # for Redo only while the restored genealogy and history still match.
        if not redo:
            state=(self.engine.snapshot(),list(self.engine.history),list(self.repair_marks),list(self.view_history),self.capture_views())
            self.undo_repair()
            if len(self.engine.history)<len(state[1]):
                self.shared_redo.append((self.engine.snapshot(),list(self.engine.history),state))
            return
        if not self.shared_redo: raise RepairError('No repair to redo.')
        expected,history,state=self.shared_redo[-1]
        if self.engine.snapshot()!=expected or self.engine.history!=history:
            self.shared_redo.clear(); raise RepairError('New repairs have changed the working tree. No redo available.')
        before=(self.engine.snapshot(),list(self.engine.history),list(self.repair_marks),list(self.view_history),self.capture_views())
        def restore(s):
            self.engine.restore(s[0]); self.engine.history[:]=s[1]; self.repair_marks[:]=s[2]; self.view_history[:]=s[3]
            self.refresh_after_repair('Redo',restore=s[4])
        try: restore(state)
        except Exception: restore(before); raise
        self.shared_redo.pop()

    def export_gedcom(self, side=None):
        from gedcom_export_ui import export_dialog
        export_dialog(self, side)

    def select_little_tree(self):
        if self.board._focus_active: return self.board.focus_panel.select_tree()
        try:
            ids,group=self.board.little_tree_scope()
        except ValueError as exc:
            return self.board.warn(str(exc))
        self.board.highlight_tree(ids,group)
        self.status.setText(f'Selected little tree: {len(ids)} profiles. No database changes.')

    def delete_selected_tree(self):
        from copy import deepcopy
        from floating_transfer import family_scope
        board = self.board
        if board._focus_active:
            panel = board.focus_panel
            c = panel.controller
            ids = set(panel.tree_selection)
            if not c or not ids or c.owner.get(min(ids)) != ids:
                return board.warn('Use Select connected tree to highlight exactly one connected tree first.')
            try:
                groups = family_scope(c.model, ids)
                if not panel.confirm('Delete selected tree', f'Delete the complete selected Sandbox tree: {len(ids)} profiles and {len(groups)} families, including hidden relatives?\n'+panel.describe(ids)+'\nOnly Sandbox changes. Other trees and WS2 remain intact. Sandbox Undo restores the tree.'):
                    return
                m = deepcopy(c.model)
                for p in ids: del m.people[p]
                for f in groups:
                    del m.families[f]; m.children.pop(f,None)
                panel.commit_relationship(m)
            except Exception as exc: board.warn(str(exc))
            return
        if board.pending_move or board.branch_people:
            return board.warn('Cancel branch selection first.')
        ids = set(board.highlighted_tree)
        if not ids or ids != set(board.selected()) or ids != board.movement_component(min(ids)) or not ids <= board.records.keys():
            return board.warn('Use Select connected tree to highlight exactly one connected tree first.')
        if QMessageBox.question(self,'Delete selected tree',f'Delete all {len(ids)} profiles in the highlighted research tree and their relationships?\nOnly Sandbox changes. Other trees and WS2 remain intact. Sandbox Undo restores the tree.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes: return
        board.remember(); pos=board.positions()
        board.links={l for l in board.links if not ids.intersection(l[:2])}
        board.records={p:r for p,r in board.records.items() if p not in ids}
        board.render(pos)

    def transfer_little_tree(self):
        from floating_transfer import plan, copy_tree, family_scope, copy_family_tree
        if self.board._focus_active:
            panel = self.board.focus_panel
            c = panel.controller
            ids = set(panel.tree_selection)
            if not c or not ids or c.owner.get(min(ids)) != ids:
                return self.board.warn('Use Select connected tree to highlight exactly one connected tree first.')
            try:
                groups = family_scope(c.model, ids)
                roots = sorted(ids - {p for pair,kids in groups.values() for p in kids})
                head = roots[0] if roots else min(ids)
                candidate, focal = copy_family_tree(self.model if self.ws2_model is None else self.ws2_model,c.model,self.board.records,ids,head)
                self.commit_sandbox_copy(candidate,focal,ids,groups)
            except Exception as exc: self.board.warn(str(exc))
            return
        if self.board.pending_move or self.board.branch_people:
            return self.board.warn("Cancel branch selection before copying a complete little tree.")
        selected = self.board.selected()
        if not selected: return self.board.warn('Select a little tree first.')
        try:
            try:
                ids, groups = plan(self.board.records, self.board.links, selected[0])
            except ValueError as exc:
                if 'two parents' not in str(exc).lower(): raise
                details=[]
                from sandbox_layout import component
                scope=component(selected[0],self.board.links)
                for p in sorted(scope):
                    parents={a for a,b,k in self.board.links if b==p and k=='parent'}
                    if len(parents)>2:
                        details.append(self.board.records[p]['Name']+': '+', '.join(self.board.records[a]['Name'] for a in sorted(parents)))
                raise ValueError(str(exc)+'\n\n'+('\n'.join(details) or 'No flattened parent count above two found. Inspect transfer validation.')+'\nNo relationships changed.') from exc
            if set(selected) != ids or set(self.board.highlighted_tree) != ids: raise ValueError('Use Select connected tree to highlight exactly one complete tree.')
            roots = sorted(ids - {b for a,b,k in self.board.links if k=='parent' and a in ids})
            head = roots[0] if roots else selected[0]
            candidate, focal = copy_tree(self.model if self.ws2_model is None else self.ws2_model, self.board.records, self.board.links, head)
            self.commit_sandbox_copy(candidate,focal,ids,groups)
        except Exception as exc:
            self.board.warn(str(exc))

    def commit_sandbox_copy(self,candidate,focal,ids,groups):
        if QMessageBox.question(self,'Floating transfer',f'Copy {len(ids)} profiles and {len(groups)} families into WS2 as an unattached tree? Sandbox remains intact. In memory only. Undo WS2 copy is available.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes: return
        # REV010C2: shared copies participate in the ordinary repair undo stack.
        if self.ws2_model is None:
            before = self.engine.snapshot()
            errors = self.engine.integrity_errors()
            states = self.capture_views()
            try:
                for field in self.engine.FIELDS + ('profile_places', 'transferred_records'):
                    setattr(self.model, field, getattr(candidate, field))
                self.engine.commit(before, errors, 'Copy Sandbox tree to WS2')
            except Exception:
                self.engine.restore(before)
                raise
            self.shared_redo.clear()
            self.view_history.append(states)
            self.repair_marks.append(None)
            try:
                self.clear()
                # REV010C4: refresh search without changing the current tree view.
                self.source.refresh_after_floating_copy()
                self.destination.reveal_new_transfer(focal)
                self.refresh_external()
            except Exception as exc:
                self.engine.restore(before)
                self.engine.history.pop(); self.view_history.pop(); self.repair_marks.pop()
                for view, state in zip((self.source, self.destination), states):
                    try:
                        view.restore_view(state)
                        view.finish_transfer_redraw()
                    except Exception: pass
                try: self.refresh_external()
                except Exception: pass
                raise RuntimeError('Copy rolled back after a WS2 display error: '+str(exc)) from exc
            self.status.setText(f'Copied {len(ids)} profiles into shared working database. WS2 now has {len(self.model.people)} profiles. In memory only.')
            return
        self.independent_controls.commit(0,self.model,candidate,'Copy Sandbox tree to WS2',(1,focal,set(candidate.people)-set(self.ws2_model.people)))
        self.status.setText(f'Floating transfer complete: {len(ids)} profiles, {len(groups)} families. WS2 now has {len(candidate.people)} profiles. In memory only.')

    def _display_transfer_model(self, model, focal):
        # Keep the existing widget, search filters, navigation and zoom.
        self.ws2_model = model
        self.ws2_view.model = model
        self.ws2_view.refresh_after_floating_copy(fallback=focal)

    def undo_ws2_transfer(self):
        if self.ws2_model is None:
            if not self.engine.history or self.engine.history[-1][0] != 'Copy Sandbox tree to WS2':
                return self.board.warn('The latest shared repair is not a Sandbox copy. Undo later repairs in Repair Mode first.')
            return self.undo_repair()
        try: return self.independent_controls.history_action(sandbox=True)
        except Exception as exc: self.board.warn(str(exc))

    def can_save_repair(self):
        return self.mode == 'repair' and self.ws2_model is None

    def _replace_ws2(self, model, label):
        if self.ws2_model is not None and QMessageBox.question(self, 'Replace WS2', 'Discard the current independent WS2 working copy? WS1 edits (including removals from cross-database moves) will remain. Save the desired WS2 working tree or undo paired moves first. The independent Undo/Redo history will be cleared.') != QMessageBox.StandardButton.Yes:
            return
        self.ws2_history.clear()
        self.independent_controls.undo.clear(); self.independent_controls.redo.clear(); self.shared_redo.clear()
        self.clear()
        view = RepairTreeView(model, compact=True, select_link=lambda key: self.select(key,1), background='#e4f3ff')
        view.enable_ws2_overview()
        if self.ws2_view is not None:
            self.ws2_stack.removeWidget(self.ws2_view)
            self.ws2_view.deleteLater()
        self.ws2_model = model
        self.ws2_view = view
        self.ws2_stack.addWidget(view)
        self.ws2_stack.setCurrentWidget(view)
        self.ws2_label.setText(label + ' — independent in-memory copy')
        view.open_initial_tree()
        self.set_mode(self.mode)

    def open_ws2(self):
        from tree_model import TreeModel
        from pathlib import Path
        filename, _ = QFileDialog.getOpenFileName(self, 'Open independent WS2 database', '', 'Genealogy files (*.rmtree *.fdb *.ged);;RootsMagic (*.rmtree);;Legacy (*.fdb);;GEDCOM (*.ged)')
        if not filename:
            return
        try:
            model = TreeModel(filename)
            self._replace_ws2(model, Path(filename).name)
        except Exception as exc:
            QMessageBox.warning(self, 'Cannot open WS2', str(exc))

    def new_ws2(self):
        from tree_model import TreeModel
        self._replace_ws2(TreeModel.empty(), 'New empty WS2')

    def restore_shared_ws2(self):
        if self.ws2_model is None:
            return
        if QMessageBox.question(self, 'Return to shared repair', 'Discard the independent WS2 working copy and restore the shared repair database? WS1 edits (including removals from cross-database moves) will remain. Save WS2 or undo paired moves first. The independent Undo/Redo history will be cleared.') != QMessageBox.StandardButton.Yes:
            return
        self.ws2_stack.setCurrentWidget(self.destination)
        self.ws2_stack.removeWidget(self.ws2_view)
        self.ws2_view.deleteLater()
        self.ws2_history.clear()
        self.ws2_view = None
        self.ws2_model = None
        self.independent_controls.undo.clear(); self.independent_controls.redo.clear(); self.shared_redo.clear()
        self.clear()
        self.ws2_label.setText('WS2 — Editing the same database as in WS1')
        # Rebind the hidden shared destination to the live graph before showing it.
        self.destination.refresh_after_floating_copy()
        self.set_mode(self.mode)

    def show_research(self, model, title):
        self.set_mode('sandbox')
        self.board.import_model(model, title)

    def end_research(self):
        self.set_mode('repair')

    def select(self,key,side=0):
        if self.mode != 'repair':return
        if self.ws2_model is not None:
            try: return self.independent_controls.select(key,side)
            except (ValueError,KeyError) as exc:
                self.clear(); QMessageBox.warning(self,'Selection conflict',str(exc)); return
        family, person = key
        if person is None:
            try:
                roots, people, warnings = self.engine.junction_plan(family)
            except RepairError as exc:
                self.clear()
                QMessageBox.warning(self, 'Selection conflict', str(exc))
                return
            if not any(self.model.families[family]):
                description = f'Detached sibling group #{family}: all {len(roots)} siblings and their descending branches'
            else:
                description = f'Family #{family}: all {len(roots)} children and their descending branches'
        else:
            people, warnings = inspect_branch(self.model, family, person)
            description = f'{self.model.people[person][0]} (ID {person}), parental family #{family}'
        self.clear()
        self.incision_side = side
        self.people, self.warnings, self.key = people, warnings, key
        for view in (self.source,self.destination):
            view.selection_state=(key,people); view.highlight_selection(*view.selection_state)
        self.status.setText(f'Selected: {description} — {len(people)} people; {len(warnings)} external family connections to review.')
        self.details.setEnabled(True)
    def clear(self):
        self.incision_side = 0
        self.individual = None
        self.source_family = None
        self.key=None; self.people=set(); self.warnings=[]
        for view in (self.source,self.destination,self.ws2_view):
            if view is None: continue
            view.clear_transfer_highlight()
            view.selection_state=(None,set()); view.highlight_selection(*view.selection_state)
        self.status.setText('Select a parental connection in either tree. No database changes.'); self.details.setEnabled(True)
    def person_label(self, p):
        if not p:
            return 'Unknown / not recorded'
        name, dates = self.model.people.get(p, ('Unknown', ''))
        return f'{name} ({dates}) — ID {p}'

    def review(self):
        if self.key is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('Branch selection review')
        dialog.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        dialog.resize(900, 620)
        layout = QVBoxLayout(dialog)
        summary = QLabel(self.status.text())
        summary.setWordWrap(True)
        layout.addWidget(summary)
        report = QPlainTextEdit()
        report.setReadOnly(True)
        lines = ['EXTERNAL FAMILY CONNECTIONS', 'Review these relationships before deciding whether to proceed.', '']
        if not self.warnings:
            lines.append('No external family connections identified by the current selection routine.')
        for f in sorted({f for _, f in self.warnings}):
            father, mother = self.model.families.get(f, (0, 0))
            children = self.model.children.get(f, [])
            lines.append(f'Family #{f}')
            for p in sorted({p for p, family in self.warnings if family == f}):
                role = 'child' if p in children else 'parent / partner'
                lines.append(f'  Connection: {self.person_label(p)} — {role}')
            for role, p in [('Father', father), ('Mother', mother)] + [('Child', p) for p in children]:
                state = ' [selected]' if p in self.people else ' [outside selection]' if p else ''
                lines.append(f'  {role}: {self.person_label(p)}{state}')
            lines.append('')
        lines.extend(['', f'SELECTED PEOPLE ({len(self.people)})', ''])
        lines.extend(self.person_label(p) for p in sorted(self.people))
        report.setPlainText('\n'.join(lines))
        layout.addWidget(report, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        buttons.accepted.connect(dialog.accept)
        layout.addWidget(buttons)
        dialog.exec()


    def select_individual(self):
        person = self.source.focal

        if person not in self.model.people:
            QMessageBox.information(
                self, 'Select individual',
                'Locate an individual in Tree Workspace 1 first.'
            )
            return

        self.clear()
        self.individual = person

        families = self.model.parent_families(person)

        if len(families) == 1:
            self.source_family = families[0]

        elif len(families) > 1:
            options = [
                self.family_label(f) for f in families
            ]

            choice, ok = QInputDialog.getItem(
                self, 'Existing parental connection',
                'Select the connection to move:',
                options, 0, False
            )

            if ok:
                self.source_family = families[
                    options.index(choice)
                ]

        self.people = {person}

        for view in (self.source, self.destination):
            view.selection_state = (None, {person})
            view.highlight_selection(*view.selection_state)

        self.status.setText(
            'INDIVIDUAL ONLY: ' + self.person_label(person)
            + ' — selected; no database changes.'
        )

    def family_label(self, family):
        a, b = self.model.families[family]
        if not a and not b and self.model.children.get(family):
            return f'Family #{family}: detached sibling group (no recorded parents)'

        return (
            f'Family #{family}: '
            f'{self.person_label(a)} / '
            f'{self.person_label(b)}'
        )

    def individual_report(self, person):
        connections = self.engine.connections(person)

        lines = [self.person_label(person), '']

        for title, families in (
            ('Parental families', connections['parental']),
            ('Partner / child families', connections['partner'])
        ):
            lines.append(title + ':')

            if not families:
                lines.append('  None recorded')

            for family in families:
                lines.append(self.family_label(family))

                for child in self.model.children.get(family, []):
                    lines.append(
                        '  Child: ' + self.person_label(child)
                    )

            lines.append('')

        return '\n'.join(lines)

    def confirm_repair(self, title, report):
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.resize(800, 600)

        layout = QVBoxLayout(dialog)

        details = QPlainTextEdit()
        details.setReadOnly(True)
        details.setPlainText(report)
        layout.addWidget(details)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )

        buttons.button(
            QDialogButtonBox.StandardButton.Ok
        ).setText('Apply repair')

        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)

        layout.addWidget(buttons)

        return bool(dialog.exec())

    def move_individual(self):
        self._move(False)

    def move_branch(self):
        self._move(True)

    def _move(self, branch):
        if self.ws2_model is not None:
            QMessageBox.information(self, "Independent WS2", "Cross-database moves are not yet supported. No changes made.")
            return
        if branch and self.key is not None and self.key[1] is None:
            return self.repair_junction(True)
        if self.key is not None and self.key[1] is None:
            QMessageBox.information(self, 'Family junction selection', 'Use Move branch or Delete branch for this selection.')
            return
        title = 'Move branch' if branch else 'Move individual'
        person = self.individual
        source = self.source_family
        if branch and self.key is not None:
            source, person = self.key

        if person not in self.model.people:
            QMessageBox.information(
                self, title,
                'Select an individual in Workspace 1 first.'
            )
            return

        try:
            self.engine.check_move(person, branch)
        except RepairError as exc:
            QMessageBox.information(self, 'Move restriction', str(exc))
            return

        target = self.other_view().focal

        if target not in self.model.people:
            QMessageBox.information(
                self, title,
                'Locate a destination parent in the opposite workspace.'
            )
            return

        families = self.model.own_families(target)

        if not families:
            QMessageBox.information(
                self, title,
                'Destination person has no existing family.'
            )
            return

        if (
            self.model.parent_families(person)
            and source is None
        ):
            QMessageBox.warning(
                self, title,
                'Select the individual again and choose '
                'the source parental connection.'
            )
            return

        options = [self.family_label(f) for f in families]

        choice, ok = QInputDialog.getItem(
            self, 'Destination family',
            'Select the destination parental family:',
            options, 0, False
        )

        if not ok:
            return

        destination = families[options.index(choice)]

        report = self.individual_report(person)

        report += '\nMOVE PROPOSAL\n'

        if source is not None:
            report += (
                'Remove connection: '
                + self.family_label(source)
                + '\n'
            )

        report += (
            'Add connection: '
            + self.family_label(destination)
            + '\n\n'
            'Person ID and other relationships retained.\n'
            'Source database remains unchanged.'
        )

        if branch:
            try:
                people, warnings = self.engine.branch_plan(person, source)
            except (RepairError, ValueError) as exc:
                QMessageBox.warning(self, 'Move rejected', str(exc))
                return
            report += '\n\nBRANCH MEMBERS (relationships retained)\n'
            report += '\n'.join(self.person_label(p) for p in sorted(people))
            report += '\n\nEXTERNAL CONNECTIONS (retained)\n'
            report += '\n'.join(self.person_label(p) + ' — ' + self.family_label(f)
                                for p, f in warnings) or 'None identified.'
        if not self.confirm_repair('Review ' + title.lower(), report):
            return

        try:
            action = self.engine.move_branch if branch else self.engine.move_individual
            anchor = self.original_family_anchor(person, source)
            states = self.capture_views()
            result = action(person, source, destination)
            self.record_mark(person, source, destination, branch)
            self.view_history.append(states)
            self.repair_marks[-1]["side"] = self.incision_side
            self.refresh_after_repair(result, anchor)

        except RepairError as exc:
            QMessageBox.warning(
                self, 'Move rejected', str(exc)
            )

    def delete_individual(self):
        if self.key is not None and self.key[1] is None:
            QMessageBox.information(self, 'Family junction selection', 'Use Move branch or Delete branch for this selection.')
            return
        person = self.individual

        if person not in self.model.people:
            QMessageBox.information(
                self, 'Delete individual',
                'Select an individual in Workspace 1 first.'
            )
            return

        try:
            self.engine.check_individual_deletion(person)
        except RepairError as exc:
            QMessageBox.information(
                self, 'Deletion restriction', str(exc)
            )
            return

        report = self.individual_report(person)

        report += (
            '\nDELETE PROPOSAL\n'
            'Remove this individual only.\n'
            'Remove their parental connections.\n'
            'Remove their references as parent or partner.\n'
            'Retain all other individuals and family records.\n'
            'Source database remains unchanged.'
        )

        if not self.confirm_repair('Review deletion', report):
            return

        try:
            anchor = self.original_family_anchor(
                person, self.source_family
            )
            states = self.capture_views()
            result = self.engine.delete_individual(person)
            self.record_mark(person, self.source_family, None, False)
            self.view_history.append(states)
            self.repair_marks[-1]["side"] = self.incision_side
            self.refresh_after_repair(result, anchor)

        except RepairError as exc:
            QMessageBox.warning(
                self, 'Deletion rejected', str(exc)
            )

    def delete_branch(self):
        if self.key is not None and self.key[1] is None:
            return self.repair_junction(False)
        family = None

        if self.key is not None:
            family, person = self.key
        else:
            person = self.individual

        if person not in self.model.people:
            QMessageBox.information(
                self, "Delete branch",
                "Select a branch connection or its root "
                "individual first."
            )
            return

        try:
            people, warnings = self.engine.branch_plan(
                person, family
            )
        except RepairError as exc:
            QMessageBox.information(
                self, "Deletion restriction", str(exc)
            )
            return

        lines = [
            "DELETE ENTIRE DESCENDING BRANCH",
            "",
            "Branch root: " + self.person_label(person),
            f"Individuals to delete: {len(people)}",
            "",
            "EXTERNAL FAMILY CONNECTIONS",
            ""
        ]

        if not warnings:
            lines.append("None identified.")

        for f in sorted({f for _, f in warnings}):
            lines.append(self.family_label(f))

            for p in self.model.families[f]:
                if p:
                    state = (
                        "DELETE" if p in people else "RETAIN"
                    )
                    lines.append(
                        f"  {state}: " + self.person_label(p)
                    )

            for p in self.model.children.get(f, []):
                state = (
                    "DELETE" if p in people else "RETAIN"
                )
                lines.append(
                    f"  Child — {state}: "
                    + self.person_label(p)
                )

            lines.append("")

        lines.extend([
            "",
            "IMPORTANT",
            "Shared individuals selected for deletion will "
            "also disappear from their external relationships.",
            "People outside the selected scope will be retained.",
            "Their connections to deleted people will be removed.",
            "No additional branches will be automatically selected.",
            "",
            "Cancel if these relationships need investigation.",
            "",
            "COMPLETE LIST OF PEOPLE TO DELETE",
            ""
        ])

        lines.extend(
            self.person_label(p) for p in sorted(people)
        )

        lines.extend([
            "",
            "Pending repair — source database unchanged."
        ])

        for view in (self.source, self.destination):
            view.selection_state = (self.key, people)
            view.highlight_selection(*view.selection_state)

        if not self.confirm_repair(
            "Review branch deletion", "\n".join(lines)
        ):
            return

        try:
            anchor = self.original_family_anchor(
                person, family if family is not None
                else self.source_family
            )
            states = self.capture_views()
            result = self.engine.delete_branch(
                person, family, people
            )
            self.record_mark(person, family if family is not None else self.source_family, None, True)
            self.view_history.append(states)
            self.repair_marks[-1]["side"] = self.incision_side
            self.refresh_after_repair(result, anchor)
        except RepairError as exc:
            QMessageBox.warning(
                self, "Deletion rejected", str(exc)
            )

    def repair_junction(self, moving):
        source = self.key[0]
        try:
            roots, people, warnings = self.engine.junction_plan(source)
            if people != self.people:
                raise RepairError('Selection changed; select again.')
            destination = None
            if moving:
                target = self.other_view().focal
                families = self.model.own_families(target) if target in self.model.people else []
                if not families:
                    raise RepairError('Locate a destination parent in the opposite workspace.')
                options = [self.family_label(f) for f in families]
                choice, ok = QInputDialog.getItem(self, 'Destination family', 'Select destination:', options, 0, False)
                if not ok:
                    return
                destination = families[options.index(choice)]
            lines = ['MOVE FAMILY JUNCTION' if moving else 'DELETE FAMILY JUNCTION', self.family_label(source), f'{len(roots)} roots; {len(people)} selected people', '']
            if moving:
                lines += ['Destination: ' + self.family_label(destination), 'Only the listed roots change parental connection. Other relationships and IDs remain intact.']
            else:
                lines += ['All selected people will be deleted, including their references in external families. Outside individuals remain.']
            lines += ['', 'ROOTS'] + [self.person_label(p) for p in roots]
            lines += ['', 'EXTERNAL CONNECTIONS']
            for f in sorted({f for _, f in warnings}):
                lines.append(self.family_label(f))
                for p in dict.fromkeys((*self.model.families[f], *self.model.children.get(f, []))):
                    if p:
                        lines.append(('  SELECTED: ' if p in people else '  OUTSIDE: ') + self.person_label(p))
            if not warnings:
                lines.append('None identified.')
            lines += ['', 'COMPLETE SELECTION'] + [self.person_label(p) for p in sorted(people)]
            lines += ['', 'Pending repair — source database unchanged.']
            if not self.confirm_repair('Review family junction repair', '\n'.join(lines)):
                return
            anchor = self.original_family_anchor(roots[0], source)
            states = self.capture_views()
            result = self.engine.repair_junction(source, destination, roots, people, warnings)
            self.repair_marks.append(dict(person=roots[0], roots=roots, name=f'{len(roots)} branches / {len(people)} people', departures={source}, destination=destination, members=people, branch=True, parents={source: self.engine.history[-1][1]['families'][source]}))
            if moving and self.other_view().below.value() < 1:
                self.other_view().below.setValue(1)
            self.view_history.append(states)
            self.repair_marks[-1]["side"] = self.incision_side
            self.refresh_after_repair(result, anchor)
        except RepairError as exc:
            QMessageBox.warning(self, 'Repair rejected', str(exc))

    def undo_repair(self):
        try:
            floating = bool(self.engine.history and self.engine.history[-1][0] == 'Copy Sandbox tree to WS2')
            result = self.engine.undo()
            if floating:
                if self.repair_marks: self.repair_marks.pop()
                states = self.view_history.pop()
                self.clear()
                for view, state in zip((self.source, self.destination), states):
                    view.restore_view(state)
                    view.finish_transfer_redraw()
                self.refresh_external()
                self.status.setText(f'WS2 transfer undone. {len(self.model.people)} profiles remain. Sandbox unchanged.')
                return
            if self.repair_marks: self.repair_marks.pop()
            self.refresh_after_repair(result, restore=self.view_history.pop())

        except RepairError as exc:
            QMessageBox.information(
                self, 'Undo repair', str(exc)
            )

    def record_mark(self, person, source, destination, branch):
        from repair_visualisation import make_mark
        before = self.engine.history[-1][1]
        self.repair_marks.append(make_mark(self.model, before, person, source, destination, branch))

    def original_family_anchor(self, person, family=None):
        if family is None:
            families = self.model.parent_families(person)
            if len(families) == 1:
                family = families[0]

        if family is not None:
            for parent in self.model.families.get(family, ()):
                if parent and parent != person:
                    if parent in self.model.people:
                        return parent

        return None

    def other_view(self):
        return (self.destination, self.source)[self.incision_side]

    def capture_views(self):
        return [v.capture_view() for v in (self.source, self.destination)]

    def refresh_after_repair(self, result, source_anchor=None, restore=None):
        side = self.incision_side
        states = restore if restore is not None else self.view_history[-1]
        self.clear()
        from repair_visualisation import visible_departure_marks
        visible_departures = visible_departure_marks(self.repair_marks)
        for i, view in enumerate((self.source, self.destination)):
            departures = tuple(m for m in visible_departures if m['side'] == i)
            arrivals = tuple(m for m in self.repair_marks if m is not None and m['side'] != i and m['destination'] is not None)
            view.repair_mark = (departures + arrivals, 'both')
            view.departure_marks = departures
            view.arrival_marks = arrivals
            state = dict(states[i])
            if restore is None and i == side and source_anchor in self.model.people:
                state.update(focal=source_anchor, offset=(0, 0), collapsed=set(), below=max(1,state['below']))
                state['scale'] = max(0.65, min(1.0, state['scale']))
            elif restore is None and i != side and self.repair_marks[-1]['destination'] is not None:
                state['below'] = max(1,state['below'])
            view.restore_view(state)

        self.refresh_external()

        self.status.setText(
            result + ' — Working tree updated. '
            'Native database unchanged. '
            f'Pending repairs: {len(self.engine.history)}'
        )
