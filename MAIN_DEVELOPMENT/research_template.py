"""Gen-Y canonical blank template. Export the exact distributed bytes; never edit Sandbox."""
from pathlib import Path
import hashlib
import os
import tempfile

TEMPLATE = Path(__file__).resolve().with_name('FTRS_Research_Template.xlsx')
TEMPLATE_SHA = '66baf5c67cf3f1219e6450a4de6756078ac56dc0db3e86541d649ae08d403ff9'


def write_template(target, overwrite=False):
    target = Path(target)
    if target.suffix.lower() != '.xlsx':
        target = target.with_name(target.name + '.xlsx')
    if target.resolve() == TEMPLATE.resolve():
        raise ValueError('Choose a location outside the bundled canonical template.')
    data = TEMPLATE.read_bytes()
    if hashlib.sha256(data).hexdigest() != TEMPLATE_SHA:
        raise ValueError('Bundled research template is damaged or missing. Restore the distribution file.')
    if target.exists() and not overwrite:
        raise FileExistsError(str(target))
    if overwrite:
        # Write beside destination; replace only after a complete, verified write.
        fd, name = tempfile.mkstemp(prefix='.ftrs-template-', suffix='.xlsx', dir=target.parent)
        try:
            with os.fdopen(fd, 'wb') as handle:
                handle.write(data); handle.flush(); os.fsync(handle.fileno())
            if Path(name).read_bytes() != data: raise IOError('Template write verification failed.')
            os.replace(name, target)
        finally:
            Path(name).unlink(missing_ok=True)
    else:
        # Exclusive creation cannot overwrite an existing file.
        created = False
        try:
            with target.open('xb') as handle:
                created = True
                handle.write(data); handle.flush(); os.fsync(handle.fileno())
            if target.read_bytes() != data: raise IOError('Template write verification failed.')
        except BaseException:
            if created: target.unlink(missing_ok=True)
            raise
    return target


def save_template_dialog(parent):
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    filename, _ = QFileDialog.getSaveFileName(parent, 'Create research spreadsheet template',
        str(Path.home() / TEMPLATE.name), 'Excel workbook (*.xlsx)', options=QFileDialog.Option.DontConfirmOverwrite)
    if not filename: return
    target = Path(filename)
    if target.suffix.lower() != '.xlsx': target = target.with_name(target.name + '.xlsx')
    overwrite = False
    if target.exists():
        overwrite = QMessageBox.question(parent, 'Replace existing spreadsheet?',
            f'Replace {target} with the blank research template? Its existing contents will be lost.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes
        if not overwrite: return
    try:
        target = write_template(target, overwrite)
    except Exception as exc:
        QMessageBox.warning(parent, 'Template not saved', str(exc))
        return
    QMessageBox.information(parent, 'Research template created',
        f'{target}\n\nUse Profiles for your research. Read Instructions and the Fictional example. The Sandbox is unchanged.')
