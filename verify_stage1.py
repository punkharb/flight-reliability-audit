from pathlib import Path
from collections import Counter
import json
import math
import sqlite3
import zipfile
import pandas as pd

ROOT=Path(__file__).resolve().parent
baseline=json.loads((ROOT/'results/stage1.json').read_text())['baseline']
actual=Counter()
for month in ('01','02'):
    with zipfile.ZipFile(ROOT/f'raw/bts-2024-{month}.zip') as z:
        name=next(x for x in z.namelist() if x.endswith('.csv'))
        with z.open(name) as f:
            d=pd.read_csv(f,usecols=['Cancelled','Diverted','ArrDelayMinutes'])
    completed=d.Cancelled.eq(0)&d.Diverted.eq(0)
    actual.update({
        'scheduled':len(d),
        'cancelled':int(d.Cancelled.eq(1).sum()),
        'diverted':int((d.Cancelled.eq(0)&d.Diverted.eq(1)).sum()),
        'late':int((completed&d.ArrDelayMinutes.ge(15)).sum()),
        'on_time':int((completed&d.ArrDelayMinutes.lt(15)).sum()),
        'unknown':int((completed&d.ArrDelayMinutes.isna()).sum())})
assert all(actual[k]==baseline[k] for k in actual), (actual,baseline)
assert math.isclose(actual['late']/(actual['on_time']+actual['late']),baseline['arrival_delay_rate_completed'])
assert math.isclose((actual['late']+actual['diverted']+actual['cancelled'])/(actual['scheduled']-actual['unknown']),baseline['disruption_rate_known'])
with sqlite3.connect(':memory:') as conn:
    conn.execute('CREATE TABLE flights(flight_date,origin,dest,cancelled,diverted,arr15,dep_hhmm)')
    for c,d,a in [(1,0,None),(0,1,None),(0,0,0),(0,0,1),(0,0,None)]:
        conn.execute("INSERT INTO flights VALUES('2024-01-01','AAA','BBB',?,?,?,620)",(c,d,a))
    conn.executescript((ROOT/'metrics.sql').read_text())
    got=conn.execute("SELECT scheduled,known,unknown,arrival_delay_rate_completed,disruption_rate_known FROM kpis WHERE kind='all'").fetchone()
    assert got==(5,4,1,.5,.75),got
print('Verified: independent ArrDelayMinutes aggregates, both denominators, and missing-outcome unit fixture.')
