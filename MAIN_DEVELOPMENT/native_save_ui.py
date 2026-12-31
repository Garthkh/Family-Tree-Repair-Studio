"""Q10N common SAVE switch dispatch. No database source is ever overwritten."""
from pathlib import Path
from PySide6.QtWidgets import QInputDialog, QMessageBox, QFileDialog
from gedcom_export_ui import selected_scope
from save_format_ui import choose_format


def ask(parent,title,message):
    return QMessageBox.question(parent,title,message,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes


def new_path(parent,source,ext,label):
    filters={'.rmtree':'RootsMagic (*.rmtree)','.fdb':'Legacy (*.fdb)'}
    path,_=QFileDialog.getSaveFileName(parent,'Save new '+label,str(source),filters[ext],options=QFileDialog.Option.DontConfirmOverwrite)
    if not path: return None
    target=Path(path)
    if target.suffix.lower()!=ext: target=target.with_name(target.name+ext)
    if target.exists(): raise ValueError('Choose a new filename. Existing files are protected.')
    return target


def save_dialog(inspector):
    from native_creation import create_native, project, LIMITATION, save_unchanged, bundled_template
    workspace=inspector.repair
    source_name = inspector.welcome.filename
    source = Path(source_name) if source_name else None
    default_dir = source.parent if source is not None else Path.home()
    sides=['WS1','WS2','Sandbox']; default=2 if workspace.mode=='sandbox' else 0
    ext=choose_format(inspector,source.suffix.lower() if source is not None else "")
    if not ext: return
    side,ok=QInputDialog.getItem(inspector,'SAVE / EXPORT — source','Save from which workspace?',sides,default,False)
    if not ok: return
    if ext=='.ged': workspace.export_gedcom(side); return
    scopes=['All trees including floating profiles','Selected connected tree','Selected branch']
    scope,ok=QInputDialog.getItem(inspector,'SAVE / EXPORT — '+side,'Choose save scope:',scopes,0,False)
    if not ok: return
    entire=scope==scopes[0]; whole=scope!=scopes[2]
    name='RootsMagic' if ext=='.rmtree' else 'Legacy'
    try:
        model,ids,records=selected_scope(workspace,side,whole,entire)
        if not ids: raise ValueError('No profiles to save.')
        original=getattr(model,'source_filename',None)
        if original:
            original=Path(original)
        # A native repair-copy path is still available for the original shared
        # repair engine, and for an unchanged native input in either workspace.
        same_format=original is not None and original.suffix.lower()==ext and side!='Sandbox' and entire
        shared=side=='WS1' or (side=='WS2' and workspace.ws2_model is None)
        if same_format:
            from rm_native import same_model
            from repair_engine import RepairEngine
            from tree_model import TreeModel
            unchanged=same_model(TreeModel(original),RepairEngine(model).snapshot()) and not getattr(model,'transferred_records',{})
            repair_possible=shared and workspace.ws2_model is None and bool(workspace.engine.history)
            if unchanged or repair_possible:
                choices=['Native repair copy (retain original records)','New native tree (limited fields)']
                route,ok=QInputDialog.getItem(inspector,'SAVE / EXPORT — method','Choose native save method:',choices,0,False)
                if not ok: return
                if route==choices[0]:
                    target=new_path(inspector,original.with_name(original.stem+'_REPAIRED'+ext),ext,name)
                    if not target: return
                    if not ask(inspector,'Confirm native repair copy',f'{side}: {len(ids)} people, {len(model.families)} families.\n\nSave to {target}?\nClose the native genealogy application first. The original is protected.'): return
                    if unchanged: save_unchanged(original,target,model)
                    else:
                        if ext=='.rmtree': from rm_native import save_repair_copy
                        else: from legacy_native import save_repair_copy
                        save_repair_copy(original,target,workspace.engine)
                    QMessageBox.information(inspector,'Native repair copy saved',f'{target}\n\nOpen a separate copy in {name}, verify relationships, run database maintenance and edit/save/reopen.'); return
        projection=project(model,ids,whole,records)
        people,families,kids,boundary,warnings=projection
        note=f'{side} — {scope}\n{len(people)} people, {len(families)} families, {sum(map(len,kids.values()))} child links.\n\n'+LIMITATION
        if boundary: note+=f'\n{len(boundary)} external family boundaries: outside profiles excluded.'
        if warnings: note+='\n'+str(len(warnings))+' name suffix(es) are not mapped.'
        template=bundled_template(ext)
        note+='\n\nFTRS will use its verified internal '+name+' template. Continue with the new native tree?'
        if not ask(inspector,'Confirm new native tree',note): return
        target=new_path(inspector,default_dir/('FTRS_'+side+'_TEST'+ext),ext,name)
        if not target: return
        create_native(template,target,projection)
        index_note = ('\nVerify indexes in RootsMagic; the internal template has two pre-existing index warnings under FTRS’s approximate collation.' if ext=='.rmtree' else '')
        QMessageBox.information(inspector, name+' tree saved', f'{target}\n\n{len(people)} people, {len(families)} families. Structural read-back passed.'+index_note+f'\nOpen a separate copy in {name}; check names, dates, relationships, maintenance, and edit/save/reopen. This is not a full-fidelity database conversion.')
    except Exception as exc:
        QMessageBox.warning(inspector,'Copy not saved',str(exc))
