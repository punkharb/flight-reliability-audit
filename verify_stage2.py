"""Independent CSV reconciliation and hand-calculated common-mix tests."""
from pathlib import Path
import csv
import hashlib
import json
import math

import pandas as pd
from stage2 import score

root=Path(__file__).resolve().parent
out=root/'results'
design=json.loads((out/'stage2-design.json').read_text())
summary=json.loads((out/'stage2.json').read_text())
assert hashlib.sha256((out/'stage2-design.json').read_bytes()).hexdigest()==summary['frozen_design_sha256']
def read(name):
    with (out/name).open() as f:
        return list(csv.DictReader(f))

cells=read('airport_cells.csv')
rates=read('airport_disruption.csv')
expected={(w['day_type'],w['departure_band']):w for w in design['weights']}
assert math.isclose(sum(w['weight'] for w in expected.values()),1.)
for key,weight in expected.items():
    reference=[c for c in cells if c['period']=='2024-01/02' and (c['day_type'],c['departure_band'])==key]
    assert len(reference)==10 and min(int(c['known']) for c in reference)>=100
    assert sum(int(c['known']) for c in reference)==weight['reference_known']
assert len(rates)==20 and len(cells)==20*len(expected)
for a in rates:
    rows=[r for r in cells if (r['period'],r['origin_id'])==(a['period'],a['origin_id'])]
    assert len(rows)==len(expected)
    def total(k): return sum(int(c[k]) for c in rows)
    assert total('known')==int(a['matched_n'])
    assert total('disrupted')==int(a['matched_disrupted'])
    assert math.isclose(total('disrupted')/total('known'),float(a['matched_raw']),abs_tol=1e-9)
    assert math.isclose(total('known')/int(a['raw_all_n']),float(a['coverage']),abs_tol=1e-9)
    if all(int(c['known'])>0 for c in rows):
        direct=sum(expected[(c['day_type'],c['departure_band'])]['weight']*int(c['disrupted'])/int(c['known']) for c in rows)
        assert math.isclose(direct,float(a['standardized']),abs_tol=1e-9)
    else:
        assert a['standardized']==''

toy=pd.DataFrame([
 [1,'AAA','weekday','early',900,900,90,0],[1,'AAA','weekday','late',100,100,50,0],
 [2,'BBB','weekday','early',100,100,5,0],[2,'BBB','weekday','late',905,900,360,5]],
 columns=['origin_id','code','day_type','departure_band','total','known','disrupted','unknown'])
w={'origin_ids':[1,2],'labels':{'1':'AAA','2':'BBB'},'weights':[
 {'day_type':'weekday','departure_band':'early','weight':.5},
 {'day_type':'weekday','departure_band':'late','weight':.5}]}
s,_=score(toy,w,'fixture')
assert s.matched_raw_rank.tolist()==[1,2] and s.standardized_rank.tolist()==[2,1]
assert all(math.isclose(x,y) for x,y in zip(s.standardized,[.3,.225]))
assert math.isclose(s.iloc[1].raw_all,.365)
missing,_=score(toy.iloc[:-1],w,'fixture')
assert missing.iloc[1].empty_cells==1 and pd.isna(missing.iloc[1].standardized)
print('Independent reconciliation and schedule-mix reversal / missing-cell fixtures passed.')
