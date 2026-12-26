# Pipeline

Run in order. Each script is independently runnable and idempotent.

| Script | Produces | Runtime |
| --- | --- | --- |
| `00_bom.py` | `hardware/bom/bom.csv`, `bom_summary.json` | instant |
| `01_validate_frontend.py` | `hardware/spice/frontend_validation.json`, `jv_simulated.csv` | ~2 s (needs ngspice) |
| `02_run_demo.py` | three simulated runs in `data/processed/` | ~6 s |
| `03_qa.py` | `data/processed/qa_report.txt`, `paper/stats.json`, per-run checklists | ~10 s |
| `04_figures.py` | `paper/figures/*.png` (add `--provisional` to watermark unverified rebuilds) | ~5 s |
| `05_report.js` | `paper/pvvigil_report.docx` (add `--provisional`; needs `npm install docx`) | ~3 s |

`../run-docker.sh pipeline` runs all six in a container that has ngspice and
`docx` installed (see the main README).

`03` must run before `04` and `05`: both read every number they print from
`paper/stats.json`, so no figure caption or sentence can drift from the data.
