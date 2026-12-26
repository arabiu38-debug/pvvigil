# pvvigil

**Status: v1.0.0, released 2026-09-03. Author-verified.**
**This tree is 1.0.1.dev0: post-release fixes from a review, NOT author-verified.
See [`CHANGELOG.md`](CHANGELOG.md).**
**No hardware has been built. Every number in this repository is simulated.**

An open-hardware eight-channel source-measure instrument for ageing thin-film
photovoltaic modules and minimodules under a declared ISOS stability protocol.

Roughly 96 USD per channel in parts.

## The problem

Stability data for perovskite photovoltaics is hard to compare between groups
because test conditions and reporting are inconsistent — the observation that
motivated the 2020 ISOS consensus statement in the first place. That statement
gives the field a shared vocabulary of protocols and a reporting checklist.
What it cannot do is make an instrument enforce them.

So a run gets launched as ISOS-L-3, the chamber loses humidity control in week
three, and the paper still says ISOS-L-3 — not through anyone's bad faith, but
because nothing in the measurement chain was watching.

## What pvvigil does about it

The operator declares the protocol **before** the run. Then:

1. **Preflight.** The instrument refuses to start a run its sensors cannot
   support. Declaring ISOS-L-3 without a humidity sensor fails immediately,
   not six weeks later.
2. **Enforcement during the run.** Conditions are recorded against the
   protocol's tolerance bands, sample by sample.
3. **Honest downgrade.** If the conditions drift, the run's own metadata
   records the protocol it *achieved*, not the one it declared. The
   verdict travels with the data.
4. **Checklist by construction.** Every run emits an ISOS reporting checklist
   with about half the fields already filled in and the rest explicitly marked
   as needing the operator — so a half-complete checklist looks half-complete
   instead of looking finished.

In the bundled demonstration, run B is launched as ISOS-L-3, the simulated
chamber loses humidity control at 300 h, and the run reports itself as
**ISOS-L-2** with the reason attached.

## Why modules, not cells

Two good open-hardware stability loggers already exist — the 12-channel MPPT
logger from IEEE PVSC 48 (2021) and `perovskino` — and both target cells, with
compliance around 3 V. A seven-sub-cell 11 cm² minimodule runs near 8 V
open-circuit, so neither can reach its Voc.

pvvigil spans −2.0 to +14.5 V at ±200 mA per channel, four-quadrant, with
four-wire Kelvin sensing and a hardware compliance clamp. The negative rail is
there so reverse-bias (ISOS-V) holds are possible at all.

## Quick start

```bash
git clone <repository-url> && cd pvvigil
pip install -e firmware/ -e analysis/
sudo apt-get install ngspice          # for the front-end validation

python code/00_bom.py                 # bill of materials
python code/01_validate_frontend.py   # SPICE checks C1-C4
python code/02_run_demo.py            # simulated ISOS campaign (~6 s)
python code/03_qa.py                  # QA report and stats.json
python code/04_figures.py             # figures
npm install docx && node code/05_report.js   # technical report
python -m pytest tests/ -q            # 58 tests
```

Running a protocol against the simulated backend:

```python
from pvvigil import Run, RunConfig, get_backend
from pvvigil.hal.base import Environment

hal = get_backend("sim", n_channels=8)      # or "pi" on real hardware
cfg = RunConfig(run_id="my_run", protocol="ISOS-L-3", bias="mppt",
                duration_h=1000.0, sample_interval_s=900.0,
                jv_interval_s=86400.0)
# the simulated chamber: 65 C, 24 C ambient, 50 % RH, 1 sun
chamber = lambda t: Environment(65.0, 24.0, 50.0, 1000.0)
meta = Run(hal, cfg, "out/").execute(environment_fn=chamber)

print(meta["conformance"]["achieved_protocol"])
```

The simulated backend runs in simulated time, so this takes a few seconds. On
real hardware the same call takes the declared 1000 h: the logger waits out
each sample interval and timestamps every row from the clock.

Analysing any logger's output:

```python
import pvvigil_analysis as pva

run  = pva.load_run("out/", "my_run")
perf = pva.jv_performance(run["jv"], direction="reverse")
m    = pva.compute_metrics(perf["elapsed_h"], perf["pmax_W"])

m["T80"]["value_h"]        # 80 % of initial
m["Ts80"]["value_h"]       # 80 % of the post-burn-in peak
m["burn_in_h"]             # fitted, not eyeballed
```

Metrics that cannot be computed return a **reason**, not a null.

## What is in the box

| Path | Contents |
| --- | --- |
| `hardware/DESIGN.md` | Design rationale, envelope, per-channel front end |
| `hardware/spice/` | ngspice deck and validation of the analog front end |
| `hardware/bom/` | Costed bill of materials, 32 line items |
| `firmware/pvvigil/` | Protocol registry, conformance engine, MPPT, sweeps, logger |
| `analysis/pvvigil_analysis/` | Metrics, checklist export, run loading |
| `docs/ASSEMBLY.md` | Stage-by-stage build with acceptance criteria |
| `docs/CALIBRATION.md` | Traceable calibration, ordered by what drifts |
| `docs/CODEBOOK.md` | Every column, every derived quantity |
| `docs/LIMITATIONS.md` | Read this before trusting anything |
| `code/` | Numbered pipeline, runnable top to bottom |

18 protocols are encoded: ISOS-D, -L, -T, -O, -LC and -V, at three
sophistication levels each.

## Three things the simulation caught

The front end was validated in ngspice before any of it was committed, and
that is where two defects surfaced that inspection had missed, and a third
was later found in how the simulation was read:

- Without a compliance limiter, a sweep past Voc runs to several amps — enough
  to destroy the module and saturate the shunt amplifier.
- The limiter transistors cannot share a drive node with the output pair;
  their base–collector junctions forward-bias in the opposite quadrant and
  steal about 9 mA even at Isc. That is a 28 % current error that would have
  looked, on the bench, like a calibration problem.
- The clamp point cannot be read from the output-transistor currents. v1.0
  did that, with an unbounded amplifier model, and reported a 266 mA clamp.
  Measured at the current-sense shunt with the amplifier limited to its rails,
  the clamp is at 123 mA, inside the 200 mA envelope. The limiter has to be
  redesigned; see `hardware/DESIGN.md` §9.

A fourth came out of the demonstration run: dark-storage protocols age in the
dark but must be *characterised* under light, or every T80 is a
divide-by-zero. Hence the characterisation-lamp relay.

## Sources

- Khenkin et al., *Nature Energy* **5**, 35–49 (2020) — ISOS consensus
  statement. Protocol semantics and the reporting checklist.
- Component datasheets, cited per line in `hardware/bom/bom.csv`.
- Prior open hardware, delimited against in `hardware/DESIGN.md` §1.

The protocol encoding is the author's reading of the consensus statement, not
a normative standard, and is not endorsed by the ISOS community or any
standards body.

## Limitations

No board has been fabricated. No PCB has been routed. The Raspberry Pi drivers
are written against datasheets and raise `NotImplementedError` rather than
returning plausible numbers. No schematic file ships yet; the design exists as
`hardware/DESIGN.md`, the BOM and the single-channel SPICE deck. Every
performance figure here is a circuit simulation or a device model. Open
hardware design issues are listed in `hardware/DESIGN.md` §9.

Full list: [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md). Read it first.

Hardware realisation is contingent on a funding decision expected January
2027. If it does not come, v1.0 stands as a design release — the conformance
engine, metrics and checklist exporter work against data from any logger and
do not depend on pvvigil hardware existing.

## Licence

| Component | Licence |
| --- | --- |
| Hardware design | CERN-OHL-W v2 |
| Firmware and analysis code | MIT |
| Documentation and report | CC BY 4.0 |

## Citation

See `CITATION.cff`. An archival DOI is minted on deposit and recorded there
and in `docs/evidence_log_row.csv`.

## Maintainer

Abdulai Rabiu · ORCID [0000-0002-3739-140X](https://orcid.org/0000-0002-3739-140X)
· Wright Center for Photovoltaics Innovation and Commercialization, Department
of Physics & Astronomy, University of Toledo.

## AI assistance

AI assisted with code, SPICE deck construction, documentation drafting, and
formatting. The author made every design and analytic decision and verified
every number. Disclosure is repeated in the report per venue policy.
