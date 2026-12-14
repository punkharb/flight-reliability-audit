"""Generate the portable notebook and offline static dashboard from checked aggregates."""
import base64
import csv
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
R = ROOT / "results"
cells = []
def md(source):
    cells.append(dict(cell_type="markdown", id=f"step-{len(cells)}", metadata={}, source=source))
def code(source):
    cells.append(dict(cell_type="code", id=f"step-{len(cells)}", metadata={}, source=source,
                      execution_count=None, outputs=[]))

md("# Flight Reliability Audit\nRecompute the key results from the included aggregates. Run with this folder as the working directory. For a raw rebuild, see README.md.")
code("""from pathlib import Path
import sqlite3
import pandas as pd
from IPython.display import display, Image
R = Path('results')
airport = pd.read_csv(R/'airport_disruption.csv')
cells = pd.read_csv(R/'airport_cells.csv')
kpis = pd.read_csv(R/'kpis.csv')
print(kpis[kpis['kind'].eq('all')][['scheduled','known','late','arrival_delay_rate_completed','disruption_rate_known']].to_string(index=False))""")
md("## Why rates differ\nArrivals with known status and flights with known outcomes are different populations. The difference is not the cancellation rate.")
code("""display(Image(filename=str(R/'baseline.png')))""")
md("## Hold the mix constant\nPool January–February schedule weights. Compare March raw rates (each airport's own mix) with rates using the same frozen mix for all airports.")
code("""with sqlite3.connect(':memory:') as cx:
    cells.to_sql('cells', cx, index=False)
    march = pd.read_sql_query('''
        SELECT code AS airport,
          100.0 * SUM(disrupted)/SUM(known) AS raw_pct,
          CASE WHEN COUNT(*)=6 AND MIN(known)>0 AND abs(SUM(weight)-1)<1e-8
               THEN 100.0 * SUM(weight * (1.0 * disrupted/known))
          END AS adjusted_pct
        FROM cells WHERE period='2024-03'
        GROUP BY origin_id, code ORDER BY adjusted_pct
    ''', cx)
assert len(march) == 10 and march.adjusted_pct.notna().all()
march['raw_rank'] = march.raw_pct.rank(method='min').astype(int)
march['adjusted_rank'] = march.adjusted_pct.rank(method='min').astype(int)
checked = march.merge(airport[airport.period.eq('2024-03')], on='airport', validate='one_to_one')
assert (abs(checked.raw_pct - 100*checked.matched_raw) < 1e-6).all()
assert (abs(checked.adjusted_pct - 100*checked.standardized) < 1e-6).all()
assert (march.raw_rank != march.adjusted_rank).sum() == 3
display(march.round(2))
display(Image(filename=str(R/'airport_standardization.png')))""")
md("## Try it: Charlotte\nSum disruptions and known flights first for the raw rate. Then sum each rate × its frozen weight. Explain why this is not a causal comparison.")
code("""clt = cells.loc[(cells.period == '2024-03') & (cells.code == 'CLT')].copy()
assert len(clt) == 6
clt['calculated_rate'] = clt.disrupted/clt.known
display(clt[['day_type','departure_band','disrupted','known','weight','calculated_rate']].round(4))
print(f'Raw: {clt.disrupted.sum()/clt.known.sum():.2%}')
print(f'Adjusted: {(clt.calculated_rate*clt.weight).sum():.2%}')""")
nb = dict(cells=cells, metadata={"kernelspec":{"display_name":"Python 3","language":"python","name":"python3"},
          "language_info":{"name":"python"}}, nbformat=4, nbformat_minor=5)
(ROOT/"flight_reliability.ipynb").write_text(json.dumps(nb, indent=2)+"\n")

with (R/"airport_disruption.csv").open() as f:
    march = [r for r in csv.DictReader(f) if r["period"] == "2024-03"]
def img(name, alt):
    body = base64.b64encode((R/name).read_bytes()).decode("ascii")
    return f'<img src="data:image/png;base64,{body}" alt="{alt}">'
rows = "\n".join(
    f'<tr class="{"focus" if r["airport"]=="CLT" else ""}"><th scope="row">{html.escape(r["airport"])}</th>'
    f'<td>{float(r["matched_raw"]):.2%}</td><td>{float(r["standardized"]):.2%}</td>'
    f'<td>{int(r["matched_raw_rank"])} → {int(r["standardized_rank"])}</td></tr>'
    for r in sorted(march, key=lambda r:int(r["standardized_rank"])))
page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Flight Reliability Audit</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f2f6f9;color:#142c3c;font:16px/1.5 system-ui,sans-serif}}
main{{max-width:1080px;margin:auto;padding:3rem 1.15rem}}h1{{font-size:clamp(2rem,6vw,4rem);letter-spacing:-.04em;line-height:1.05;margin:0}}h2{{line-height:1.2}}
.eyebrow{{text-transform:uppercase;letter-spacing:.14em;color:#426477;font-size:.82rem;font-weight:700}}
.sub{{max-width:62ch}}.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:.8rem}}
article,section{{background:white;border:1px solid #cbd8df;border-radius:14px;padding:1rem 1.25rem}}
article strong{{font-size:2rem;color:#07526a;display:block}}section{{margin-top:1.1rem}}
img{{display:block;width:100%;height:auto}}table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
th,td{{text-align:left;padding:.42rem;border-bottom:1px solid #dce4e8}}.focus{{background:#ffeddc}}.muted{{color:#435c69}}
</style></head><body><main><p class="eyebrow">BTS reporting carriers · U.S. · Jan–Mar 2024</p>
<h1>Flight Reliability Audit</h1><p class="sub">A flight can be disrupted without arriving late. An airport can move in the rankings when we compare it using the same departure schedule as its peers.</p>
<div class="grid">
<article><strong>20.03%</strong>Late arrivals among completed flights with known status (Jan–Feb)</article>
<article><strong>21.97%</strong>Late, cancelled or diverted among reported flights with known outcomes (Jan–Feb)</article>
<article><strong>3 of 10</strong>March airport ranks changed under a common schedule</article></div>
<section><h2>One dataset, two denominators</h2>{img("baseline.png","Jan–Feb overall and monthly arrival delay and disruption rates.")}</section>
<section><h2>Ten airports under the same schedule</h2>
<p class="muted">January–February defines the weights; March uses the same weights with no refitting. Charlotte drops by 1.53 percentage points in March after adjustment.</p>
{img("airport_standardization.png","Ten airport raw and schedule-adjusted disruption rates in the reference and holdout periods. The March values are tabulated below.")}
<h3>March disruption by airport</h3><p>Rank 1 is lowest disruption among these ten airports.</p>
<table><thead><tr><th scope="col">Airport</th><th scope="col">Raw</th><th scope="col">Adjusted</th><th scope="col">Rank</th></tr></thead><tbody>{rows}</tbody></table></section>
<section><h2>What this does not tell us</h2><p>These are reported flights, not passengers. This comparison does not control for airline, route, weather or seasonality and does not identify a cause. One holdout month is not enough to establish stable rankings.</p></section>
</main></body></html>"""
(ROOT/"dashboard.html").write_text(page)
