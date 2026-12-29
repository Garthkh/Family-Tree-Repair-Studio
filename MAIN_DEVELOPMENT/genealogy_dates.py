from datetime import date, datetime
import re
MONTHS = 'January February March April May June July August September October November December'.split()
def normal_date(value):
    if value is None: return ''
    if isinstance(value, date): return f'{value.day} {MONTHS[value.month-1]} {value.year:04d}'
    value = str(value).strip()
    if not value or re.fullmatch(r'\?+',value): return ''
    original = value
    m = re.match(r'(?i)^(abt\.?|about)\s+', value)
    prefix = 'Abt. ' if m else ''
    if m: value = value[m.end():]
    def month_number(v):
        return int(v) if v.isdigit() else next(i for i,m in enumerate(MONTHS,1) if v.lower() in (m.lower(),m[:3].lower()))
    try:
        if re.fullmatch(r'\d{4}',value) and int(value)>0: return prefix+value
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):
            d=date.fromisoformat(value); return f'{prefix}{d.day} {MONTHS[d.month-1]} {d.year:04d}'
        parts=re.split(r'[/\s]+',value)
        if len(parts) in (2,3) and re.fullmatch(r'\d{4}',parts[-1]):
            y=int(parts[-1]); n=month_number(parts[-2]); d=date(y,n,int(parts[0]) if len(parts)==3 else 1)
            return prefix+(f'{d.day} ' if len(parts)==3 else '')+f'{MONTHS[n-1]} {y:04d}'
    except (ValueError,StopIteration): pass
    raise ValueError('Invalid date: '+original+'. Use dd/mm/yyyy, mm/yyyy, yyyy or Abt. yyyy.')
