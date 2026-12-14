# Verification · 14 December 2026
- Rebuilt in a new directory using only the three cached official input archives. Compared all analytical CSV files byte-for-byte, the frozen reference design, both manifests (except Stage 1 environment metadata), and their recorded source hashes. Stage 1 independent arrival-minute check and Stage 2 independent CSV/common-mix checks passed.
- Executed all notebook cells in a fresh IPython shell with the bundled CSVs; no raw inputs were used for the walkthrough. SQL reproduced the ten March rates, three rank changes and the Charlotte example.
- Checked the dashboard's HTML table and both embedded image payloads against the result files. Inspected both charts visually. A browser render of the full HTML was not verified on this machine.
- A fresh download attempted during validation returned BTS HTTP 503; the clean rerun used copies of the original files, not newly downloaded files. The original hashes are recorded in the manifests.
- Only code, documentation, graphics and aggregate outputs are bundled. No raw data or credentials.
