from pathlib import Path
import argparse
import hashlib
import json
import sqlite3

import matplotlib.pyplot as plt
import pandas as pd

from stage1 import ROOT, ingest

MIN_CELL = 100
N_ORIGINS = 10
SCHEMES = {
    'four': "CASE WHEN dep_hhmm<600 THEN '00–06' WHEN dep_hhmm<1200 THEN '06–12' WHEN dep_hhmm<1800 THEN '12–18' ELSE '18–24' END",
    'three': "CASE WHEN dep_hhmm<1000 THEN '00–10' WHEN dep_hhmm<1600 THEN '10–16' ELSE '16–24' END",
}
KEY = ['origin_id','day_type','departure_band']
CELL = KEY[1:]
SQL = (ROOT/'stage2_cells.sql').read_text()
METRICS = (ROOT/'metrics.sql').read_text()

def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True)+'\n')

def read_period(raw, months, schemes):
    with sqlite3.connect(':memory:') as db:
        manifests = [ingest(db, m, raw) for m in months]
        db.executescript(METRICS)
        n, bad, unknown, observed = db.execute("""SELECT count(*), sum(
            origin_id IS NULL OR origin IS NULL OR dest_id IS NULL OR carrier_id IS NULL
            OR flight_number IS NULL OR flight_date IS NULL OR strftime('%w',flight_date) IS NULL
            OR dep_hhmm IS NULL OR dep_hhmm<0 OR dep_hhmm>2400 OR dep_hhmm%100>=60
            OR dep_hhmm<>CAST(dep_hhmm AS INTEGER) OR cancelled IS NULL OR diverted IS NULL
            OR cancelled NOT IN (0,1) OR diverted NOT IN (0,1) OR (cancelled=1 AND diverted=1)
            OR (arr15 IS NOT NULL AND arr15 NOT IN (0,1))
            OR (cancelled=0 AND diverted=0 AND arr15 IS NOT NULL AND arr_delay_minutes IS NOT NULL
                AND arr15<>(arr_delay_minutes>=15))), sum(outcome='unknown'), count(DISTINCT flight_date)
            FROM classified""").fetchone()
        assert n==sum(m['rows'] for m in manifests) and bad==0
        assert observed==sum({1:31,2:29,3:31}[m] for m in months)
        assert db.execute('SELECT count(*) FROM (SELECT origin_id FROM flights GROUP BY origin_id HAVING count(DISTINCT origin)>1)').fetchone()[0]==0
        duplicate_rows = db.execute("""SELECT coalesce(sum(n-1),0) FROM (
            SELECT count(*) n FROM flights GROUP BY flight_date,carrier_id,flight_number,origin_id,dest_id,dep_hhmm
            HAVING count(*) > 1)""").fetchone()[0]
        drops = {'exact_duplicate_excess':0,'all_cell_disruption_rate_exact_dedup':None}
        if duplicate_rows:
            exact = db.execute("""SELECT count(*)-sum(outcome='unknown'),
              sum(outcome IN ('cancelled','diverted','late')), count(*)
              FROM (SELECT DISTINCT * FROM classified)""").fetchone()
            drops={'exact_duplicate_excess':n-exact[2],
                   'all_cell_disruption_rate_exact_dedup':exact[1]/exact[0] if exact[0] else None}
        frames = {s:pd.read_sql_query(SQL.format(band=SCHEMES[s]),db) for s in schemes}
        for f in frames.values():
            assert f.total.sum()==n and f.unknown.sum()==unknown
            assert (f.total==f.known+f.unknown).all() and (f.disrupted<=f.known).all()
        return frames, {'inputs':manifests,'rows':n,'unknown':unknown,'invalid':bad,
                        'candidate_key_excess':duplicate_rows,**drops}

def make_design(frames):
    activity=frames['four'].groupby('origin_id',as_index=False).known.sum()
    top=activity.sort_values(['known','origin_id'],ascending=[False,True]).head(N_ORIGINS)
    origins=top.origin_id.tolist()
    failures={}
    for scheme, f in frames.items():
        f=f[f.origin_id.isin(origins)]
        cells=f[CELL].drop_duplicates().sort_values(CELL)
        assert len(cells)==(8 if scheme=='four' else 6)
        all_keys=pd.DataFrame({'origin_id':origins}).merge(cells,how='cross')
        grid=all_keys.merge(f,on=KEY,how='left')
        passes=grid.known.fillna(0).ge(MIN_CELL)
        common=grid.assign(passes=passes).groupby(CELL).passes.all()
        failures[scheme]=int((~passes).sum())
        if common.all() or scheme=='three':
            use=common[common].reset_index()[CELL]
            f=f.merge(use,on=CELL)
            assert len(use)>0
            w=f.groupby(CELL,as_index=False).known.sum().rename(columns={'known':'reference_known'})
            w['weight']=w.reference_known/w.reference_known.sum()
            assert abs(w.weight.sum()-1)<1e-12
            codes=f[['origin_id','code']].drop_duplicates().set_index('origin_id').code
            assert codes.index.is_unique and codes.is_unique and len(codes)==N_ORIGINS
            return {'method':'stage2-v1','period':'2024-01 to 2024-02',
                    'origin_ids':origins,'labels':{str(k):v for k,v in codes.items()},
                    'minimum_reference_known_per_cell':MIN_CELL, 'failed_reference_cells':failures,
                    'scheme':scheme,'possible_cells':len(cells),'weights':w.to_dict('records')}

def score(f, design, period):
    ids=design['origin_ids']
    f=f[f.origin_id.isin(ids)]
    assert all(design['labels'][str(a)]==b for a,b in f[['origin_id','code']].drop_duplicates().itertuples(index=False,name=None))
    w=pd.DataFrame(design['weights'])
    wanted=pd.DataFrame({'origin_id':ids}).merge(w,how='cross')
    grid=wanted.merge(f,on=KEY,how='left',validate='one_to_one')
    grid[['total','known','disrupted','unknown']]=grid[['total','known','disrupted','unknown']].fillna(0).astype(int)
    grid['rate']=grid.disrupted/grid.known.replace(0,float('nan'))
    grid['weighted']=grid.weight*grid.rate
    rows=[]
    for airport in ids:
        b=f[f.origin_id.eq(airport)]
        a=grid[grid.origin_id.eq(airport)]
        support=int(a.known.sum())
        denom=int(b.known.sum())
        n_zero=int(a.known.eq(0).sum())
        row={'period':period,'origin_id':airport,'airport':design['labels'][str(airport)],
             'raw_all_n':denom,'raw_all':b.disrupted.sum()/denom if denom else None,
             'matched_n':support,'matched_disrupted':int(a.disrupted.sum()),
             'matched_raw':a.disrupted.sum()/support if support else None,
             'standardized':a.weighted.sum() if not n_zero else None,
             'coverage':support/denom if denom else None,'empty_cells':n_zero,
             'cells_under_reference_threshold':int(a.known.lt(MIN_CELL).sum())}
        assert support<=denom and a.weight.between(0,1).all()
        if not n_zero:
            assert a.rate.min()-1e-12<=row['standardized']<=a.rate.max()+1e-12
        rows.append(row)
    out=pd.DataFrame(rows)
    for k in ('raw_all','matched_raw','standardized'):
        out[k+'_rank']=out[k].rank(method='min').astype('Int64')
    out['adjustment_pp']=100*(out.standardized-out.matched_raw)
    grid.insert(0,'period',period)
    return out,grid

def rank_stats(frame):
    joined=frame.dropna(subset=['matched_raw','standardized'])
    a=joined.matched_raw.rank(); b=joined.standardized.rank()
    return {'rank_rho_raw_adjusted':float(a.corr(b)), 'rank_changes':int((a!=b).sum()),
            'worst_3_raw':joined.nlargest(3,'matched_raw').airport.tolist(),
            'worst_3_adjusted':joined.nlargest(3,'standardized').airport.tolist(),
            'coverage_min':float(frame.coverage.min()),'cells_under_ref_threshold':int(frame.cells_under_reference_threshold.sum()),
            'empty_cells':int(frame.empty_cells.sum()),'unranked_origins':int(frame.standardized.isna().sum())}

def chart(ref, holdout, out):
    fig,axes=plt.subplots(1,2,figsize=(11.2,5.7),sharex=True,sharey=True,layout='constrained')
    codes=ref.sort_values('standardized',ascending=False).airport.tolist()
    for ax,d,title in zip(axes,(ref,holdout),('Jan–Feb reference','March holdout')):
        d=d.set_index('airport').reindex(codes)
        for i,r in enumerate(d.itertuples()):
            ax.plot([100*r.matched_raw,100*r.standardized],[i,i],color='#8EA0AB',lw=1.8,zorder=1)
        ax.scatter(100*d.matched_raw,range(len(codes)),color='#527A90',s=50,label='Raw, matched flights',zorder=2)
        ax.scatter(100*d.standardized,range(len(codes)),marker='D',color='#C56131',s=43,label='Fixed schedule mix',zorder=3)
        ax.set_yticks(range(len(codes)),codes); ax.set_title(title,loc='left',weight='bold'); ax.grid(axis='x',alpha=.22)
        ax.set_xlabel('Disrupted reported flights (%)')
    axes[0].legend(loc='upper center',bbox_to_anchor=(.5,-.16),ncols=2,frameon=False,fontsize=9)
    fig.suptitle('Do airport rankings survive a common schedule mix?',x=.07,ha='left',weight='bold',fontsize=16)
    fig.savefig(out/'airport_standardization.png',dpi=150)
    plt.close(fig)

def run(raw, out):
    out.mkdir(parents=True,exist_ok=True);raw.mkdir(parents=True,exist_ok=True)
    base, manifest=read_period(raw,(1,2),tuple(SCHEMES))
    design=make_design(base)
    path=out/'stage2-design.json'
    write_json(path,design)
    frozen_sha=hashlib.sha256(path.read_bytes()).hexdigest()
    ref,ref_cells=score(base[design['scheme']],design,'2024-01/02')
    # March is first loaded after selection, support, weights and reference outputs are frozen.
    hold,hold_manifest=read_period(raw,(3,),(design['scheme'],))
    assert hashlib.sha256(path.read_bytes()).hexdigest()==frozen_sha
    test,test_cells=score(hold[design['scheme']],design,'2024-03')
    assert list(ref.origin_id)==list(test.origin_id)
    comparable=ref[['origin_id','matched_raw','standardized']].merge(
               test[['origin_id','matched_raw','standardized']],on='origin_id',suffixes=('_ref','_march')).dropna()
    temporal={k:float(comparable[k+'_ref'].rank().corr(comparable[k+'_march'].rank())) for k in ('matched_raw','standardized')}
    pd.concat([ref,test]).to_csv(out/'airport_disruption.csv',index=False,float_format='%.10f')
    pd.concat([ref_cells,test_cells]).to_csv(out/'airport_cells.csv',index=False,float_format='%.10f')
    chart(ref,test,out)
    report={'reference':manifest,'holdout':hold_manifest,'frozen_design_sha256':frozen_sha,'scheme':design['scheme'],
            'comparison':{'reference':rank_stats(ref),'march':rank_stats(test),'temporal_rank_rho':temporal,
                          'comparable_origins':len(comparable)}}
    write_json(out/'stage2.json',report)
    print(json.dumps(report,indent=2,sort_keys=True))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--raw',type=Path,default=ROOT/'raw')
    p.add_argument('--out',type=Path,default=ROOT/'results')
    a=p.parse_args();run(a.raw,a.out)

