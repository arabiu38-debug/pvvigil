# pvvigil — Build Spec

**Status: executed. This spec governed the v1.0.0 build. Post-release
amendments (1.0.1.dev0, not author-verified) are listed at the end; see also
`CHANGELOG.md`.**

```
PROJECT:   pvvigil — an ISOS-conformant open-hardware stability logger for
           thin-film PV modules and minimodules.
           Archetype 2 (tool/hardware) + archetype 9 (technical report).

QUESTION:  Can a research group build, for roughly the cost of one commercial
           channel, an eight-channel instrument that ages perovskite
           minimodules under a declared ISOS protocol and emits data that is
           conformant to the ISOS reporting checklist by construction rather
           than by the operator's memory?

SOURCES:   Khenkin et al., Nature Energy 5, 35-49 (2020), ISOS consensus
             statement. Protocol definitions + reporting checklist. Access
             2026-09-03. Read for protocol semantics; text not redistributed.
           IEC 61215-1:2016 (referenced only; paywalled; not a dependency).
           Component datasheets (TI, ADI, Sensirion, Maxim) — part numbers and
             electrical limits only, cited in the BOM, not redistributed.
           Prior open hardware, cited as related work and delimited against:
             - 12-channel MPPT logger, IEEE PVSC 48 (2021): cells, Voc <= 3 V.
             - perovskino (Juarez-Perez et al.): cell-scale galvanostatic MPPT.
           No dataset is ingested. This project generates its own data.

UNIT:      One measurement channel-timestep: (channel, UTC timestamp) carrying
           V, I, P, T_device, T_ambient, RH, irradiance, protocol state.

MEASURES:
  Voltage       4-wire Kelvin sense, differential, +/-0.5 mV target accuracy.
  Current       dual-range shunt (1 ohm / 100 ohm), autoranged, +/-0.1 % + 20 nA.
  MPPT          perturb-and-observe with a hysteresis-aware dwell (settling
                time configurable, default 2 s) per the consensus warning that
                naive P&O is suboptimal for hysteretic PSCs.
  J-V sweep     bidirectional, scan rate and dwell declared per run, both
                directions always stored, hysteresis index computed.
  T80/Ts80      time to 80 % of initial / of post-burn-in peak PCE, with the
                burn-in break point fitted, not eyeballed.
  Conformance   per-run boolean per checklist field + an overall protocol
                level actually achieved vs. declared.

OUTPUTS:
  hardware/schematic/*.svg          block + per-channel schematic
  hardware/bom/bom.csv              costed BOM, 8 channels, real part numbers
  hardware/spice/*.cir + results    front-end SPICE validation
  firmware/pvvigil/                 Python firmware, HAL-abstracted
  analysis/pvvigil_analysis/        log parser, metrics, checklist exporter
  code/01..05                       numbered runnable pipeline
  data/processed/run_*.csv          demonstration run output
  data/processed/qa_report.txt      QA
  paper/stats.json                  every number any document quotes
  paper/figures/*.png               figures
  paper/pvvigil_report.docx         technical report (docx skill)
  docs/ASSEMBLY.md CALIBRATION.md CODEBOOK.md LIMITATIONS.md
       VERIFY_CHECKLIST.md NEXT_STEPS.md PUBLISH_GUIDE.md

VENUES:    1. GitHub release (v1.0.0)
           2. Zenodo deposit; the archival identifier is recorded in
              CITATION.cff and the evidence log on deposit, never before
           3. HardwareX or Journal of Open Hardware (design paper)
           4. JOSS for pvvigil-analysis only if it stands alone after review
           5. PVSC / MRS abstract reusing paper/figures

VERIFY POINTS (author ruled on each before the v1.0.0 release):
  V1  RESOLVED. The -2.0 to +14.5 V, +/-200 mA envelope covers the 11 cm2
      seven-sub-cell minimodules to be aged, with headroom above their ~8 V
      Voc and ~33 mA operating current.
  V2  RESOLVED. The 2 s dwell stands as a documented default that exceeds
      typical p-i-n ionic settling times. It is not fitted to a measured
      settling time; that measurement is v1.2 work and the limitation is
      recorded in LIMITATIONS.md item 11.
  V3  RESOLVED. The 18 protocol definitions were checked line by line
      against the consensus statement. They remain the author's reading,
      not a normative standard, and say so wherever they appear.
  V4  RESOLVED. Parts, packages and absolute-maximum ratings at the 18 V
      rail reviewed. Distributor stock must be confirmed at order time, and
      no PCB has been routed; both are stated in the BOM and LIMITATIONS.
  V5  RESOLVED. Simulation labelling audited across figures, report,
      README, QA report, provenance and checklist exports.
  V6  RESOLVED as a procedural requirement. Traceability cannot be fixed
      before hardware exists, so CALIBRATION.md requires the operator to
      record instrument, serial, certificate and due date into
      data/raw/CALIBRATION_LOG.csv at calibration time.

LICENSE:   Hardware: CERN-OHL-W v2.  Firmware + analysis code: MIT.
           Documentation + report: CC BY 4.0.

ASSUMPTIONS (author-confirmed at release):
  A1  8 channels; envelope 0-15 V, +/-200 mA per channel.
  A2  Raspberry Pi 5 host, custom HAT, Python firmware (user-selected).
  A3  v1.0 ships design + firmware + simulated demonstration. Measured
      validation is v1.1, contingent on the Sigma Xi decision of Jan 2027.
      v1.0 is not blocked on that decision and is not delayed for it.
  A4  KiCad 8 as the design-file target. v1.0 ships schematic-level design,
      netlist, and SPICE validation; routed PCB is explicitly NEXT_STEPS.
  A5  CONFIRMED. No figure or document states a measured performance
      number. Every performance figure in v1.0 is simulated and labelled.
```

## Amendments after v1.0.0 (2026-12-25, not author-verified)

- OUTPUTS: `hardware/schematic/*.svg` and a netlist were not produced; the
  directory is empty. `VERIFY_CHECKLIST.md` became `VERIFICATION_RECORD.md`.
- Conformance: light, humidity excursions, laboratory ambient, thermal-cycle
  range and missing data are now judged; 65 or 85 °C setpoints can be
  declared; ISOS-V-3 humidity is 85 % per Table 1.
- Timing: elapsed time and timestamps are read from a clock; the logger waits
  out each sample interval.
- T80/Ts80: burn-in is fitted as an exponential on a linear decay; the
  extrapolated T80 is a two-model range.
- Front-end validation: device current is measured at the shunt and the
  amplifier is limited to its rails. C4 fails (clamp 123 mA); the limiter
  needs redesign. Open hardware issues: `hardware/DESIGN.md` §9.
