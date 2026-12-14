# Flight Reliability Audit
**Question:** Do busy U.S. origin airports still rank the same once their departure schedules are compared on the same basis?

- In January–February 2024, **20.03%** of completed flights with known status arrived at least 15 minutes late. With cancellations and diversions included, **21.97%** of all reported flights with known outcomes were disrupted (234,299 of 1,066,492). These rates use different denominators: the gap is not the cancellation rate.
- We fixed the ten busiest origins and a common schedule from January–February, then reused both in March. At Charlotte (CLT), March disruption was **24.87% raw vs 23.35% adjusted**, moving from seventh to fifth-lowest among the ten airports. Three of the ten March ranks changed.
- This is descriptive. It does not account for airline, route, weather, seasonality or number of passengers. One held-out month is not evidence that adjustment makes future rankings stable.

![Raw and adjusted disruption rates across ten airports](results/airport_standardization.png)

## Explore
1. Download and open [dashboard.html](dashboard.html) in a browser. It works offline.
2. Open [flight_reliability.ipynb](flight_reliability.ipynb) with the extracted project as its working directory. Its default cells reproduce the headline results directly from the bundled aggregate CSVs. No raw data or API key is needed. For a full rebuild, follow the steps below.
3. Try the five-minute CLT exercise in [INTERVIEW.md](INTERVIEW.md) before discussing this in an interview.

## Rebuild from official data
Use Python 3.12. Install the analysis dependencies and run the stages from the project directory:

```sh
python -m pip install -r requirements.txt
python stage1.py
python verify_stage1.py
python stage2.py
python verify_stage2.py
```

The builders download Jan–Mar 2024 Reporting Carrier ZIPs from BTS into `raw/` as needed (about 79 MB total); raw archives are not included here. For a clean rebuild without replacing the bundled output, run in a fresh copy of this folder with no `results/` directory. From the distributed folder, run `python compare_rerun.py /path/to/rebuilt/results` to compare the tables and input hashes. A changed provider archive is a different input, even if its URL is unchanged. If the automatic download fails, download the archives from the URLs in the manifests and place them at `raw/bts-2024-01.zip`, `raw/bts-2024-02.zip` and `raw/bts-2024-03.zip`. The dashboard and default notebook cells work without the downloads. Package validation details are in [VERIFICATION.md](VERIFICATION.md).

## Method and scope
SQL counts outcomes before rates are calculated. A disrupted flight is late by 15+ minutes on arrival, cancelled, or diverted. An unknown outcome stays out of the rate denominator. We selected the ten busiest origins from Jan–Feb known outcomes and used pooled Jan–Feb shares across local scheduled departure bands × weekday/weekend as weights. Four bands lacked common support; the prespecified three-band fallback gave at least 100 known flights per origin/cell in the reference. Each March origin covered all six cells; absent cells are not imputed. Rates are weighted sums of the corresponding cell rates. [Source and reuse notes](SOURCES.md).

This is an AI-assisted portfolio project. The methods, notebooks and independent checks are included so readers can reproduce the results.
