"""Q3 interactive Sandbox selection and topology UI. Native repair and transfer are separate."""
from copy import deepcopy
from types import SimpleNamespace
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QInputDialog, QMessageBox
from focal_tree import FocalTree
import sandbox_relationships as rel


class RelationshipActions:
    def clear_selection(self):
        self.multi=set(); self.tree_selection=set(); self.cut=None; self.branch=set()
        self.selected=None
        self.paint_selection()

    def select_card(self,p,modifiers):
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            self.cut=None; self.branch=set(); self.tree_selection=set()
            self.multi.symmetric_difference_update({p})
            self.selected=p if p in self.multi else next(iter(self.multi),None)
        elif p in self.tree_selection or p in self.branch:
            self.selected=p
        elif self.cut and self.cut[1]=='parent':
            # Connector first, then destination. No mutation until Move branch.
            self.selected=p; self.multi={p}
        else:
            self.cut=None; self.branch=set(); self.tree_selection=set(); self.multi={p}; self.selected=p
        self.paint_selection()

    def paint_selection(self):
        from PySide6.QtGui import QBrush,QColor,QPen
        highlighted=self.multi|self.tree_selection|self.branch
        for q,card in self.cards.items():
            marked=q in highlighted
            card.setBrush(QBrush(QColor('#ffe08a' if marked or q==self.controller.focal else '#fff9e9')))
            card.setPen(QPen(QColor('#182e48' if marked or q==self.controller.focal else '#70552b'), 5 if marked else 2))
        for item in self.line_items:
            f,kind,roots=item.key
            selected=(self.cut is not None and f==self.cut[0] and kind==self.cut[1] and (kind=='spouse' or roots==self.cut[2]))
            endpoints={p for a,b,k in item.tags for p in (a,b)}
            marked=selected or bool(endpoints and (endpoints<=self.tree_selection or endpoints<=self.branch))
            pen=QPen(QColor('#182e48') if marked else item.normal_colour,5 if marked else 2)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap); item.setPen(pen)
        self.update_status()
        if self.cut:
            f,kind,roots=self.cut
            self.connectivity.setToolTip(f'Family {f}: {len(roots)} selected branch root(s), {len(self.branch)} profiles including hidden descendants. Select destination then Move branch, or Detach / Delete branch.' if kind=='parent' else f'Family {f}: spouse connector selected.')
        elif self.tree_selection:
            self.connectivity.setToolTip(f'{len(self.tree_selection)} profiles selected in this connected tree, including hidden profiles.')
        else:
            self.connectivity.setToolTip(self.status_text)

    def select_tree(self):
        if self.selected not in self.cards: return self.board.warn('Select any profile in the connected tree first.')
        self.tree_selection=set(self.controller.owner[self.selected]); self.multi=set(); self.cut=None; self.branch=set()
        self.paint_selection()

    def select_connector(self,key):
        f,kind,roots=key
        if kind=='siblings':
            return self.board.warn('Sibling family with no recorded parents. Select a profile or use Select connected tree to work with this tree. No parent relationship is inferred.')
        try:
            branch=rel.branch_scope(self.controller,f,roots)[0] if kind=='parent' else set()
        except ValueError as exc: return self.board.warn(str(exc))
        self.cut=key; self.branch=branch; self.tree_selection=set(); self.multi=set(); self.selected=None
        self.paint_selection()

    def destination_family(self,p):
        c=self.controller; options=rel.family_choices(c,p)
        labels=[f'{self.name(p)} alone — new single-parent family']+[
            ' / '.join(self.name(q) for q in c.families[f])+f' [family {f}; {len(c.children[f])} children]' for f in options[1:]]
        if len(options)==1: return True,None
        choice,ok=QInputDialog.getItem(self,'Destination family','Choose the parent or existing family explicitly:',labels,0,False)
        return (True,options[labels.index(choice)]) if ok else (False,None)

    def confirm(self,title,message):
        return QMessageBox.question(self,title,message,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes

    def describe(self,ids):
        ids=sorted(ids); return '\n'.join(self.label(p) for p in ids[:12])+(f'\n… and {len(ids)-12} more' if len(ids)>12 else '')

    def attach(self):
        if self.cut and self.cut[1]=='parent': return self.move_branch()
        ids=sorted(self.multi)
        if len(ids)!=2: return self.board.warn('Click one profile, then Ctrl-click the second profile. Choose Attach.')
        a,b=ids; choices=[f'{self.name(a)} is parent of {self.name(b)}',f'{self.name(b)} is parent of {self.name(a)}','Spouses / partners']
        choice,ok=QInputDialog.getItem(self,'Attach profiles','Choose relationship:',choices,0,False)
        if not ok:return
        try:
            if choice==choices[2]:
                m=rel.attach_spouse(self.controller.model,a,b); description=f'Attach {self.name(a)} and {self.name(b)} as spouses / partners?'
            else:
                if choice==choices[1]: a,b=b,a
                ok,f=self.destination_family(a)
                if not ok:return
                m=rel.attach_children(self.controller.model,a,{b},f)
                names=' / '.join(self.name(p) for p in (self.controller.families[f] if f is not None else (a,)))
                description=f'Attach {self.name(b)} as child of {names}?'
            if self.confirm('Attach profiles',description+'\nOnly the independent Sandbox changes.'):
                self.commit_relationship(m,select=b,layout_anchor=a)
        except ValueError as exc:self.board.warn(str(exc))

    def detach(self):
        if not self.cut:return self.board.warn('Click the parental or spouse connector to detach.')
        f,kind,roots=self.cut
        try:
            if kind=='parent':
                m=rel.detach_branch(self.controller.model,f,roots)
                message='Detach the following children from this parental family?\n'+self.describe(roots)+'\nTheir sibling group, descendants and other family relationships remain.'
                after=FocalTree(m)
                if any(after.owner[k] & set(self.controller.families[f]) for k in roots):
                    message+='\nOther recorded connections still link part of this branch to the source family; those connections will not be removed.'
                select=min(roots)
            else:
                m=rel.detach_spouse(self.controller.model,f); message='Detach these spouses / partners?\n'+self.describe(self.controller.families[f]); select=self.controller.families[f][0]
            if self.confirm('Detach relationship',message):self.commit_relationship(m,select=select)
        except ValueError as exc:self.board.warn(str(exc))

    def move_branch(self):
        if not self.cut or self.cut[1]!='parent':return self.board.warn('Click a parental connector, then click the destination profile and choose Move branch.')
        f,_,roots=self.cut; dest=self.selected
        if dest not in self.cards or dest in self.branch:return self.board.warn('Select a destination profile outside the highlighted branch.')
        try:
            people,external=rel.branch_scope(self.controller,f,roots)
            ok,g=self.destination_family(dest)
            if not ok:return
            m=rel.move_branch(self.controller.model,f,roots,dest,g)
            names=' / '.join(self.name(p) for p in (self.controller.families[g] if g is not None else (dest,)))
            if self.confirm('Move branch',f'Move {len(roots)} branch root(s) to {names}?\n{len(people)} profiles in the branch; {len(external)} external relationships will remain.\nThe destination family will be redrawn in structured positions; other trees retain their positions.'):
                self.commit_relationship(m,select=min(roots),layout_anchor=dest)
        except ValueError as exc:self.board.warn(str(exc))

    def delete_branch(self):
        if not self.cut or self.cut[1]!='parent':return self.board.warn('Select a parental connector first.')
        f,_,roots=self.cut
        try:
            people,external=rel.branch_scope(self.controller,f,roots)
            warning=f'\nWARNING: {len(external)} external relationships will also be removed; external profiles remain.' if external else ''
            if self.confirm('Delete branch',f'Delete {len(people)} profiles, including hidden descendants and their spouses?\n'+self.describe(people)+warning+'\nThis is reversible with Sandbox Undo.'):
                self.commit_relationship(rel.delete_profiles(self.controller.model,people))
        except ValueError as exc:self.board.warn(str(exc))

    def delete_selected(self):
        if self.cut:return self.board.warn('Use Delete branch for a parental connector, or Detach to remove a relationship only.')
        if self.tree_selection:return self.board.warn('Clear tree selection and select individual profiles to delete, or select a parental connector for Delete branch.')
        ids=self.multi & self.cards.keys()
        if not ids:return self.board.warn('Select the profile(s) to delete.')
        dependents={k for p in ids for k in self.controller.children_of[p] if k not in ids}
        warning=f'\n{len(dependents)} children outside the selection will remain, but lose their relationships to deleted parents.' if dependents else ''
        if self.confirm('Delete profiles',f'Delete {len(ids)} selected profile(s) and their incident relationships?\n'+self.describe(ids)+warning+'\nOther profiles remain. Undo is available.'):
            self.commit_relationship(rel.delete_profiles(self.controller.model,ids))

    def display_model(self):
        c=self.controller
        ids=(c.visible|self.extra_visible)&c.ids
        families={}; children={}
        for f,ps in c.families.items():
            shown=set(ps)&ids; ks=[k for k in c.children[f] if k in ids]
            if not shown and (ps or len(ks)<2):continue
            if len(shown)<2 and not ks:continue
            families[f]=tuple(p if p in ids else None for p in c.model.families[f]); children[f]=ks
        return SimpleNamespace(people={p:c.model.people[p] for p in sorted(ids)},families=families,children=children)

    def commit_relationship(self,model,select=None,layout_anchor=None):
        before=self.edit_snapshot(); old=self.controller
        old_visible=set(self.cards); old_focal=old.focal
        try:
            c=FocalTree(model)
            if old_focal in c.ids:
                c.focal=old_focal
                c.requests=[(p,d) for p,d in old.requests if p in c.owner[old_focal]]
                c.sibling_filters={f:ks&set(c.children[f]) for f,ks in old.sibling_filters.items() if f in c.children}
                # Keep the working area visible, even when a cut disconnects a branch.
                c.visible=(old_visible & c.owner[old_focal]) | c.spouse_closure({old_focal})
                # Record newly visible routes so the next expand/collapse does not discard the attachment.
                visible,_=c._resolve(c.requests)
                while c.visible-visible:
                    candidates=[(p,d) for p in sorted(visible) for d in ('up','down') if (p,d) not in c.requests and c.group(p,d)&(c.visible-visible)]
                    if not candidates:break
                    c.requests.append(candidates[0]); visible,_=c._resolve(c.requests)
                c.visible |= visible
            self.extra_visible=(old_visible&c.ids)-c.visible
            # Isolated profiles already have their own display toggle.
            self.extra_visible={p for p in self.extra_visible if len(c.owner[p])>1}
            self.manual.update({p:xy for p,xy in self.coords.items() if p in c.ids})
            self.manual={p:xy for p,xy in self.manual.items() if p in c.ids}
            self.tree_offsets={p:xy for p,xy in self.tree_offsets.items() if p in c.ids}
            # Q10H: rebuild all components affected by a relationship edit,
            # not just the destination. Unrelated trees retain their positions.
            from sandbox_edit_layout import affected_profiles
            reflow=affected_profiles(old,c)
            for p in reflow:
                self.manual.pop(p,None)
                self.tree_offsets.pop(p,None)
            # Newly detached siblings/descendants need an initial compact view
            # even if the original projection hid some of their relatives.
            projection=None
            for group in c.components:
                if not group & reflow or c.focal in group or len(group)==1:
                    continue
                if projection is None: projection=FocalTree(model)
                seed=select if select in group else min(group)
                projection.reset(seed)
                self.extra_visible.update(projection.visible)
            self.board.records={p:r for p,r in self.board.records.items() if p in c.ids}
            self.records=self.board.records; self.board.links=rel.links_for(model)
            self.mapping={p:p for p in c.ids}; self.controller=c
            self.multi={select} if select in c.ids else set(); self.selected=select if select in c.ids else c.focal
            self.tree_selection=set(); self.cut=None; self.branch=set()
            self.redraw(preserve=True,layout_anchor=layout_anchor,reflow=reflow); self.remember_edit(before)
        except Exception as exc:
            self.restore_edit(before); self.board.warn('No relationship change retained: '+str(exc))
