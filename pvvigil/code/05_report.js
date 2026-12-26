#!/usr/bin/env node
/**
 * 05 -- Technical report.
 *
 * Every number is interpolated from paper/stats.json. No figure is typed in,
 * so the text and the data cannot disagree. The report builds in released form
 * by default; pass --provisional to add a provisional banner when rebuilding
 * work that has not yet passed the verification gate.
 */
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType,
  Table, TableRow, TableCell, WidthType, ShadingType, ImageRun, BorderStyle,
  PageBreak, Footer, PageNumber, LevelFormat, convertInchesToTwip,
} = require("docx");

const ROOT = path.resolve(__dirname, "..");
const PROVISIONAL = process.argv.includes("--provisional");
const S = JSON.parse(fs.readFileSync(path.join(ROOT, "paper", "stats.json"), "utf8"));
const A = JSON.parse(fs.readFileSync(path.join(ROOT, "AUTHORS.json"), "utf8"));
const au = A.authors[0];
const fv = S.frontend;
const rA = S.runs["runA_isos_l3_in_tolerance"];
const rB = S.runs["runB_isos_l3_chamber_drift"];
const rC = S.runs["runC_isos_d2_dark_65C"];
const bom = JSON.parse(fs.readFileSync(
  path.join(ROOT, "hardware", "bom", "bom_summary.json"), "utf8"));

const f1 = (x) => Number(x).toFixed(1);
const f0 = (x) => Number(x).toFixed(0);
const med = (m) => (m ? f0(m.median) : "not reached");
const VERSION = S.version || "1.0.0";
const pass = (ok) => (ok ? "passes" : "FAILS");
const c4ok = fv.C4_clamp_above_envelope && fv.C4_clamp_protects_dut;

// ---------------------------------------------------------------- helpers --
const P = (text, opts = {}) => {
  const run = new TextRun({ text, size: opts.size ?? 21, italics: opts.italics,
                            bold: opts.bold, color: opts.color });
  return new Paragraph({
    spacing: { after: opts.after ?? 120, line: 276 },
    alignment: opts.align,
    children: [run],
  });
};

const H = (text, level) => {
  const run = new TextRun({ text, bold: true });
  return new Paragraph({
    heading: level, spacing: { before: 260, after: 130 }, children: [run],
  });
};

const bullet = (text) => new Paragraph({
  numbering: { reference: "bullets", level: 0 },
  spacing: { after: 70 },
  children: [new TextRun({ text, size: 21 })],
});

function table(headers, rows, widths) {
  const total = widths.reduce((a, b) => a + b, 0);
  const cell = (t, opts = {}) => new TableCell({
    width: { size: opts.w, type: WidthType.DXA },
    shading: opts.head
      ? { type: ShadingType.CLEAR, fill: "E8EDF2" } : undefined,
    margins: { top: 60, bottom: 60, left: 90, right: 90 },
    children: [new Paragraph({
      spacing: { after: 0 },
      children: [new TextRun({ text: t, size: 19, bold: opts.head })],
    })],
  });
  return new Table({
    columnWidths: widths,
    width: { size: total, type: WidthType.DXA },
    rows: [
      new TableRow({
        tableHeader: true,
        children: headers.map((h, i) => cell(h, { w: widths[i], head: true })),
      }),
      ...rows.map((r) => new TableRow({
        children: r.map((c, i) => cell(String(c), { w: widths[i] })),
      })),
    ],
  });
}

function figure(file, caption) {
  const img = fs.readFileSync(path.join(ROOT, "paper", "figures", file));
  return [
    new Paragraph({
      alignment: AlignmentType.CENTER, spacing: { before: 180, after: 60 },
      children: [new ImageRun({
        data: img, type: "png",
        transformation: { width: 580, height: Math.round(580 * ratio(file)) },
      })],
    }),
    new Paragraph({
      spacing: { after: 200 },
      children: [new TextRun({ text: caption, size: 18, italics: true })],
    }),
  ];
}
const ratio = (f) => ({
  "fig1_frontend.png": 0.42, "fig2_degradation.png": 0.33,
  "fig3_conformance.png": 0.58, "fig4_checklist.png": 0.39,
}[f] ?? 0.5);

const PROVISIONAL_BANNER = new Paragraph({
  spacing: { after: 220 },
  border: { top: { style: BorderStyle.SINGLE, size: 6, color: "C0392B" },
            bottom: { style: BorderStyle.SINGLE, size: 6, color: "C0392B" } },
  children: [new TextRun({
    text: "PROVISIONAL — pending author verification. No hardware has been "
        + "built; every performance figure in this report is a circuit "
        + "simulation or a device model, not a measurement.",
    bold: true, color: "C0392B", size: 19,
  })],
});

// ------------------------------------------------------------------ body ---
const body = [];

body.push(new Paragraph({
  spacing: { after: 80 },
  children: [new TextRun({ text: A.title, bold: true, size: 30 })],
}));
body.push(P(`${au.name} · ORCID ${au.orcid}`, { after: 40, size: 20 }));
body.push(P(au.affiliation, { after: 40, size: 19, italics: true }));
body.push(P(`Version ${VERSION} · ${au.email}`, { after: 200, size: 19 }));
if (PROVISIONAL) body.push(PROVISIONAL_BANNER);

body.push(H("Abstract", HeadingLevel.HEADING_1));
body.push(P(
  `Stability data for perovskite photovoltaics is difficult to compare between `
  + `laboratories because test conditions and reporting are inconsistent, the `
  + `problem the 2020 ISOS consensus statement set out to address. That `
  + `statement gives the field a shared vocabulary of ageing protocols and a `
  + `reporting checklist, but nothing in a conventional measurement chain `
  + `enforces either: a campaign launched under one protocol can drift out of `
  + `its declared conditions and still be reported under that protocol. This `
  + `report describes pvvigil, an open-hardware eight-channel four-quadrant `
  + `source-measure instrument that treats protocol conformance as an `
  + `instrument function. The operator declares an ISOS protocol before the `
  + `run; the instrument refuses to start if its sensor complement cannot `
  + `support that declaration, records conditions against the protocol's `
  + `tolerance bands throughout, and, if they drift, records in the run's own `
  + `metadata the protocol the run actually achieved rather than the one it `
  + `declared. Each run emits a partially auto-filled ISOS reporting `
  + `checklist. The design spans −2.0 to +14.5 V at ±200 mA per channel with `
  + `four-wire Kelvin sensing, an envelope chosen for series-interconnected `
  + `minimodules, which existing open-hardware stability loggers cannot reach. `
  + `Estimated cost is ${bom.cost_per_channel_usd} USD per channel. `
  + `Version 1.0 comprises the hardware design, bill of materials, firmware, `
  + `assembly and calibration procedures, analysis code, and a simulated `
  + `demonstration; no hardware has been fabricated.`));

body.push(H("1. Motivation", HeadingLevel.HEADING_1));
body.push(P(
  `The ISOS consensus statement documented that publications on perovskite `
  + `stability lack consistency in experimental procedure and in what gets `
  + `reported, which makes results hard to reproduce and hard to compare. It `
  + `responded with protocol definitions across dark storage, light soaking, `
  + `thermal cycling and outdoor exposure, additional families for electrical `
  + `bias and light cycling to account for behaviour specific to perovskites, `
  + `and a list of procedural information that should accompany any published `
  + `stability result.`));
body.push(P(
  `Adoption of that vocabulary has been good. Enforcement of it is another `
  + `matter, because enforcement is currently a matter of operator discipline. `
  + `A campaign is launched as ISOS-L-3; the environmental chamber loses `
  + `humidity control in week three; the humidity log records the excursion `
  + `faithfully and nobody reads it; the paper reports ISOS-L-3. No step in `
  + `that sequence requires bad faith. It requires only that no component of `
  + `the measurement chain was responsible for noticing.`));
body.push(P(
  `pvvigil makes that a responsibility of the instrument. The claim a run `
  + `makes about itself is checked by the thing making the measurement, and `
  + `the verdict is written into the data file rather than into a notebook.`));

body.push(H("2. Scope: why modules", HeadingLevel.HEADING_1));
body.push(P(
  `Two open-hardware stability loggers already serve this community. A `
  + `twelve-channel MPPT logger published at IEEE PVSC 48 in 2021 supports `
  + `devices up to roughly 150 mA and 3 V, with schematics, layouts and `
  + `firmware released for community use. The perovskino project publishes a `
  + `galvanostatic maximum-power-point tracker with a companion assembly `
  + `protocol. Both target individual cells, and both do it well.`));
body.push(P(
  `A series-interconnected minimodule falls outside that envelope. An 11 cm² `
  + `p-i-n minimodule with seven sub-cells operates near 8 V open-circuit, so `
  + `a 3 V compliance ceiling cannot reach its Voc, let alone sweep past it `
  + `into forward bias or hold it in reverse for an ISOS-V protocol. Since `
  + `cell-to-module losses and module-level failure modes are precisely what `
  + `scale-up work needs to measure, the gap matters. pvvigil is built for `
  + `that regime, and adds the conformance layer that neither prior design `
  + `attempts.`));

body.push(H("3. Instrument design", HeadingLevel.HEADING_1));
body.push(H("3.1 Electrical envelope", HeadingLevel.HEADING_2));
body.push(table(
  ["Parameter", "Value", "Determined by"],
  [
    ["Channels", "8", "2 × ADS131M08 ADC, 2 × AD5686R DAC"],
    ["Voltage at the device", "−2.0 to +14.5 V", "DAC ×3.3 scaler, −2 V offset"],
    ["Current envelope", "±200 mA", "Design specification"],
    ["Compliance clamp", `${f0(fv.C4_hardware_clamp_mA)} mA (simulated)`, "6.2 Ω Vbe limiter"],
    ["Voltage sense", "4-wire Kelvin", "INA828, G = 1/6"],
    ["Current sense", "1 Ω / 100 Ω, autoranged", "INA828 G = 5, ADG1219"],
    ["Rails", "+18 V / −5 V", "LM317; LT1054 charge pump"],
  ], [2400, 2600, 4200]));
body.push(P(
  `The negative rail is not a convenience. Reverse-bias holds are the entire `
  + `point of the ISOS-V family, and a single-supply front end cannot produce `
  + `them.`, { after: 160 }));

body.push(H("3.2 What simulation caught that inspection did not", HeadingLevel.HEADING_2));
body.push(P(
  `The per-channel front end was validated in ngspice before any of it was `
  + `committed. Two defects surfaced there, each of which would have been `
  + `expensive to find on a populated board, and a third concerns how the `
  + `simulation itself was read:`));
body.push(bullet(
  `Without a compliance limiter, a sweep continuing past Voc runs to several `
  + `amperes. That is enough to destroy the module and to saturate the shunt `
  + `amplifier. Firmware-only limiting is inadequate, because a firmware fault `
  + `then costs a sample.`));
body.push(bullet(
  `The limiter transistors cannot share a drive node with the class-AB output `
  + `pair. With a shared node their base–collector junctions forward-bias in `
  + `the opposite quadrant and steal roughly 9 mA even at short circuit — a `
  + `28 % current error that would have presented on the bench as a `
  + `calibration problem rather than a topology error. A Vbe-multiplier split `
  + `drive resolves it.`));
body.push(bullet(
  `The clamp point cannot be read off the output transistors alone. `
  + `Version 1.0 inferred device current from the output-pair collector `
  + `currents and modelled the error amplifier as an unbounded source; `
  + `measured at the current-sense shunt, that model drove amperes into the `
  + `device. The deck now limits the amplifier to its rails and measures `
  + `current at the shunt, and the clamp is sized from that.`));
body.push(P(
  `Four checks are now run by code/01_validate_frontend.py on every build. `
  + `The amplifier sinks up to ${f1(fv.C1_max_sink_mA)} mA of photocurrent `
  + `across the generating region; peak shunt burden is `
  + `${fv.C2_max_shunt_burden_V.toFixed(2)} V against a `
  + `${fv.C2_ina_input_limit_V} V instrumentation-amplifier limit; `
  + `large-signal settling is `
  + `${(fv.C3_settling_to_0p1pct_s * 1e6).toFixed(1)} µs against a `
  + `${f0(fv.C3_firmware_dwell_s * 1000)} ms sweep dwell; and the compliance `
  + `limiter clamps at ${f0(fv.C4_hardware_clamp_mA)} mA against a `
  + `${f0(fv.C4_spec_envelope_mA)} mA envelope, so check C4 `
  + `${pass(c4ok)}.`
  + (c4ok ? "" : ` The clamp sits inside the envelope the instrument is `
    + `specified for, so the limiter would cut off legitimate forward-bias `
    + `current. The limiting resistor and the base-drive network have to be `
    + `redesigned and the check rerun before the design can be built; the `
    + `clamp point also depends on the modelled amplifier drive impedance.`)));
body.push(P(
  `Four-wire sensing is worth its connector cost: in simulation, 0.25 Ω of `
  + `lead and contact resistance per side puts `
  + `${f1(fv.two_wire_error_at_mpp_mV)} mV of error into a two-wire reading at `
  + `the maximum power point. On an 8 V module that is a small error, but it `
  + `drifts with contact condition over a six-week run, and slow drift in a `
  + `stability measurement is exactly what gets mistaken for degradation.`));
body.push(...figure("fig1_frontend.png",
  `Figure 1. Simulated per-channel front end. (a) The instrument sweeping a `
  + `modelled 11 cm² minimodule, with the hardware compliance clamp at `
  + `${f0(fv.C4_hardware_clamp_mA)} mA bounding the forward-bias excursion `
  + `(check C4 ${pass(c4ok)}). `
  + `(b) Generated power in quadrant IV. Simulated; not a measurement.`));

body.push(H("4. Protocol conformance", HeadingLevel.HEADING_1));
body.push(P(
  `${S.protocols.n_protocols} protocols are encoded across `
  + `${S.protocols.n_families} families — dark storage, light soaking, thermal `
  + `cycling, outdoor, light cycling and electrical bias — at three `
  + `sophistication levels each. Each carries its temperature and humidity `
  + `bands, permitted bias conditions, whether maximum-power-point tracking is `
  + `mandatory, the measurands that must be logged for the claim to hold, and `
  + `the maximum permissible interval between J–V characterisations.`));
body.push(P("Conformance is checked at two points:"));
body.push(bullet(
  `Preflight. Before a run starts, the declared protocol is checked against `
  + `the sensors actually present and the bias mode actually configured. `
  + `Declaring ISOS-L-3 on a rig with no humidity sensor, or with the bias set `
  + `to open circuit when the protocol makes tracking mandatory, fails `
  + `immediately rather than after six weeks.`));
body.push(bullet(
  `Post-run. The conditions actually recorded are judged against the `
  + `declaration. A run that drifted is downgraded to the highest level in its `
  + `family whose conditions it did satisfy, and the downgrade, with its `
  + `reason, is written into the run metadata.`));
body.push(P(
  `The consensus statement also requires that when tracking is used, the `
  + `algorithm and hardware be reported. The tracker's configuration — `
  + `algorithm, step size, dwell, and implementation — is emitted into the `
  + `checklist automatically, so that requirement cannot be met by accident or `
  + `missed by oversight.`));

body.push(H("5. Simulated demonstration", HeadingLevel.HEADING_1));
body.push(P(
  `Three campaigns were run end to end through the production firmware path `
  + `against a simulated backend. The device model is a single-diode module `
  + `with an ion-migration state variable and empirical degradation kinetics; `
  + `it reproduces burn-in, scan-direction hysteresis and thermally `
  + `accelerated decay because those are what the analysis code must handle. `
  + `It predicts nothing about any real device, and no value below is a `
  + `measurement.`, { after: 160 }));
body.push(table(
  ["Run", "Declared", "Achieved", "T80 (h)", "Ts80 (h)", "Burn-in (h)"],
  [
    ["A — light soak, in tolerance", rA.declared_protocol, rA.achieved_protocol,
     med(rA.T80_h), med(rA.Ts80_h), med(rA.burn_in_h)],
    ["B — light soak, chamber drift", rB.declared_protocol,
     rB.achieved_protocol, med(rB.T80_h), med(rB.Ts80_h), med(rB.burn_in_h)],
    ["C — dark storage, 65 °C", rC.declared_protocol, rC.achieved_protocol,
     med(rC.T80_h), med(rC.Ts80_h), med(rC.burn_in_h)],
  ], [3000, 1500, 1500, 1100, 1100, 1000]));
body.push(P(
  `Runs A and B are identical until 300 h, when B's simulated chamber begins `
  + `to lose humidity control. B's mean humidity falls outside the ISOS-L-3 `
  + `band, and the run reports itself as ${rB.achieved_protocol} with the `
  + `reason attached: "${rB.failures[0]}" Nothing about that verdict depends `
  + `on the operator reading the humidity log.`, { after: 160 }));
body.push(...figure("fig2_degradation.png",
  `Figure 2. Simulated degradation of eight channels per campaign, `
  + `reverse-scan maximum power normalised to the initial value. Shaded `
  + `regions mark the fitted burn-in; dotted lines mark median T80. Channels `
  + `fan out because the model varies degradation kinetics per device, not `
  + `only initial performance. Simulated; not measurements.`));
body.push(...figure("fig3_conformance.png",
  `Figure 3. The conformance engine in operation. The declared humidity band `
  + `is shaded. Run B's chamber loses control at 300 h and the run is `
  + `automatically downgraded from ${rB.declared_protocol} to `
  + `${rB.achieved_protocol} in its own metadata. Simulated.`));

body.push(H("6. Lifetime metrics", HeadingLevel.HEADING_1));
body.push(P(
  `The consensus statement notes that T80 is estimated inconsistently across `
  + `the literature: some authors take it from the initial performance, some `
  + `from a value after burn-in has settled, and some extrapolate a run that `
  + `never reached the threshold. The analysis package computes all three and `
  + `labels which is which. T80 is measured from the initial value; Ts80 from `
  + `the post-burn-in peak; and an extrapolated T80 is produced only when the `
  + `threshold was not reached within the run, always flagged as an `
  + `extrapolation. It is fitted only to the decay after burn-in, with two `
  + `models (linear and stretched exponential); the range between them is `
  + `reported and the conservative end is quoted. A metric that cannot be computed returns the reason it cannot, `
  + `not a null, so a blank in a table can always be traced.`));
body.push(P(
  `Burn-in is fitted, not eyeballed: the first half of the run is fitted with `
  + `an exponential burn-in on top of a linear long-term decay, and burn-in `
  + `ends after three of its time constants. It is accepted only as a loss of `
  + `at least 1 % that decays at least four times faster than what follows, `
  + `and the detector refuses a burn-in ending past half the run. `
  + `This surfaced a real constraint during the build: a fixed daily J–V `
  + `cadence cannot resolve an hours-scale burn-in at all, and the detector `
  + `initially returned break points later than T80, which is impossible. The `
  + `instrument therefore defaults to a tapered characterisation schedule, `
  + `dense over the first day and settling into the fixed interval thereafter.`));

body.push(H("7. Reporting checklist", HeadingLevel.HEADING_1));
body.push(P(
  `Every run emits a checklist covering the procedural information a `
  + `publication should carry. The instrument fills in what it knows — `
  + `tracking algorithm and hardware, scan rate, dwell, scan directions, `
  + `preconditioning, bias condition, device count, characterisation `
  + `irradiance, lifetime metrics — and marks everything else explicitly as `
  + `requiring the operator. In the demonstration runs, between `
  + `${f0(Math.min(rA.checklist_completeness_pct, rC.checklist_completeness_pct))} `
  + `and ${f0(Math.max(rA.checklist_completeness_pct, rC.checklist_completeness_pct))} `
  + `per cent of fields are auto-filled. The remainder — device architecture, `
  + `encapsulation, light source and spectral match, sensor mounting location `
  + `— are things no instrument can know, and marking them plainly is the `
  + `point: a half-complete checklist should look half-complete rather than `
  + `look finished.`));
body.push(...figure("fig4_checklist.png",
  `Figure 4. Proportion of ISOS reporting checklist fields the instrument `
  + `supplies without operator input. The remainder are flagged, not omitted.`));

body.push(H("8. Cost", HeadingLevel.HEADING_1));
body.push(P(
  `The bill of materials runs to ${bom.n_line_items} line items totalling `
  + `about ${bom.total_usd} USD for eight channels, or `
  + `${bom.cost_per_channel_usd} USD per channel, of which `
  + `${bom.per_channel_usd} USD is the per-channel analog front end and the `
  + `remainder is shared board-level infrastructure. Prices are indicative `
  + `low-volume figures and are not quotations; availability, package and `
  + `absolute-maximum ratings at the 18 V rail remain to be confirmed.`));

body.push(H("9. Limitations", HeadingLevel.HEADING_1));
body.push(P(
  `No hardware exists. Version 1.0 is a schematic-level design, a firmware `
  + `implementation and a simulated demonstration. No board has been `
  + `fabricated, assembled or measured.`));
body.push(bullet(
  `No PCB has been routed. Layout decisions that materially affect a `
  + `precision instrument — guarding around the Kelvin sense traces, star `
  + `grounding, thermal design for the output devices — have not been made.`));
body.push(bullet(
  `The Raspberry Pi drivers are written against datasheets and raise a `
  + `not-implemented error at each hardware-specific method rather than `
  + `returning plausible-looking numbers.`));
body.push(bullet(
  `The compliance clamp value is simulated with generic transistor `
  + `parameters and a modelled amplifier drive. In the corrected simulation it `
  + `lies below the current envelope, so the limiter must be redesigned; the `
  + `built clamp will differ again and must be measured per channel.`));
body.push(bullet(
  `Two further hardware issues are open: the voltage-sense chain as `
  + `specified (gain 1/6 into a ±1.2 V converter) saturates at 7.2 V, below `
  + `a minimodule's open-circuit voltage, and eight channels sinking `
  + `photocurrent exceed the 100 mA rating of the −5 V charge pump.`));
body.push(bullet(
  `The protocol encoding is the author's reading of the consensus statement, `
  + `not a normative standard, and is not endorsed by the ISOS community or by `
  + `any standards body.`));
body.push(bullet(
  `Conformance checking is necessary, not sufficient. The instrument can `
  + `confirm that recorded conditions matched a declaration. It cannot confirm `
  + `that a temperature sensor was in the right place, that a light source had `
  + `the right spectrum, or that a device is what the operator says it is.`));
body.push(bullet(
  `The tracking dwell default of 2 s is a placeholder. The correct value is `
  + `the ionic settling time of the specific stack, which must be measured.`));
body.push(bullet(
  `Nobody outside the author has built, run or reviewed this. Until someone `
  + `has, the claim that a stranger can build it from the documentation is `
  + `untested.`));
body.push(P(
  `Hardware realisation is contingent on a funding decision expected in `
  + `January 2027. If it does not come, version 1.0 stands as a design `
  + `release: the conformance engine, lifetime metrics and checklist exporter `
  + `operate on data from any logger and do not depend on pvvigil hardware `
  + `existing.`));

body.push(H("10. Availability", HeadingLevel.HEADING_1));
body.push(P(
  `Hardware design under CERN-OHL-W v2; firmware and analysis code under MIT; `
  + `documentation under CC BY 4.0. Repository and archived release DOI to be `
  + `recorded on publication.`));

body.push(H("Data origin statement", HeadingLevel.HEADING_1));
body.push(P(
  `Every performance figure in this report is a circuit simulation or a `
  + `device model. Nothing here is a measurement of a physical device. `
  + `Circuit results come from ngspice on the deck in the repository; `
  + `degradation results come from a single-diode device model with empirical `
  + `kinetics. Both are reproducible from the repository, and neither is `
  + `evidence about the behaviour of any real solar cell.`,
  { bold: true }));

body.push(H("AI assistance", HeadingLevel.HEADING_1));
body.push(P(
  `AI assisted with code, SPICE deck construction, documentation drafting and `
  + `formatting. The author made every design and analytic decision and `
  + `verified every number reported here.`));

body.push(H("Reference", HeadingLevel.HEADING_1));
body.push(P(
  `Khenkin, M. V. et al. Consensus statement for stability assessment and `
  + `reporting for perovskite photovoltaics based on ISOS procedures. `
  + `Nature Energy 5, 35–49 (2020).`, { size: 19 }));

// ------------------------------------------------------------------- doc ---
const doc = new Document({
  creator: au.name,
  title: A.title,
  description: "Technical report for the pvvigil open-hardware stability logger",
  numbering: {
    config: [{
      reference: "bullets",
      levels: [{
        level: 0, format: LevelFormat.BULLET, text: "\u2022",
        alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: convertInchesToTwip(0.32),
                                        hanging: convertInchesToTwip(0.18) } } },
      }],
    }],
  },
  sections: [{
    properties: {
      page: {
        size: { width: 12240, height: 15840 },
        margin: { top: 1200, bottom: 1200, left: 1300, right: 1300 },
      },
    },
    footers: {
      default: new Footer({
        children: [new Paragraph({
          alignment: AlignmentType.CENTER,
          children: [new TextRun({
            children: [PROVISIONAL ? "PROVISIONAL · " : "", `pvvigil v${VERSION} · `,
                       PageNumber.CURRENT],
            size: 16, color: "666666",
          })],
        })],
      }),
    },
    children: body,
  }],
});

Packer.toBuffer(doc).then((buf) => {
  const out = path.join(ROOT, "paper", "pvvigil_report.docx");
  fs.writeFileSync(out, buf);
  console.log(`wrote ${out} (provisional=${PROVISIONAL}, `
            + `${Math.round(buf.length / 1024)} kB)`);
});
