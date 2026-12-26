# pvvigil v1.0.0 — review

Reviewed 2026-12-25 against the working tree in `pvvigil/`. The Python and
SPICE sources match the `pvvigil-v1.0.0.tar.gz` release. The original review
changed nothing in the project and ran every rerun in a scratch copy. The
fixes came afterwards, on this branch (see Status).

## Status (branch `fix/review-findings`, 2026-12-25)

The fixes are on this branch, with regression tests: 57 tests in all, every
one passing. The 25 new ones fail on v1.0.0. See `pvvigil/CHANGELOG.md`. The
author has not verified these fixes.

| Finding | Status |
| --- | --- |
| R1 conformance gaps | Fixed |
| R2 65/85 °C setpoint | Fixed (`RunConfig.temperature_setpoint_C`) |
| R3 registry vs Table 1 | V-3 RH and level-1 ambient fixed; defaults labelled. LC-3 ambiguity and T-3 RH are noted but not judged |
| R4 J–V cadence | Fixed |
| R5 nominal time | Fixed: the schedule and timestamps come from a clock, and timing is recorded in the metadata |
| R6 lamp left on | Fixed; preflight rejects a lamp request on a backend without one. `PiHAL` still has no lamp control |
| R7 OC bisection | Fixed: tracks from the last Voc, with a dwell |
| R8 MPPT start | Fixed: seeded from the measured Vmp |
| R9 Pi autorange | Fixed: re-reads after a switch |
| R10 SPICE paths | Fixed |
| R11 SPICE currents | Measurement and amplifier model fixed. **C4 now fails: the clamp is at 123 mA.** Rlim and the limiter need redesign by the author |
| R12 voltage sense 7.2 V | Open (author); documented in DESIGN.md §9 |
| R13 −5 V rail | Open (author); documented |
| R14 ADG1219 | Open (author); the BOM now says SPDT, and the rating is unverified |
| R15 burn-in | Fixed: fitted exponential, with acceptance rules |
| R16 extrapolated T80 | Fixed: fitted after burn-in, two-model range, conservative value |
| R17 checklist | Fixed: medians; Voc, FF, PCE and hysteresis filled |
| R18 docs/release | Fixed: `--final`, scan directions, the docx dependency, test output and the schematic claims. `publish_gate.py` and the `[USERNAME]` placeholders are left for the author |

The text below is the original review of v1.0.0, unchanged.

## What the project is

pvvigil is a design for an 8-channel source-measure instrument that ages
perovskite minimodules under a declared ISOS protocol. The pieces are:

- **Firmware** (`firmware/pvvigil`). An ISOS protocol registry, a
  preflight/post-run conformance engine, a perturb-and-observe MPPT tracker,
  bidirectional J–V sweeps and a CSV/JSON logger. Two backends sit behind
  one interface: a simulated device and an unfinished Raspberry Pi HAT
  driver.
- **Analysis** (`analysis/pvvigil_analysis`). J–V parameter extraction,
  T80 / Ts80 / burn-in / extrapolated-T80 metrics and an ISOS checklist
  exporter.
- **Hardware** (`hardware/`). A design write-up, a costed BOM and an
  ngspice deck for one channel's analog front end. There is no schematic,
  netlist or PCB.
- **Pipeline** (`code/00–05`). BOM, then SPICE checks, then a simulated
  three-run campaign, then QA and `stats.json`, then figures, then a docx
  report.

The central claim is that the instrument enforces the declared protocol: it
refuses an impossible declaration and downgrades a run whose conditions
drifted.

## What I ran

| Step | Result |
| --- | --- |
| `pytest tests/` | 32 passed (0.4 s) |
| `00_bom.py` | 32 items, 771.06 USD, 96.38 USD per channel. Matches the shipped files. |
| `01_validate_frontend.py` | Fails here because ngspice isn't installed. I ran the deck in a throwaway Debian container (ngspice 44.2) instead. See R10. |
| `02_run_demo.py` | All three runs completed in about 6 s. A achieves L-3, B is downgraded to L-2, C achieves D-2. |
| `03_qa.py` | `qa_report.txt` is byte-identical to the shipped copy. |
| `04_figures.py` | Builds all four figures. The `--final` flag in VERIFICATION_RECORD doesn't exist (R18). |
| `05_report.js` | Builds once the npm package `docx` is installed, which no document mentions. |
| Repo `.venv` (Python 3.9) | `02` and `03` run fine, so the 3.10 to 3.9 change made on Nov 10 works. |

**What held up:**
- The tests pass.
- The pipeline is deterministic.
- The SPICE deck reproduces the shipped output files to within 1e-8 once
  its output path is fixed.
- The Pi driver refuses to invent readings.
- The "simulated" labelling is consistent everywhere.

The problems are in what the code checks, not in whether it runs.

How each finding was established:
- **[ran]**: confirmed by running code.
- **[read]**: read from the code.
- **[arith]**: arithmetic on the repo's own constants plus a datasheet.

---

## Findings, most serious first

### A. Conformance engine (the central claim)

**R1. The engine passes runs it should fail. [ran]**

`isos.check_conditions` in `firmware/pvvigil/protocols/isos.py`:
- judges humidity by its mean only (`frac_out_of_band` is computed but never
  used for RH);
- never looks at irradiance;
- never checks thermal cycling;
- treats missing statistics as a pass;
- skips every level whose temperature is "uncontrolled".

| Declared | Actual conditions | Verdict returned |
| --- | --- | --- |
| ISOS-L-3 | Total darkness, 65 °C, 50 % RH | conformant L-3 |
| ISOS-D-2 | 1 sun of light throughout | conformant D-2 |
| ISOS-T-3 | Constant 25 °C, no cycling | conformant T-3 |
| ISOS-L-3 | RH swinging 10–90 % (mean 50) | conformant L-3 |
| ISOS-L-3 | RH mean 50, 95 % of samples out of band (stats only) | conformant L-3 |
| ISOS-L-3 | `stats = {}` | conformant L-3 |
| ISOS-L-1 | 95 °C | conformant L-1 |

Irradiance is a required logged channel for the L, O and LC families, yet
nothing compares it with the protocol's `light` flag.

**Fix:**
- Check light against `spec.light`.
- Apply the out-of-band fraction to RH as well as temperature.
- Require that the stats a protocol needs are present.
- Check the cycling profile, or at least the temperature range, for the T
  family.

**R2. A fixed 65 °C setpoint rejects legitimate 85 °C runs. [ran]**

Khenkin et al. Table 1 lists "65, 85 °C" for D-2, D-3, V-2, V-3, L-2, L-3,
LC-2 and LC-3. The registry hard-codes 65 ± 2 °C. An ISOS-D-2 run held at
85 °C is reported as non-conformant and downgraded to D-1. The registry note
says "declare which", but `RunConfig` has nowhere to declare a setpoint.

**R3. Several protocol entries differ from the consensus statement. [read]**

I compared the registry against Table 1 of Khenkin et al., *Nat. Energy* 5,
35 (2020):

- **ISOS-V-3.** The paper gives 85 % RH. The code uses 50 ± 10 %.
- **ISOS-LC-3.** Table 1 says "< 50 %" but the text says "RH is held at 50 %",
  so the source itself is ambiguous. The code uses 50 ± 10 %.
- **ISOS-T-3.** The paper gives < 55 % RH. The code has no RH requirement.
- **Ambient levels.** The paper uses 23 ± 4 °C for D-1, V-1, L-1 and LC-1.
  The code uses 25 ± 10 or 30 ± 10 °C and never enforces either (R1).
- **pvvigil's own defaults.** I didn't find these numbers in the paper:
  - ±2 °C and ±10 % RH bands;
  - a 1 % / 5 % excursion threshold;
  - maximum J–V intervals of 24 h for most families and 1 h / 30 min /
    15 min for O-1 to O-3.

  On measurement cadence the paper says only that periodicity "depends on
  the characteristic degradation timescale of each given device". These
  choices may be reasonable, but the docs say the encoding was "checked line
  by line" against the paper. They should list these numbers as pvvigil
  defaults instead.

**R4. A 24 h J–V cadence fails its own 24 h maximum. [ran]**

Sweeps run at the first sample at or after their due time. If the sample
interval doesn't divide 86,400 s, the gap exceeds 24 h. A 240 h ISOS-L-1 run
with 1000 s samples recorded a 24.2 h gap, was judged non-conformant and got
`achieved_protocol: None`. Preflight allows `jv_interval_s ==
max_jv_interval_s`, so the default configuration sits exactly on the edge.

### B. Logger behaviour on real hardware

**R5. Time is nominal, not measured. Runs end early and timestamps are
invented. [ran]**

`Run.execute` adds `sample_interval_s` to a counter and stamps each row as
`start + t`. It never waits out the sample interval: `hal.advance` is a
no-op on hardware, and the only real sleeps are the MPPT and sweep dwells.

I recorded the total requested sleep:
- a declared 24 h ISOS-L-3 run with 60 s samples slept **7.2 h**;
- the same run with 900 s samples slept **1.2 h**.

On a board the run would finish in that wall time, while its timestamps and
`elapsed_h` claim 24 h.

The simulator has the opposite error: dwell and sweep time age the devices
on top of the sample interval. After 100 h of `elapsed_h` with 60 s samples,
the devices had aged 126.7 h. The demo uses 900 s samples, where the error
is 2 %.

The README quick start (`duration_h=1000`, default 60 s samples, real
`time.sleep`) blocks for about 15 days of real sleep. Its default simulated
environment is also dark at 25 °C, while it declares ISOS-L-3.

**Fix:** schedule against a monotonic clock, timestamp from the clock (the
RTC on hardware), and record the real elapsed time.

**R6. The characterisation lamp stays on in dark protocols. [ran]**

The lamp is only restored `if lamp is not None and environment_fn is not
None` (`logger.py` line 175). On hardware there is no `environment_fn`. An
ISOS-D-2 run with `jv_illumination_W_m2=1000` therefore aged under about
990 W/m² after its first sweep, and was still reported as conformant D-2
(because of R1).

`PiHAL` also doesn't implement `set_irradiance`. On the board, such a run
passes preflight and then raises `NotImplementedError` at the first sweep.
Preflight should check that the backend can switch a lamp.

**R7. Open-circuit hold forward-biases a lit device on every sample.
[ran]**

`_seek_oc` bisects from 0 to 14 V with no dwell. Its first probes on a lit
module are 7 V and then 10.5 V, which drives **−172 mA** of forward current
through a device rated for about 33 mA. The bisection makes 24 forced steps
per sample, per channel, for every OC protocol (all the D and T families,
and L or O runs held at OC).

Without a dwell, the readings on real hardware would also be transients.
Tracking Voc from the previous value, with small steps and a current limit,
avoids both problems.

**R8. MPPT starts from hard-coded voltages and converges slowly. [ran]**

- The tracker always starts at 5.5 V, and `mpp_fixed` is always 5.8 V,
  whatever the device.
- The tracker moves one step per sample. In my probe it took 20 updates to
  reach 99 % of the maximum power point, which is about 5 h at 900 s
  sampling. Over the first 2 h of run A, tracked power is 86–89 % of the
  J–V Pmax.
- Once converged, it holds 99.99 % of the steady-state maximum power point,
  so the algorithm itself is fine.

One related point about the metric. In run A the reverse-scan Pmax sits
about 3 % above the steady-state maximum power point, because of hysteresis.
Every lifetime metric is computed from reverse-scan Pmax.

**R9. Pi driver autorange returns the reading taken before the switch.
[read, arith]**

`PiHAL.measure` computes the current on the active range, then switches
range, then returns the old reading. The channel starts on the 100 Ω range,
whose full scale is 1.2 V ÷ (5 × 100 Ω) = 2.4 mA. A 33 mA module's first
reading after any switch to that range is therefore a clipped value, and it
gets logged. The driver should re-read after switching.

### C. SPICE validation

**R10. The validation script reads stale files on any machine but the
author's. [ran]**

`channel_frontend.cir` writes its output to `/home/claude/pvvigil/...`.
Elsewhere ngspice prints "No such file or directory", exits 0 and writes
nothing. `01_validate_frontend.py` then re-reads the shipped `out_*.txt`
and reports PASS.

To show this, I replaced the deck with garbage and put a stub `ngspice` on
the PATH. All four checks still passed. The VERIFICATION_RECORD's "clean-room
rerun" can't have re-simulated the deck.

**Fix:** use relative output paths, delete old outputs first, and fail if
they aren't rewritten.

**R11. The shipped simulation doesn't support the clamp and burden checks
(C2, C4). [ran]**

The script computes device current as `i(Vnegc) − i(Vposc)`, which is the
output-pair collector current only. The device current can also be measured
two independent ways:
- the lead drop across the 2 × 0.25 Ω leads, from the shipped `out_dc.txt`;
- the voltage across the 1 Ω shunt, from a fresh run.

Both give **3.35 A** at the top of the sweep, against the 266 mA the script
reports. The shipped JSON is consistent with this:
- two-wire error 15.9 mV ÷ 0.5 Ω = 31.8 mA;
- reported MPP current 31.5 mA;
- the difference is current flowing outside the output pair.

So:
- the "clamp at 266 mA" (C4) is not shown by this deck;
- the true shunt burden is about 3.35 V against the 2.5 V limit (C2);
- Figure 1's clamp line and the "soft knee, so size Rlim from simulation"
  rationale rest on the wrong current.

The 3.35 A doesn't predict real hardware either: it comes from an ideal,
unbounded error amplifier, whose output node reaches 236 kV in the run.
The deck can't say where a real clamp would land. One quick variant, with
the amplifier limited to its rails, held about 123 mA, which is below the
±200 mA envelope. That variant still contains the 1 kΩ model resistor, so
treat it as a question to check, not a result.

The docs quote 271 mA in several places; the JSON says 265.9 mA.

**Fix:** model the error amplifier's output swing and current limit, and
measure device current at the shunt.

### D. Hardware design arithmetic

**R12. The voltage-sense chain saturates at 7.2 V, below the module's Voc.
[arith]**

The numbers:
- `pi.py` and DESIGN.md use an INA828 gain of 1/6 into an ADS131M08.
- The ADC's full scale is ±1.2 V with its internal reference.
- 14.5 V × 1/6 = 2.42 V, and anything above 7.2 V clips.
- The roughly 8 V Voc that the design exists for is therefore out of range.

The INA828 also has a minimum gain of 1, so a gain of 1/6 needs a resistive
divider in front of it. About 1/14 attenuation is needed to cover
−2 to +14.5 V.

**R13. The −5 V rail is overloaded by about 2.6×. [arith]**

C1's own point is that the photocurrent sinks into the negative rail. Eight
channels × about 33 mA is about 265 mA, plus the op-amp supply current. The
LT1054 is rated for 100 mA of output current.

**R14. Check the range switch's ratings. [read, unverified]**

- The ADG1219 is SPDT; the BOM calls it SPST.
- Its typical on-resistance is about 120 Ω.
- A search summary of the datasheet gives a 30 mA continuous current per
  channel. I couldn't download the PDF to confirm this.

If the switch sits in the current path, it can't carry 33 mA and can't be in
series with a 1 Ω shunt. The design doesn't show where it sits.

### E. Analysis

**R15. The burn-in detector snaps to the measurement schedule. [ran]**

I tested synthetic curves with known burn-in time constants on the default
tapered schedule:

| Burn-in τ | Returned burn-in |
| --- | --- |
| 2 h, 5 h | 8 h |
| 10 h, 18 h, 30 h, 50 h | 24 h |
| 80 h | 48 h |
| No burn-in (pure stretched exponential) | 48 h, reason "ok" |

The QA report's "burn-in end median 24 h", spot check S3 and every Ts80
value therefore largely reflect the switch from the dense early sweeps to
daily sweeps at 24 h. They don't come from the device. A curve with no
burn-in shouldn't return "ok".

**R16. The extrapolated T80 is 2–2.7× too short. [ran]**

I fitted run C's 600 h data, then ran the same simulated devices (same seed
and conditions) to 4000 h:

| Channel | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Extrapolated from 600 h (h) | 886 | 829 | 1364 | 903 | 1541 | 697 | 1274 | 836 |
| Reached on the 4000 h run (h) | 2038 | 2056 | 2811 | 2319 | 3420 | 1774 | 2972 | 2232 |

`_fit_stretched` anchors P0 to the first point and fits through the burn-in
too. The value is flagged as an extrapolation, but it's biased low. The
paper recommends reporting η1000 when T80 isn't reached.

**R17. The checklist uses channel 0 only and under-reports what it knows.
[ran]**

`03_qa.py` builds every checklist from `per_ch.get(0)`. Run A's checklist
therefore says T80 = 483.8 h, while the QA report and paper give the median,
510.1 h.

The instrument also computes initial PCE, Voc, Isc, FF and the hysteresis
index, yet leaves all five as NOT_SUPPLIED. That understates the
"auto-filled" share in Figure 4 by five fields.

### F. Docs and release state

**R18. Release documents and code disagree.**

Confirmed by running:
- `04_figures.py --final` errors because there is no such flag.
- Codebook says both scan directions are always stored and there is no
  option to keep one. `SweepConfig(directions=("forward",))` runs and passes.

Read from the files:
- `publish_gate.py`, cited in VERIFICATION_RECORD §G, is not in the repo.
- `hardware/schematic/` is empty, although README, BUILD_SPEC and
  LIMITATIONS say a schematic and netlist ship.
- `VERIFY_CHECKLIST.md` appears in BUILD_SPEC's outputs and doesn't exist.
- `[USERNAME]` placeholders remain in `CITATION.cff` and
  `firmware/pyproject.toml`.
- `05_report.js` needs the npm package `docx`, which is undocumented.
- The tests write files into `data/processed/_test/` inside the repo.

---

## Suggested order of work

1. **R1 and R6.** Make the conformance engine check light, RH excursions and
   missing data. Fix the lamp restore. Without this, the headline feature
   can certify an L-3 run done in the dark.
2. **R5.** Schedule and timestamp from a real clock before any hardware run.
3. **R10 and R11.** Fix the deck's output paths, model the amplifier's
   limits and measure current at the shunt. Re-derive the clamp, Rlim and
   burden numbers and Figure 1.
4. **R12 and R13.** Correct the voltage-sense scaling and the negative-rail
   capacity before routing a PCB.
5. **R2, R3, R15 and R16.** Allow declared setpoints, align the protocol
   table with the paper (or label the defaults), and rework the burn-in
   detection and extrapolation.

## Reproducing the key checks

All probes use the simulated backend and finish in seconds. Run them from
`pvvigil/` with `sys.path` set to `firmware/` and `analysis/` (as the tests
do), and work in a scratch copy, because runs write files.

```python
# R1: an L-3 run in the dark passes
from pvvigil import Run, RunConfig, get_backend
from pvvigil.hal.base import Environment
from pvvigil.measure import SweepConfig
hal = get_backend("sim", n_channels=1)
cfg = RunConfig(run_id="x", protocol="ISOS-L-3", duration_h=48, sample_interval_s=900,
                jv_interval_s=86400, channels=(0,), jv=SweepConfig(step_V=0.5))
m = Run(hal, cfg, "/tmp/out", sleep=lambda s: None).execute(
        environment_fn=lambda t: Environment(65, 24, 50, 0))   # irradiance 0
print(m["conformance"])   # conformant=True, achieved ISOS-L-3

# R5: total real sleep for a declared 24 h run
slept = [0.0]
cfg = RunConfig(run_id="p", protocol="ISOS-L-3", duration_h=24, sample_interval_s=60, jv_interval_s=3600)
Run(get_backend("sim", n_channels=8), cfg, "/tmp/out",
    sleep=lambda s: slept.__setitem__(0, slept[0] + s)).execute()
print(slept[0] / 3600)    # about 7.2 h

# R6: run D-2 with jv_illumination_W_m2=1000 and no environment_fn, then
#     read m["conditions"]["irradiance_W_m2"]["mean"] (about 990)
```

R10: replace `hardware/spice/channel_frontend.cir` with junk, put an
`ngspice` script that only runs `exit 0` on the PATH, and run
`code/01_validate_frontend.py`. Every check reports true.

R11: in the shipped `out_dc.txt`, the columns are V(dut) in column 1 and
V(nforce) in column 9. `(col9 − col1) / 0.5` gives the device current, and
its maximum is 3.35 A.

## Sources

- Khenkin et al., [Consensus statement for stability assessment and
  reporting for perovskite photovoltaics based on ISOS procedures](https://eprints.gla.ac.uk/238866/1/238866.pdf),
  *Nature Energy* 5, 35–49 (2020): Table 1, Table 5 and the measurement
  section
- [ADS131M08 datasheet](https://www.ti.com/lit/gpn/ads131m08): ±1.2 V full scale with the internal reference
- [INA828](https://www.ti.com/product/INA828): gain 1 to 1000
- [LT1054](https://www.ti.com/product/LT1054): 100 mA output
- [ADG1219](https://www.analog.com/en/products/adg1219.html): SPDT, about 120 Ω on-resistance; current rating not verified
