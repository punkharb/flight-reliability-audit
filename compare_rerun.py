"""Check a clean rebuild against the distributed results."""
import argparse
import json
from pathlib import Path

baseline = Path(__file__).resolve().parent / "results"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("rerun", type=Path, help="Path to the rebuilt results directory")
args = parser.parse_args()
for name in ("kpis.csv", "stage2-design.json", "stage2.json", "airport_cells.csv", "airport_disruption.csv"):
    if (args.rerun / name).read_bytes() != (baseline / name).read_bytes():
        raise SystemExit("Mismatch: " + name)
a, b = (json.loads((d / "stage1.json").read_text()) for d in (baseline, args.rerun))
for k in ("method", "months", "checks", "baseline"):
    if a[k] != b[k]:
        raise SystemExit("Stage 1 mismatch: " + k)
print("Matched both sets of source hashes, the frozen design, all analytical CSVs, and both analytical manifests.")
