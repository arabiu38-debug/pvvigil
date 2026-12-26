# Changelog

## Unreleased — 1.0.1.dev0 (not author-verified)

These changes come from an external review (`REVIEW.md` at the repository
root, findings R1–R18). The author has **not** verified them, and
`docs/VERIFICATION_RECORD.md` still covers v1.0.0 only. Every regenerated
number in `data/processed/`, `paper/` and `hardware/spice/` comes from this
version.

### Conformance engine (`firmware/pvvigil/protocols/isos.py`)

- **R1.** `check_conditions` now judges:
  - light: L and O protocols need a mean of at least 800 W/m², LC needs a
    lit fraction between 25 % and 75 %, and dark protocols allow at most 1 %
    of samples lit;
  - humidity excursions, using the same 1 % and 5 % thresholds as
    temperature;
  - laboratory ambient for the level-1 protocols;
  - the temperature span and number of completed cycles for ISOS-T;
  - missing statistics and a missing J–V interval, which now fail instead of
    passing.
- **R2.** A run can declare a 65 °C or 85 °C setpoint where Table 1 allows
  both (`RunConfig.temperature_setpoint_C`). The downgrade path judges each
  lower level against the bands it allows.
- **R3.** ISOS-V-3 humidity is 85 %, as in Table 1. Level-1 ambient is
  23 ± 4 °C. The module docstring and the named constants mark which numbers
  are pvvigil defaults rather than values from the paper. The LC-3 RH
  ambiguity and the T-3 RH limit (not judged) are recorded in the registry
  notes.

### Logger and HAL (`firmware/pvvigil/logger.py`, `measure.py`, `hal/`)

- **R4.** A J–V sweep is taken early if waiting for the next sample would
  exceed the interval, so a 24 h cadence no longer produces 24.2 h gaps.
- **R5.** Elapsed time and timestamps are read from a clock (the simulator's
  clock, or `time.monotonic` on hardware). The logger sleeps until the next
  sample slot and records missed slots and the longest gap in
  `metadata.timing`.
- **R6.** The characterisation lamp is switched off after every sweep, even
  when no environment function is given. Preflight fails a lamp request on a
  backend that cannot switch a lamp.
- **R7.** Open-circuit holds track Voc from the last sweep, in small steps
  with a dwell, instead of bisecting from 0 to 14 V.
- **R8.** MPPT starts from each channel's measured Vmp, `mpp_fixed` holds the
  latest measured Vmp, and the tracker history resets after each sweep.
- **R9.** `PiHAL.measure` re-reads after an autorange switch. The channel
  starts on the high-current range.
- **R18 (part).** Preflight rejects a single scan direction and a V-family
  run at 0 V bias.

### SPICE validation (`hardware/spice/`, `code/01_validate_frontend.py`)

- **R10.** The deck writes to relative paths. The script stops before
  touching anything if ngspice is not installed. Otherwise it deletes the old
  outputs first and fails if ngspice does not write new ones.
- **R11.** Device current is measured at the 1 Ω shunt. The error amplifier
  is limited to its −5 V and +18 V rails.
- **Result: C4 now fails.** The output stage limits the device current at
  about 123 mA, not 266 mA, and the limiter needs redesign
  (`hardware/DESIGN.md` §9).

### Analysis (`analysis/pvvigil_analysis/`)

- **R15.** Burn-in is fitted as an exponential on top of a linear decay over
  the first half of the run, and ends at 3τ. It is accepted only for a loss
  of at least 1 % that decays at least 4× faster than what follows; otherwise
  no burn-in is reported and a reason is given.
- **R16.** The extrapolated T80 fits only the data after burn-in and reports
  both a linear and a stretched-exponential (free amplitude) result as
  `range_h`. `value_h` is the lower of the two.
  On the demo's run C, several stretched fits reach the top of the τ grid, so
  they bound the answer only loosely. The linear value is the reported
  (lower) one in all eight channels.
- **R17.** `checklist.summarise` fills T80, Ts80, burn-in, initial Voc, FF,
  PCE (when the active area is given) and the hysteresis index as medians
  across channels.

### Pipeline and docs

- **R18 (part).**
  - `04_figures.py` accepts `--final`.
  - The tests write to a temporary directory.
  - The README documents the npm `docx` dependency.
  - The docs no longer claim that a schematic ships.
- The version is read from `pvvigil.__version__` in the QA report and the
  docx.
- There are 26 new regression tests, 58 in all.
- A `Dockerfile` and `run-docker.sh` run the tests and the whole pipeline
  in a container with Python, ngspice and Node.js `docx`. The container
  reproduces the committed QA report and `stats.json` byte for byte.

### Still open (needs the author)

- **R12.** The voltage-sense chain saturates at 7.2 V; a front-end divider is
  needed.
- **R13.** The −5 V rail (LT1054, 100 mA) carries about 265 mA.
- **R14.** The ADG1219 is SPDT, and its current rating is unverified.
- The current limiter and Rlim sizing need redesign (C4 fails).
- `publish_gate.py`, cited in the verification record, is not in the
  repository.
- `hardware/schematic/` is empty.
- `[USERNAME]` placeholders remain in `CITATION.cff` and
  `firmware/pyproject.toml`.
- `PiHAL` has no lamp control, and the Pi driver as a whole is unverified on
  hardware.
