"""REV011A3Q6: shared, read-only GEDCOM 5.5.1 projection exporter.
Use actual family IDs, not visible boxes. Never edit source models or databases.
Native model metadata is incomplete: this is NOT a lossless database conversion.
"""
from collections import defaultdict, deque
from pathlib import Path
from types import SimpleNamespace
import os
import re

LIMITATION = ('This is a working-tree export, not a full database backup. Only names, '
              'available sex, dates, places and family relationships are exported. '
              'Sources, citations, media, notes, other facts and relationship qualifiers '
              'are not preserved. Dates/places may be incomplete in native database models.')


def component(model, seed):
    if seed not in model.people:
        raise ValueError('Double-click a profile in the tree to be exported first.')
    memberships = defaultdict(list)
    groups = {}
    for f, pair in model.families.items():
        members = {p for p in (*pair, *model.children.get(f, ())) if p}
        groups[f] = members
        for p in members: memberships[p].append(f)
    seen = {seed}; pending = deque([seed]); families = set()
    while pending:
        for f in memberships[pending.popleft()]:
            if f in families: continue
            families.add(f)
            for q in groups[f] - seen:
                seen.add(q); pending.append(q)
    if not seen <= model.people.keys():
        raise ValueError('The selected tree contains missing profile references. Review before exporting.')
    return seen


def scope_families(model, ids, whole):
    ids = set(ids)
    if not ids or not ids <= model.people.keys():
        raise ValueError('No valid profiles selected for export.')
    groups = {}; boundary = []
    for f, pair in model.families.items():
        kids = list(model.children.get(f, ()))
        members = {p for p in (*pair, *kids) if p}
        if not members & ids: continue
        if (len(pair) != 2 or len(set(kids)) != len(kids) or set(kids) & set(pair)
                or (pair[0] and pair[0] == pair[1]) or not set(kids) <= model.people.keys()
                or not members <= model.people.keys()):
            raise ValueError(f'Invalid or unresolved membership in family {f}. Export cancelled.')
        outside = members - ids
        if outside:
            if whole: raise ValueError('A family crosses the selected whole-tree boundary. Review selection.')
            boundary.append((f, outside))
        parents = tuple(p if p in ids else 0 for p in pair)
        children = [p for p in kids if p in ids]
        # Q6C: retain internal sibling membership even at a cut boundary.
        # No outside parent is exported, and no replacement parent is invented.
        if whole or sum(bool(p) for p in parents) + len(children) >= 2:
            groups[f] = (parents, children)
    if any(f not in model.families and ids.intersection(kids) for f,kids in model.children.items()):
        raise ValueError('A selected profile has a missing family record.')
    return groups, boundary


def research_projection(records, links, seed):
    # Use the accepted provisional grouping rules; never modify research_import.
    from floating_transfer import plan
    ids, groups = plan(records, links, seed)
    m = SimpleNamespace(people={}, families={}, children={})
    for p in ids:
        r = records[p]
        m.people[p] = (r['Name'], str(r.get('Birth Date') or '?')+' – '+str(r.get('Death Date') or '?'))
    for f, (parents, children) in enumerate(sorted(groups.items()), 1):
        ps = list(parents)
        if len(ps)==2 and records[ps[0]].get('Sex')=='F' and records[ps[1]].get('Sex')=='M': ps.reverse()
        if len(ps)==1 and records[ps[0]].get('Sex')=='F': pair=(0,ps[0])
        else: pair=tuple(ps)+(0,)*(2-len(ps))
        m.families[f]=pair; m.children[f]=list(children)
    return m


def entire_research_projection(records, links):
    """Project every independent research tree and singleton without joining them."""
    if any(a not in records or b not in records or a == b or k not in ('parent', 'spouse')
           for a,b,k in links):
        raise ValueError('Invalid or unresolved Sandbox relationship. Review before exporting.')
    result = SimpleNamespace(people={}, families={}, children={})
    remaining = set(records)
    while remaining:
        part = research_projection(records, links, min(remaining))
        ids = set(part.people)
        if not ids or not ids <= remaining:
            raise ValueError('Inconsistent research components. Review before exporting.')
        result.people.update(part.people)
        for f, pair in part.families.items():
            new_id = len(result.families) + 1
            result.families[new_id] = pair
            result.children[new_id] = list(part.children[f])
        remaining -= ids
    return result


def clean(value):
    return ' '.join(str(value or '').split()).replace('@', '@@')


def date_value(value):
    from genealogy_dates import normal_date, MONTHS
    v = str(value or '').strip()
    if not v or v in ('?', '0', '0000'): return ''
    try: v = normal_date(v)
    except ValueError: pass
    v = re.sub(r'(?i)\b(abt\.?|about)\s+', 'ABT ', v)
    for month in MONTHS:
        v = re.sub(r'(?i)\b'+month+r'\b', month[:3].upper(), v)
    v = v.upper()
    simple = r'(?:(?:[0-9]{1,2} )?(?:JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC) )?[0-9]{1,4}'
    if re.fullmatch(r'(?:(?:ABT|CAL|EST|BEF|AFT|FROM|TO) )?'+simple, v) or re.fullmatch(r'(?:BET '+simple+' AND '+simple+'|FROM '+simple+' TO '+simple+')', v):
        return v
    # GEDCOM 5.5.1 date phrase: preserve source text rather than invent a date.
    return '(' + str(value).strip().replace('(', '[').replace(')', ']') + ')'


def profile(model, p, records):
    r = dict(getattr(model, 'records', {}).get(p, {}))
    r.update(getattr(model, 'transferred_records', {}).get(p, {}))
    r.update((records or {}).get(p, {}))
    name, dates = model.people[p]
    r.setdefault('Name', name)
    # GEDCOM imported source fields can be read without reviving old family links.
    doc = getattr(model,'document',None); xid = getattr(model,'xrefs',{}).get(p)
    if doc and xid and p not in getattr(model,'transferred_records',{}):
        event = None
        for level, tag, val in doc.by_id.get(xid, (None,None,[]))[2]:
            if level == 1:
                event = {'BIRT':'Birth','DEAT':'Death','BAPM':'Baptism','CHR':'Baptism','BURI':'Burial'}.get(tag)
                if tag == 'SEX': r.setdefault('Sex',val)
                if tag == 'NAME': r.setdefault('_gedcom_name',val)
            elif level == 2 and event and tag in ('DATE','PLAC'):
                r.setdefault(event+(' Date' if tag=='DATE' else ' Place'),val)
    years = str(dates or '').split(' – ',1)
    r.setdefault('Birth Date', years[0]); r.setdefault('Death Date',years[1] if len(years)>1 else '')
    places = getattr(model,'profile_places',{}).get(p,{})
    r.setdefault('Birth Place',places.get('birth','')); r.setdefault('Baptism Place',places.get('bapt',''))
    if 'Family name' not in r and 'Surname' not in r:
        # Recover original case using known surname, never guess from final word.
        for given,surname in getattr(model,'name_parts',{}).get(p,[]):
            if ' '.join([*given,surname]).strip()==name.casefold().strip():
                r['Family name']=name[-len(surname):] if surname else ''
                r['Given names']=name[:-len(surname)].strip() if surname else name
                break
    return r


def render(model, ids, whole, records=None):
    ids = set(ids); groups, boundary = scope_families(model, ids, whole)
    person_ids = {p:f'@I{i}@' for i,p in enumerate(sorted(ids),1)}
    family_ids = {f:f'@F{i}@' for i,f in enumerate(sorted(groups),1)}
    fams = defaultdict(list); famc = defaultdict(list)
    for f,(parents,kids) in groups.items():
        for p in parents:
            if p: fams[p].append(f)
        for p in kids: famc[p].append(f)
    lines=['0 HEAD','1 SOUR FTRS','2 NAME Family Tree Repair Studio','1 GEDC','2 VERS 5.5.1','2 FORM LINEAGE-LINKED','1 CHAR UTF-8','1 SUBM @SUB1@']
    # Explicitly describe the projection in the exported document too.
    lines += ['1 NOTE Working-tree projection; not a complete source database export.']
    def text(level,tag,value):
        v=clean(value)
        if not v: return
        line=f'{level} {tag} {v}'
        if len(line.encode('utf-8'))>240:
            raise ValueError(f'A {tag} value exceeds the safe GEDCOM line length. Shorten it or review the record; no file written.')
        lines.append(line)
    for p in sorted(ids):
        r=profile(model,p,records)
        lines.append('0 '+person_ids[p]+' INDI')
        surname=r.get('Family name',r.get('Surname',''))
        given=r.get('Given names',r.get('Given Names',''))
        if r.get('_gedcom_name'): name=r['_gedcom_name']
        elif surname: name=f'{given} /{surname}/'
        else: name=r.get('Name') or model.people[p][0]
        text(1,'NAME',name)
        # Preserve alternate display names available in the projection; avoid duplicates.
        primary=' '.join(str(name).replace('/',' ').split()).casefold()
        seen={primary}
        for alt in getattr(model,'names',{}).get(p,[]):
            key=' '.join(str(alt).replace('/',' ').split()).casefold()
            if key and key not in seen: text(1,'NAME',alt); seen.add(key)
        sex=str(r.get('Sex','')).strip().upper()
        if sex in ('M','F','U'): text(1,'SEX',sex)
        for label,tag in [('Birth','BIRT'),('Baptism','BAPM'),('Death','DEAT'),('Burial','BURI')]:
            d=date_value(r.get(label+' Date')); place=r.get(label+' Place')
            if d or place:
                lines.append('1 '+tag)
                text(2,'DATE',d); text(2,'PLAC',place)
        for f in sorted(fams[p]): lines.append('1 FAMS '+family_ids[f])
        for f in sorted(famc[p]): lines.append('1 FAMC '+family_ids[f])
    for f,(pair,kids) in sorted(groups.items()):
        lines.append('0 '+family_ids[f]+' FAM')
        for p,tag in zip(pair,('HUSB','WIFE')):
            if p: lines.append('1 '+tag+' '+person_ids[p])
        for p in kids: lines.append('1 CHIL '+person_ids[p])
    lines.extend(['0 @SUB1@ SUBM','1 NAME Not specified','0 TRLR'])
    return ('\r\n'.join(lines)+'\r\n').encode('utf-8'), groups, boundary


def write_new(path, data):
    target=Path(path)
    if target.suffix.lower()!='.ged': target=target.with_name(target.name+'.ged')
    # Exclusive create: never overwrite an imported GEDCOM or any existing file.
    stream=target.open('xb')
    try:
        with stream:
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return target
