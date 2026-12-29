"""Common SQLite read-only URI construction, including Windows UNC paths."""
from pathlib import Path


def sqlite_readonly_uri(path):
    # Resolve existing files as before. PurePath also permits platform-independent
    # tests of already-resolved Windows UNC path syntax.
    from pathlib import PurePath
    if not isinstance(path, PurePath) or isinstance(path, Path):
        path = Path(path).resolve(strict=True)
    uri = path.as_uri()
    if uri.startswith('file://') and not uri.startswith('file:///'):
        # Keep the UNC server/share in the filename, not the URI authority.
        # Percent-encode the two initial separators so SQLite decodes them
        # as part of the filename after parsing the URI.
        uri = 'file:%2F%2F' + uri[len('file://'):]
    return uri + '?mode=ro'
