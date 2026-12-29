"""Q10K: independent repair workspaces, using the common in-memory model.
Cross-database operations transfer the represented genealogy, not native tables.
Never write an input file, invent parents or silently remove external links.
"""
from copy import deepcopy
from repair_engine import RepairEngine, RepairError
from branch_selection import inspect_branch, inspect_junction
from gedcom_export import profile, scope_families, LIMITATION


def plan(source, key, person, branch):
    if branch and key is not None and key[1] is None:
        f=key[0]; roots,ids,_=inspect_junction(source,f)
    else:
        if key is not None:
            f,p=key
        else:
            p=person; f=None
        if p not in source.people: raise RepairError('Select a profile or parental connector in the source workspace first.')
        if not branch:
            if key is not None and key[1] is None: raise RepairError('Select a single profile for this operation.')
            roots=(p,); ids={p}
        else:
            roots=(p,); ids,_=inspect_branch(source,f,p)
    if not set(roots)<=ids: raise RepairError('Invalid selection.')
    groups,boundary=scope_families(source,ids,False)
    # A selected parental incision may be omitted, but no other boundary
    # may be silently severed by Move. With no incision, infer only the
    # unique parental family of the selected root, never a different one.
    if f is None and len(roots)==1:
        pf=source.parent_families(roots[0]); f=pf[0] if len(pf)==1 else None
    external=[(g,people) for g,people in boundary if g!=f]
    if f is not None:
        pair=source.families[f]; kids=source.children.get(f,[])
        if set(pair)&ids or set(kids)&ids!=set(roots):
            raise RepairError('The selected parental incision crosses the internal branch. Review first.')
    return tuple(roots),set(ids),groups,boundary,external,f


def transfer(source,dest,selection,destination=None,moving=False):
    roots,ids,groups,boundary,external,cut=selection
    if moving and external:
        raise RepairError('Move would remove other external family connections. Copy instead, or repair those relationships first.')
    if not ids<=source.people.keys(): raise RepairError('Selection changed; select again.')
    a,b=deepcopy(source),deepcopy(dest)
    ea,eb=RepairEngine(a),RepairEngine(b)
    before=eb.snapshot(); errors=eb.integrity_errors()
    if destination is not None:
        pair=b.families.get(destination)
        if not pair or not any(pair) or any(p and p not in b.people for p in pair):
            raise RepairError('Choose an existing destination family with recorded parents.')
    for field in ('profile_places','transferred_records'):
        if not hasattr(b,field): setattr(b,field,{})
    used=set(b.people)|set(getattr(b,'xrefs',{}))
    for field in ea.FIELDS[:4]+('profile_places','transferred_records'):
        used.update(getattr(b,field,{}))
    used.update(p for pair in b.families.values() for p in pair if p)
    used.update(p for kids in b.children.values() for p in kids)
    start=max(used,default=0); mapping={p:start+i for i,p in enumerate(sorted(ids),1)}
    for p,q in mapping.items():
        for field in ea.FIELDS[:4]+('profile_places',):
            value=getattr(a,field,{}).get(p)
            if value is not None:
                if field=='sort_keys': value=(*value[:-1],q)
                getattr(b,field)[q]=deepcopy(value)
        b.transferred_records[q]=deepcopy(profile(a,p,None))
    start=max(set(b.families)|set(b.children)|set(getattr(b,'family_ids',{}).values()),default=0)
    for f,(pair,kids) in sorted(groups.items()):
        if f==cut and destination is not None: continue
        start+=1
        b.families[start]=tuple(mapping[p] if p else 0 for p in pair)
        b.children[start]=[mapping[p] for p in kids]
    if destination is not None:
        b.children.setdefault(destination,[]).extend(mapping[p] for p in roots)
    eb.commit(before,errors,'Independent transfer')
    if moving:
        ea._delete_people(ids,'cross-database selection')
        for field in ('profile_places','transferred_records'):
            for p in ids: getattr(a,field,{}).pop(p,None)
    return a,b,mapping


class IndependentControls:
    """UI adapter. The two databases have distinct ID namespaces and history.
    A transaction snapshots both working graphs, both views and shared WS1
    history. Sandbox transfers use the same independent history while open.
    """
    def __init__(self,w):
        self.w=w; self.undo=[]; self.redo=[]

    def model(self,side): return self.w.model if side==0 else self.w.ws2_model
    def view(self,side): return self.w.source if side==0 else self.w.ws2_view
    def label(self,m,p):
        return f'{m.people[p][0]} — {m.people[p][1]} — ID {p}' if p in m.people else 'Unknown / not recorded'
    def family_label(self,m,f):
        a,b=m.families[f]
        return f'Family #{f}: {self.label(m,a)} / {self.label(m,b)}'

    def capture(self):
        w=self.w
        return (w.engine.snapshot(),RepairEngine(w.ws2_model).snapshot(),
                list(w.engine.history),list(w.view_history),list(w.repair_marks),
                [self.view(s).capture_view() for s in (0,1)])

    def restore(self,state):
        w=self.w
        w.engine.restore(state[0]); RepairEngine(w.ws2_model).restore(state[1])
        w.engine.history[:]=state[2]; w.view_history[:]=state[3]; w.repair_marks[:]=state[4]
        w.clear()
        for s in (0,1):
            v=self.view(s); v.restore_view(state[5][s]); v.finish_transfer_redraw()
        w.refresh_external()

    def remember(self,before,description):
        self.undo.append((description,before)); self.redo.clear()

    def history_action(self,redo=False,sandbox=False):
        from PySide6.QtWidgets import QMessageBox
        stack,other=(self.redo,self.undo) if redo else (self.undo,self.redo)
        title='Redo' if redo else 'Undo'
        if not stack or (sandbox and stack[-1][0]!='Copy Sandbox tree to WS2'):
            QMessageBox.information(self.w,title,'No matching operation in the independent workspace history.'); return
        current=self.capture(); desc,state=stack[-1]
        try: self.restore(state)
        except Exception:
            self.restore(current); raise
        stack.pop(); other.append((desc,current))
        self.w.status.setText(f'{title}: {desc}. Working databases updated; source files unchanged.')

    def select(self,key,side):
        w=self.w; m=self.model(side)
        f,p=key
        if p is None: roots,ids,warnings=inspect_junction(m,f)
        else: ids,warnings=inspect_branch(m,f,p)
        w.clear(); w.incision_side=side; w.key=key; w.people=ids; w.warnings=warnings
        v=self.view(side); v.selection_state=(key,ids); v.highlight_selection(key,ids)
        w.status.setText(f'WS{side+1}: selected {len(ids)} profiles; {len(warnings)} external connections. No database changes.')

    def individual(self,side):
        from PySide6.QtWidgets import QMessageBox
        w=self.w; m=self.model(side); v=self.view(side); p=v.focal
        if p not in m.people:
            QMessageBox.information(w,'Select person','Double-click a profile in this workspace first.'); return
        w.clear(); w.incision_side=side; w.individual=p; w.people={p}
        v.selection_state=(None,{p}); v.highlight_selection(None,{p})
        w.status.setText(f'WS{side+1}: selected {self.label(m,p)}. No database changes.')

    def selection(self,side):
        w=self.w
        if w.incision_side!=side or not w.people:
            raise RepairError(f'Select a profile or branch in WS{side+1} first.')
        return w.key,w.individual

    def review(self,side):
        from PySide6.QtWidgets import QMessageBox
        w=self.w; m=self.model(side); key,p=self.selection(side)
        ids=w.people
        lines=[f'WS{side+1} — {len(ids)} selected profiles','']
        lines += [self.label(m,p) for p in sorted(ids)]
        lines+=['','External connections:']
        for f in sorted({f for _,f in w.warnings}):
            lines.append(self.family_label(m,f))
        # Review is read-only (not the Apply Repair dialog).
        from PySide6.QtWidgets import QDialog,QVBoxLayout,QPlainTextEdit,QDialogButtonBox
        d=QDialog(w); d.setWindowTitle('Review independent selection'); d.resize(780,550)
        layout=QVBoxLayout(d); text=QPlainTextEdit('\n'.join(lines)); text.setReadOnly(True); layout.addWidget(text)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok); buttons.accepted.connect(d.accept); layout.addWidget(buttons); d.exec()

    def commit(self,side,candidate_a,candidate_b,desc,arrival=None):
        w=self.w; state=self.capture()
        models=(candidate_a,candidate_b)
        try:
            for s in (0,1):
                engine=w.engine if s==0 else RepairEngine(w.ws2_model)
                new=RepairEngine(models[s]).snapshot(); old=engine.snapshot()
                if old==new: continue
                errors=engine.integrity_errors(); engine.restore(new)
                engine.commit(old,errors,desc)
                if s==0:
                    # Keep WS1 native history and shared-view Undo aligned.
                    w.view_history.append([state[5][0],w.destination.capture_view()]); w.repair_marks.append(None)
            w.clear()
            for s in (0,1):
                v=self.view(s)
                v.refresh_after_floating_copy()
                if arrival and arrival[0]==s:
                    v.reveal_new_transfer(arrival[1])
                    v._transfer_highlight=set(arrival[2])
                    v.highlight_selection(None,set())
                v.finish_transfer_redraw()
            w.refresh_external()
        except Exception:
            self.restore(state); raise
        self.remember(state,desc)
        w.status.setText(desc+' — in memory only; source files unchanged.')

    def operate(self,side,action):
        from PySide6.QtWidgets import QMessageBox,QInputDialog
        w=self.w; m=self.model(side); other=self.model(1-side)
        key,p=self.selection(side); branch=action.endswith('branch')
        moving=action.startswith('Move'); deleting=action.startswith('Delete')
        if deleting:
            # Existing repair-engine scope and restrictions, not a new delete rule.
            candidate=deepcopy(m); e=RepairEngine(candidate)
            if branch and key and key[1] is None:
                roots,ids,warnings=e.junction_plan(key[0]); e.repair_junction(key[0],None,roots,ids,warnings)
            elif branch:
                f,p=key if key else (None,p); ids,warnings=e.branch_plan(p,f); e.delete_branch(p,f,ids)
            else:
                if key and key[1] is None: raise RepairError('Select a single person first.')
                p=key[1] if key else p; ids={p}; warnings=e.connections(p); e.delete_individual(p)
            report=f'WS{side+1}: delete {len(ids)} profiles from the working copy only. References to these people will be removed. Other profiles remain.\n\n'
            report+='\n'.join(self.label(m,p) for p in sorted(ids))
            report+='\n\nExternal family connections: '+str(warnings)
            if not w.confirm_repair('Review independent deletion',report): return
            for field in ('profile_places','transferred_records'):
                for p in ids: getattr(candidate,field,{}).pop(p,None)
            self.commit(side, candidate if side==0 else other, other if side==0 else candidate, f'WS{side+1}: deleted {len(ids)} profiles')
            return
        sel=plan(m,key,p,branch); roots,ids,groups,boundary,external,cut=sel
        if moving and not branch: RepairEngine(m).check_move(roots[0],False)
        if moving and external: raise RepairError('Other external family connections would be severed. Copy instead or review the relationships first.')
        target=self.view(1-side).focal
        families=[f for f in other.own_families(target) if any(other.families[f])] if target in other.people else []
        options=['Unattached tree / floating profile']+[self.family_label(other,f) for f in families]
        choice,ok=QInputDialog.getItem(w,'Destination — WS'+str(2-side),'Choose floating transfer or an existing family of the opposite focal profile:',options,0,False)
        if not ok:return
        dest=None if choice==options[0] else families[options.index(choice)-1]
        report=f'{action}: WS{side+1} → WS{2-side}\n{len(ids)} profiles; {len(roots)} root(s).\nDestination: {choice}\n\n'+LIMITATION+'\n\n'
        if moving: report+='Remove selected profiles from source WORKING COPY after destination verification. Input files remain unchanged.\n'
        else: report+='Source working copy remains intact.\n'
        if boundary:
            report+='\nOutside family connections not transferred:\n'+'\n'.join(self.family_label(m,f)+': '+', '.join(self.label(m,q) for q in sorted(outside)) for f,outside in boundary)+'\n'
        report+='\nProfiles:\n'+'\n'.join(self.label(m,q) for q in sorted(ids))
        if not w.confirm_repair('Review cross-database transfer',report):return
        a,b,mapping=transfer(m,other,sel,dest,moving)
        desc=f'{action}: {len(ids)} profiles WS{side+1} → WS{2-side}'
        self.commit(side,a if side==0 else b,b if side==0 else a,desc, (1-side,mapping[roots[0]],set(mapping.values())))
