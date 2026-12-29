"""REV011A3Q6 — one selection and export dialogue for Sandbox, WS1 and WS2."""
from pathlib import Path
from PySide6.QtWidgets import QInputDialog, QMessageBox, QFileDialog
import gedcom_export as exporter


def selected_scope(workspace, side, whole, entire=False):
    if side == 'Sandbox':
        board = workspace.board
        if board._focus_active:
            panel = board.focus_panel
            c = panel.controller
            if not c: raise ValueError('Open or create a Sandbox tree first.')
            if entire:
                return c.model, set(c.model.people), board.records
            if whole:
                ids = set(panel.tree_selection)
                if not ids or exporter.component(c.model,min(ids)) != ids:
                    raise ValueError('Use Select connected tree in Sandbox first.')
            else:
                from sandbox_relationships import branch_scope
                if not panel.cut or panel.cut[1] != 'parent':
                    raise ValueError('Click the parental connector of the Sandbox branch first.')
                f,_,roots = panel.cut
                ids,_ = branch_scope(c,f,roots)
                if ids != set(panel.branch): raise ValueError('Branch selection changed. Select the connector again.')
            return c.model, ids, board.records
        if board.pending_move: raise ValueError('Complete or cancel the pending Sandbox move before exporting.')
        if entire:
            m=exporter.entire_research_projection(board.records,board.links)
            return m,set(m.people),board.records
        if whole:
            ids=set(board.highlighted_tree)
            if not ids or ids != set(board.selected()) or ids != board.movement_component(min(ids)):
                raise ValueError('Use Select connected tree in Sandbox first.')
        else:
            scope=board.branch_scope(quiet=True)
            if not scope: raise ValueError('Click the parental connector of the research branch first.')
            ids=set(scope[2])
        m=exporter.research_projection(board.records,board.links,min(ids))
        return m,ids,board.records
    view=workspace.source if side=='WS1' else (workspace.ws2_view if workspace.ws2_model is not None else workspace.destination)
    if view is None: raise ValueError('Open the requested workspace first.')
    m=view.model
    if entire:
        return m,set(m.people),None
    if whole:
        return m,exporter.component(m,view.focal),None
    from branch_selection import inspect_branch, inspect_junction
    key,shown=getattr(view,'selection_state',(None,set()))
    if not key: raise ValueError('Click the parental connector of the branch in '+side+' first.')
    f,p=key
    if f not in m.families: raise ValueError('The selected family has changed. Select the connector again.')
    if p is None: _,ids,_=inspect_junction(m,f)
    else: ids,_=inspect_branch(m,f,p)
    if set(ids)!=set(shown): raise ValueError('The branch selection has changed. Select the connector again.')
    return m,ids,None


def export_dialog(workspace, side=None):
    if side is None:
        choices=['Sandbox','WS2'] if workspace.mode=='sandbox' else ['WS1','WS2']
        side,ok=QInputDialog.getItem(workspace,'Export GEDCOM','Export from which workspace?',choices,0,False)
        if not ok: return
    choices=['All trees including floating profiles','Selected connected tree','Selected branch']
    scope,ok=QInputDialog.getItem(workspace,'Export GEDCOM — '+side,'Choose export scope:',choices,0,False)
    if not ok: return
    entire=scope==choices[0]
    whole=scope!=choices[2]
    try:
        m,ids,records=selected_scope(workspace,side,whole,entire)
        data,groups,boundary=exporter.render(m,ids,whole,records)
    except Exception as exc:
        QMessageBox.warning(workspace,'GEDCOM not exported',str(exc)); return
    message=f'{side} — {scope}\n\n{len(ids)} profiles and {len(groups)} families (including hidden members).\n'
    if entire:
        message+='Includes all disconnected trees and floating individuals in this workspace.\n'
    if boundary:
        message+=f'\n{len(boundary)} family record(s) connect to people outside the selected branch. Only internal relationships will be exported. External profiles and links are excluded.\n'
        for f,outside in boundary[:8]:
            names=', '.join(m.people[p][0] for p in sorted(outside))
            message+=f'Family {f}: {names}\n'
        if len(boundary)>8: message+='Additional external families omitted from this preview.\n'
    message+='\n'+exporter.LIMITATION+'\n\nNo source database or workspace will be changed. Continue?'
    if QMessageBox.question(workspace,'Confirm GEDCOM export',message,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes: return
    suffix='entire' if entire else ('tree' if whole else 'branch')
    path,_=QFileDialog.getSaveFileName(workspace,'Save new GEDCOM',str(Path.home()/f'FTRS_{side}_{suffix}.ged'),'GEDCOM (*.ged)',options=QFileDialog.Option.DontConfirmOverwrite)
    if not path: return
    try: target=exporter.write_new(path,data)
    except FileExistsError:
        QMessageBox.warning(workspace,'GEDCOM not exported','That file already exists. Choose a new filename; existing files are protected.'); return
    except Exception as exc:
        QMessageBox.warning(workspace,'GEDCOM not exported',str(exc)); return
    QMessageBox.information(workspace,'GEDCOM exported',f'{len(ids)} profiles and {len(groups)} families exported to:\n{target}\n\nOpen this new GEDCOM in your genealogy software to verify relationships. The working tree is unchanged.')
