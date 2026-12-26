# Publish guide — pvvigil v1.0.0

**Nothing here runs until the verification gate passes.** Work through
`docs/VERIFICATION_RECORD.md` first and write, in your own words, that you have
done it.

No credentials were supplied to this session, so **none of these steps were
automated**. Every one below is yours to perform. Budget about 45 minutes for
steps 1–3.

## Order

1. GitHub (the repository must exist before Zenodo can archive it)
2. Zenodo (mints the DOI)
3. Back-fill the DOI into three files
4. HardwareX or Journal of Open Hardware (design paper)
5. PyPI — **hold**, see step 5
6. JOSS — **hold**, see step 6

---

## Step 0 — Release state: already done

Author verification completed 2026-09-03 (`docs/VERIFICATION_RECORD.md`).
All provisional markers have been resolved and every artifact has been
regenerated in released form. Figures and the report now build in release
state by default; `--provisional` adds a watermark when rebuilding unverified
work. The publication gate passes except for the item in Step 1 below.

## Step 1 — GitHub

Your username differs between prior repositories (`arabiu38-debug` was used for
pvscribe, `AbdulaiRabiu` assumed for isoskit). **Confirm which account you want
this under before pushing**, then replace `[USERNAME]` in `CITATION.cff`,
`README.md`, and both `pyproject.toml` files.

1. Go to https://github.com/new. Repository name `pvvigil`. Public.
   **Do not** initialise with a README, .gitignore, or licence — the project
   has all three.
2. In a terminal, from inside the `pvvigil` folder:

```bash
git init -b main
git add -A
git commit -m "pvvigil v1.0.0: ISOS-conformant open-hardware stability logger"
gh auth login          # browser flow; choose HTTPS
git remote add origin https://github.com/USERNAME/pvvigil.git
git push -u origin main
```

If `gh` is not installed: https://cli.github.com. It is the least painful
authentication route and avoids personal access tokens entirely.

3. On the repository page → **Releases** → **Draft a new release**.
   Tag `v1.0.0`, title `pvvigil v1.0.0`, and paste:

> First release. Open-hardware eight-channel four-quadrant source-measure
> instrument for ageing thin-film PV modules under a declared ISOS protocol.
> Includes hardware design and SPICE validation, costed bill of materials
> (~96 USD/channel), firmware with an 18-protocol conformance engine, assembly
> and calibration procedures, analysis code for T80/Ts80/burn-in metrics and
> ISOS checklist export, and a simulated demonstration.
>
> No hardware has been fabricated. Every performance figure is a circuit
> simulation or a device model, not a measurement. Hardware realisation is
> contingent on a funding decision expected January 2027.
>
> Hardware: CERN-OHL-W v2. Code: MIT. Docs: CC BY 4.0.

4. Publish the release.

## Step 2 — Zenodo

Easiest path, and the one that keeps future versions automatic:

1. Log in at https://zenodo.org **using ORCID** so 0000-0002-3739-140X attaches
   to the record without retyping.
2. Account → **GitHub** → find `pvvigil` → flip the switch **on**.
3. Back on GitHub, delete and re-create the `v1.0.0` release (Zenodo only
   captures releases made *after* the switch is flipped). Zenodo archives it
   and mints a DOI within a few minutes.

**If the GitHub–Zenodo integration misbehaves**, as it did previously, use the
manual path instead:

1. Zenodo → **New upload**.
2. Drag in a zip of the repository plus `paper/pvvigil_report.docx`.
3. Fill in:

| Field | Value |
| --- | --- |
| Upload type | Software |
| Title | pvvigil: an ISOS-conformant open-hardware stability logger for thin-film photovoltaic modules |
| Creator | Rabiu, Abdulai · ORCID 0000-0002-3739-140X · Wright Center for Photovoltaics Innovation and Commercialization, Department of Physics & Astronomy, Toledo, USA |
| Description | The abstract from `paper/pvvigil_report.docx` |
| Version | 1.0.0 |
| Licence | MIT (note CERN-OHL-W v2 for hardware and CC BY 4.0 for docs in the description) |
| Keywords | perovskite, photovoltaics, ISOS, stability, open hardware, MPPT, minimodule, reliability |
| Related identifiers | `isSupplementTo` → the GitHub URL |

4. **Publish.**

## Step 3 — Back-fill the DOI, same day

The DOI appears in three places and all three currently hold a placeholder:

- `CITATION.cff` → add a `doi:` field with the minted identifier
  (`date-released` is already set to 2026-09-03)
- `README.md` → Citation section
- `docs/evidence_log_row.csv` → update the "pending deposit" row

## Step 4 — Design paper

**HardwareX** (Elsevier, open access) is the natural venue for an open-hardware
instrument and takes design articles with BOM, build and validation sections —
which this project already has as separate documents.

**Journal of Open Hardware** (Ubiquity Press) is the fee-free alternative and
is a better fit if the article-processing charge is a problem.

Either way, you submit personally. Before you do:

- The report is currently a technical report, not a HardwareX article. HardwareX
  wants a specific section order (Hardware in context, Design files summary,
  Bill of materials, Build instructions, Operation instructions, Validation and
  characterization). `paper/pvvigil_report.docx`, `docs/ASSEMBLY.md`,
  `docs/CALIBRATION.md` and `hardware/bom/bom.csv` map onto those sections
  nearly one-to-one, but the assembly needs doing.
- **Both journals expect a built and validated device.** A design-only
  submission is likely to be desk-rejected. Realistically this step waits for
  v1.1. Deposit the DOI now; submit the paper when hardware exists.

## Step 5 — PyPI: hold

`pvvigil` and `pvvigil-analysis` are both free on PyPI (checked 2026-09-03).
Reserve them if you want, but the firmware package installs drivers for
hardware that does not exist, and shipping that to PyPI invites someone to
install it and find `NotImplementedError`. Publish `pvvigil-analysis` alone if
you want a PyPI presence now — it is useful against any logger's data and has
no hardware dependency.

## Step 6 — JOSS: hold

Per the standing rule for this package family, JOSS waits for at least one
external user or a completed experimental validation. Neither exists. The
review would correctly ask who has used it.

## Step 7 — Evidence log

Write the row the day each step completes. Template in
`docs/evidence_log_row.csv`.

## Step 8 — Update the memory of what shipped

After the DOI exists, `docs/NEXT_STEPS.md` becomes the v1.1 plan. The Sigma Xi
decision in January 2027 is the branch point: funded means fabricate, assemble,
calibrate and revalidate; unfunded means v1.0 stands as a design release and
the analysis package continues on its own.
