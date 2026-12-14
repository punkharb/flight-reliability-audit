from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import calendar
import hashlib
import json
import sqlite3
import sys
import urllib.request
import zipfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent
URL = ('https://www.transtats.bts.gov/PREZIP/'
       'On_Time_Reporting_Carrier_On_Time_Performance_1987_present_2024_{}.zip')
COLS = dict(FlightDate='flight_date', DOT_ID_Reporting_Airline='carrier_id',
            Flight_Number_Reporting_Airline='flight_number', OriginAirportID='origin_id',
            DestAirportID='dest_id', Origin='origin', Dest='dest', CRSDepTime='dep_hhmm',
            Cancelled='cancelled', Diverted='diverted', ArrDel15='arr15',
            ArrDelayMinutes='arr_delay_minutes')
METHOD_VERSION = 'stage1-v1'
MONTHS = (1, 2)  # March is deliberately absent from this run.

def ingest(conn, month, raw):
    path = raw/f'bts-2024-{month:02}.zip'
    if not path.exists():
        temp = path.with_suffix('.tmp')
        with urllib.request.urlopen(URL.format(month), timeout=45) as source, temp.open('wb') as out:
            for b in iter(lambda: source.read(1<<20), b''):
                out.write(b)
        temp.replace(path)
    with path.open('rb') as f:
        sha = hashlib.file_digest(f, 'sha256').hexdigest()
    with zipfile.ZipFile(path) as z:
        picks = [n for n in z.namelist() if n.lower().endswith('.csv')]
        assert len(picks) == 1, picks
        total = 0
        with z.open(picks[0]) as csv:
            for frame in pd.read_csv(csv, usecols=list(COLS), chunksize=100000,
                                     dtype={'Flight_Number_Reporting_Airline':'string'}):
                frame = frame.rename(columns=COLS)
                dates = pd.to_datetime(frame.flight_date, format='%Y-%m-%d', errors='raise')
                assert (dates.dt.year.eq(2024) & dates.dt.month.eq(month)).all()
                frame.to_sql('flights', conn, if_exists='append', index=False)
                total += len(frame)
    return {'month':f'2024-{month:02}', 'source':URL.format(month), 'sha256':sha, 'csv':picks[0], 'rows':total}

def build(months, raw, out):
    out.mkdir(parents=True,exist_ok=True)
    raw.mkdir(parents=True,exist_ok=True)
    with sqlite3.connect(':memory:') as conn:
        manifest = [ingest(conn,m,raw) for m in months]
        conn.executescript((ROOT/'metrics.sql').read_text())
        cols = ('flight_date,carrier_id,flight_number,origin_id,dest_id,dep_hhmm')
        conn.execute(f'CREATE INDEX key_candidate ON flights ({cols})')
        def one(query):
            cursor=conn.execute(query)
            return dict(zip([d[0] for d in cursor.description],cursor.fetchone()))
        dq=one('''SELECT count(*) n, min(flight_date) first_date, max(flight_date) last_date,
          count(DISTINCT flight_date) observed_dates,
          count(DISTINCT origin_id) origins, count(DISTINCT carrier_id) carriers,
          sum(flight_date IS NULL OR carrier_id IS NULL OR flight_number IS NULL
            OR origin_id IS NULL OR dest_id IS NULL OR dep_hhmm IS NULL) missing_candidate_key,
          sum(cancelled IS NULL OR cancelled NOT IN (0,1)
            OR diverted IS NULL OR diverted NOT IN (0,1)) invalid_status_flags,
          sum(cancelled=1 AND diverted=1) both_cancelled_diverted,
          sum(arr15 IS NULL) arr15_missing_all,
          sum(cancelled=0 AND diverted=0 AND arr15 IS NULL) arr15_missing_completed,
          sum(arr15 IS NOT NULL AND arr15 NOT IN (0,1)) arr15_invalid_non_null,
          sum(cancelled=0 AND diverted=0 AND arr15 IS NOT NULL AND arr_delay_minutes IS NOT NULL
            AND arr15 <> (arr_delay_minutes>=15)) arr15_vs_minutes_mismatch,
          sum(dep_hhmm IS NULL OR dep_hhmm<0 OR dep_hhmm>2400 OR cast(dep_hhmm AS integer)%100>=60
            OR dep_hhmm<>cast(dep_hhmm AS integer)) invalid_departure_time,
          sum(dep_hhmm=2400) departure_2400
          FROM flights''')
        key_groups=one(f'''SELECT count(*) AS duplicate_candidate_key_groups,
                          coalesce(sum(n-1),0) AS excess_rows
                          FROM (SELECT count(*) n FROM flights GROUP BY {cols} HAVING count(*)>1)''')
        dq.update(key_groups)
        assert dq['n']==sum(m['rows'] for m in manifest)
        assert dq['observed_dates']==sum(calendar.monthrange(2024,m)[1] for m in months)
        assert dq['invalid_status_flags']==0 and dq['both_cancelled_diverted']==0
        assert dq['arr15_invalid_non_null']==0 and dq['arr15_vs_minutes_mismatch']==0
        assert dq['missing_candidate_key']==0 and dq['invalid_departure_time']==0
        kpis=pd.read_sql_query('SELECT * FROM kpis ORDER BY kind,scheduled DESC,segment',conn)
        baseline=kpis[kpis.kind=='all'].iloc[0].to_dict()
        assert baseline['scheduled']==dq['n']
        assert baseline['scheduled']==sum(baseline[k] for k in ('late','on_time','cancelled','diverted','unknown'))
        assert baseline['unknown']==dq['arr15_missing_completed']
        for kind in kpis.kind.unique():
            for col in ('scheduled','late','on_time','cancelled','diverted','unknown','known'):
                assert kpis.loc[kpis.kind==kind,col].sum()==baseline[col], (kind,col)
        kpis.to_csv(out/'kpis.csv',index=False,float_format='%.10f')
        fig,ax=plt.subplots(figsize=(9.6,4.85),layout='constrained')
        subset=kpis[kpis.kind=='month'].sort_values('segment')
        x=range(len(subset))
        ax.bar([i-.18 for i in x],subset.arrival_delay_rate_completed*100,width=.36,
                label='Late arrivals / completed with known delay status',color='#296786')
        ax.bar([i+.18 for i in x],subset.disruption_rate_known*100,width=.36,
                label='Late, cancelled or diverted / records with known outcome',color='#C66C37')
        ax.set_xticks(list(x),[f'{r.segment}\n{r.scheduled:,} reported records' for r in subset.itertuples()])
        ax.set_ylabel('Share (%)');ax.set_ylim(0,max(30,subset.disruption_rate_known.max()*115))
        ax.set_title('Flight reliability depends on the denominator',loc='left',weight='bold')
        ax.legend(loc='upper right',fontsize=9,frameon=False);ax.grid(axis='y',alpha=.26);ax.set_axisbelow(True)
        fig.savefig(out/'baseline.png',dpi=140)
        plt.close(fig)
        report={'method':METHOD_VERSION,'months':manifest,'checks':dq,'baseline':baseline,
                'software':{'python':sys.version.split()[0],'pandas':pd.__version__,
                            'sqlite':sqlite3.sqlite_version, 'matplotlib':matplotlib.__version__}}
        (out/'stage1.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
        print(json.dumps(report,indent=2,sort_keys=True))
if __name__=='__main__':
    build(MONTHS,ROOT/'raw',ROOT/'results')
