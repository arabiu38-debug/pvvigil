# Next steps

## v1.1 — hardware realisation (contingent on Sigma Xi, decision January 2027)

- Route the 4-layer PCB: guarded Kelvin sense traces, star ground, thermal
  relief for Q1/Q2.
- Fabricate and assemble one board. Execute `docs/ASSEMBLY.md` and record
  every correction the procedure needs.
- Implement and bench-verify the four hardware methods in `hal/pi.py`.
- Execute `docs/CALIBRATION.md` in full and publish the calibration constants.
- Resolve the open design issues in `hardware/DESIGN.md` §9 before routing:
  redesign the compliance limiter and base drive (the corrected simulation
  clamps at 123 mA, inside the envelope), rescale the voltage-sense chain so
  it covers −2 to +14.5 V, give the −5 V rail enough current for eight sinking
  channels, and confirm the range switch's rating and placement.
- Measure the compliance clamp per channel and record it.
- Cross-validate against a commercial source-measure unit on a stable silicon
  reference cell.

**If the grant does not land**, v1.0 stands as a design release. The
conformance engine, metrics and checklist exporter are independently useful
against data from any logger, and nothing in the analysis package depends on
pvvigil hardware existing.

## v1.2 — validation campaign

- One ISOS-L-3 campaign on real minimodules, run simultaneously on pvvigil and
  on the group's existing setup, reporting both.
- Measure the ionic settling time of the p-i-n stack and replace the 2 s MPPT
  dwell default with a value fitted to that measurement.
- Publish the raw campaign data as a versioned Zenodo dataset.

## Beyond

- Emit directly into the schema of the planned scalable-deposition stability
  dataset, so a pvvigil run becomes a dataset contribution without manual
  transcription.
- Add a galvanostatic tracking mode as an alternative to voltage-mode MPPT for
  high-hysteresis devices.
- Chamber control over the RS-485 header, rather than telemetry only, so
  thermal-cycling protocols can be driven rather than merely observed.
- Submit to JOSS **once there is at least one external user or a completed
  experimental validation**, per the standing rule for this package family.
