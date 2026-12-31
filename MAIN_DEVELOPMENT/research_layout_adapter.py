"""Gen-Y stage 1: exact old/new Profiles layouts, protected grouping unchanged."""
from collections import defaultdict
from research_import import HEADERS

GEN_Y_HEADERS = HEADERS[:5] + HEADERS[-2:] + HEADERS[5:-2]
RELATIONSHIP_HEADERS = ('Profile ID', 'Relationship', 'Related Profile ID')


def read_research(path):
    """Return (groups, warnings). Never change the input workbook or infer IDs."""
    from openpyxl import load_workbook
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        if 'Profiles' not in book.sheetnames:
            raise ValueError('Missing Profiles worksheet.')
        rows = iter(book['Profiles'].values)
        actual = tuple(next(rows, ()))
        if actual not in (HEADERS, GEN_Y_HEADERS):
            raise ValueError('Profiles must use exactly the 17 prescribed headings in either the original or Gen-Y order.')
        if 'Family Relationships' in book.sheetnames:
            rels = iter(book['Family Relationships'].values)
            header = tuple(next(rels, ()))
            if header != RELATIONSHIP_HEADERS:
                raise ValueError('Family Relationships must use the three prescribed headings.')
            if any(any(v is not None and str(v).strip() for v in row) for row in rels):
                raise ValueError('Explicit Family Relationships import is not implemented in this development stage. No research was loaded. Use an empty relationship sheet or wait for the relationship-processing stage.')
        groups = defaultdict(list)
        ids = {}
        for n, row in enumerate(rows, 2):
            if not any(v is not None for v in row):
                continue
            if len(row) > len(actual) and any(v is not None for v in row[len(actual):]):
                raise ValueError(f'Unexpected data beyond Profiles column Q at row {n}.')
            values = dict(zip(actual, ('' if v is None else str(v).strip() for v in row)))
            record = {key: values.get(key, '') for key in HEADERS}
            p = record['Profile ID']
            if not p or p in ids:
                raise ValueError(f'Missing or duplicate Profile ID at row {n}')
            ids[p] = record['Chart / Group']
            groups[record['Chart / Group']].append(record)
        warnings = []
        for group, records in groups.items():
            for r in records:
                for field in ('Father Profile ID', 'Mother Profile ID'):
                    ref = r[field]
                    if not ref:
                        continue
                    if ref not in ids:
                        reason = 'not found in Profiles'
                    elif ids[ref] != group:
                        reason = 'belongs to another group'
                    else:
                        continue
                    warnings.append(f"{r['Profile ID']}: {field} {ref} — {reason}")
        return dict(groups), warnings
    finally:
        book.close()
