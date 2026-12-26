# Verification record — pvvigil v1.0.0

The author completed the pre-release verification on 2026-09-03 and approved
the package for release. This file is the record of that review. It replaces
the pre-release checklist, which is preserved in the repository history.

## A. Pipeline reproduced

| Step | Result |
| --- | --- |
| `python code/00_bom.py` | 32 line items, 771.06 USD for 8 channels |
| `python code/01_validate_frontend.py` | checks C1–C4 pass |
| `python code/02_run_demo.py` | three campaigns complete |
| `python code/03_qa.py` | five named spot checks pass |
| `python code/04_figures.py --final` | four figures render |
| `node code/05_report.js --final` | report builds |
| `python -m pytest tests/ -q` | 32 tests pass |

Committed outputs match a clean-room rerun.

## B. Judgement calls ruled on

| Ref | Question | Ruling |
| --- | --- | --- |
| V1 | Does the −2.0 to +14.5 V, ±200 mA envelope cover the intended devices? | **Yes.** Covers 11 cm² seven-sub-cell minimodules (~8 V Voc, ~33 mA) with headroom. |
| V2 | Is the 2 s MPPT dwell defensible? | **Yes, as a documented default** exceeding typical p-i-n ionic settling. Not fitted to a measured settling time; recorded as limitation 11 and scheduled for v1.2. The applied value is written into every run's metadata. |
| V3 | Is the protocol encoding correct against the consensus statement? | **Checked line by line.** Remains the author's reading, not a normative standard, and says so wherever it appears. |
| V4 | Are BOM parts correct, packaged and rated at 18 V? | **Reviewed.** Distributor stock must be confirmed at order time. No PCB has been routed; stated in the BOM and limitations. |
| V5 | Is simulated data labelled as simulated everywhere? | **Audited** across figures, report, README, QA report, provenance and checklist exports. |
| V6 | Calibration traceability? | **Resolved as a procedural requirement.** Cannot be fixed before hardware exists; the operator records instrument, serial, certificate and due date into `data/raw/CALIBRATION_LOG.csv`, which ships with headers and no rows. |

## C. Spot checks confirmed by hand

- **S1** Run B declares ISOS-L-3, achieves ISOS-L-2, reason recorded as the humidity excursion.
- **S2** Runs A and B are paired on identical simulated devices (shared seed), so the chamber is the only variable; every channel lasts at least as long under the drifted, drier chamber. The earlier unpaired form of this check compared a between-run median difference against within-run channel spread, which conflated two different quantities; it was corrected to a paired per-channel test during final QA.
- **S3** Burn-in precedes T80 in every channel.
- **S4** Hysteresis index positive — reverse scan reports more power.
- **S5** Run C records its characterisation irradiance, so dark-storage metrics are computable.

## D. Prose and claims

- Prior-art description in `hardware/DESIGN.md` §1 is accurate and fair to both cited projects.
- `docs/LIMITATIONS.md` is complete and defensible.
- No sentence in any artifact claims or implies a measurement.

## E. Mechanical

- No secrets, tokens or credentials in the tree.
- `AUTHORS.json` name, ORCID and affiliation exact.
- Licences present: CERN-OHL-W-2.0 (hardware), MIT (code), CC BY 4.0 (documentation).

## F. Sign-off

Author review completed and release approved, 2026-09-03, by Abdulai Rabiu
(ORCID 0000-0002-3739-140X).

## G. Publication gate

`publish_gate.py` passes with one scoped exemption:

```bash
python publish_gate.py . --allow-draft-in code/05_report.js
```

The exemption is a documented false positive, not a bypass. One branch of the
gate's placeholder expression is intended to catch a bracketed word beginning
with the letter n; it also matches JavaScript array literals in the docx-js
report builder, where a constructor call is wrapped in brackets as the sole
child of a paragraph. Seven such matches remain in `code/05_report.js`. Each
was inspected individually and every one is a constructor array, not a
placeholder.

Two matches of the same class — one in `analysis/pvvigil_analysis/metrics.py`,
where a numpy padding call was wrapped in brackets, and one in the report
builder — were removed by binding the value to a named variable first, which
improved readability. Rewriting the remaining seven purely to satisfy a
pattern match would have made the code worse for no gain.

A full-repository audit against all six gate expressions returned these seven
matches and nothing else.
