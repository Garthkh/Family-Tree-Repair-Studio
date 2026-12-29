"""Read-only locality metadata, independent of repair snapshots."""
def load_rm_places(db):
    result={}
    sql='''SELECT e.OwnerID,f.GedcomTag,p.Name,e.IsPrimary,e.EventID
           FROM EventTable e NOT INDEXED JOIN FactTypeTable f ON f.FactTypeID=e.EventType
           JOIN PlaceTable p ON p.PlaceID=e.PlaceID
           WHERE e.OwnerType=0 AND f.GedcomTag IN ('BIRT','BAPM','CHR')
           ORDER BY e.IsPrimary DESC,e.EventID'''
    for person,tag,place,primary,event in db.execute(sql):
        if place: result.setdefault(person,{}).setdefault('birth' if tag=='BIRT' else 'bapt',place)
    return result

def profile_details(model,p):
    record=getattr(model,'records',{}).get(p)
    if record is None: record=getattr(model,'transferred_records',{}).get(p)
    if record is not None:
        return (record.get('Birth Place',''),record.get('Baptism Place',''), '\n'.join(f'{k}: {v}' for k,v in record.items() if v),record.get('Profile ID',''))
    places=getattr(model,'profile_places',{}).get(p,{})
    return places.get('birth',''),places.get('bapt',''),'',str(p) if p and p not in getattr(model,'synthetic',()) else ''
