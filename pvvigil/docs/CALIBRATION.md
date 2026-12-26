# Calibration procedure

**Never executed.** Written from the design, because no board has been
fabricated. Traceability fields below are deliberately blank: they can only be
filled in by the operator at calibration time, against whichever reference
instruments are actually used.

Calibration is what separates an instrument from a circuit. A stability run
is a differential measurement over weeks, so what matters most is not absolute
accuracy on day one but that the errors do not *drift* between the first J–V
and the last. A gain error of 1 % that stays at 1 % costs nothing when T80 is
computed as a ratio to the initial value. A gain error that wanders by 1 %
over six weeks is indistinguishable from 1 % of degradation.

Order the checks accordingly: first the things that drift, then the things
that only offset.

## What you need

| Reference | Requirement | Why |
| --- | --- | --- |
| DMM | 6½ digit, calibration certificate in date | Voltage and current transfer standard |
| Precision resistors | 100 Ω and 10 kΩ, 0.01 %, low tempco | Current-path transfer |
| Temperature reference | Calibrated probe or a stirred ice/water bath | RTD verification |
| Reference cell | Calibrated, spectrally matched, certificate in date | Irradiance |
| Solar simulator | Class AAA preferred, spectral mismatch recorded | Irradiance and J–V |

**Record for each: instrument, serial number, certificate number, calibration
date, and next-due date**, into `data/raw/CALIBRATION_LOG.csv`. A calibration
whose traceability cannot be stated is not a calibration, and a reviewer is
entitled to ask. The log file ships with headers and no rows for exactly this
reason — an empty log is honest, a pre-filled one would not be.

## 1. Voltage, per channel

1. Connect the DMM across the sense terminals with nothing else attached.
2. Command −2.0, −1.0, 0, 1, 2, 4, 6, 8, 10, 12, 14.5 V. At each, record
   commanded, sensed, and DMM values. Dwell 5 s before reading.
3. Least-squares fit `V_true = gain × V_sensed + offset`.
4. Store per channel in `calibration.json`:

   ```json
   {"ch0": {"voltage": {"gain": 1.0021, "offset": -0.00042}}}
   ```

5. **Acceptance:** residual below 0.5 mV across the range. Larger residuals,
   or curvature in the residual plot, mean the INA828 is being driven outside
   its input range — not a calibration problem.

## 2. Current, per channel and per range

Do both shunt ranges. They are separate measurements with separate constants.

6. **High-current range (1 Ω).** Put the 100 Ω 0.01 % resistor across the
   force terminals. Command 1, 2, 5, 10, 15 V, giving 10 to 150 mA. Compute
   true current from the commanded voltage and the certified resistance; the
   DMM in series is a useful cross-check but adds burden.
7. **Low-current range (100 Ω).** Use the 10 kΩ resistor. Command 1 to 15 V,
   giving 100 µA to 1.5 mA.
8. Fit gain and offset per range per channel.
9. **Acceptance:** 0.1 % of reading plus 20 nA. If the low range will not
   meet this, check for leakage across the terminal block — flux residue is
   the usual culprit and is worth a proper clean before assuming a design
   fault.

10. **Autorange continuity.** Sweep slowly through the 0.9–1.5 mA switching
    band. There must be no step at the transition. A visible step means the
    two ranges disagree, and it will appear in aged data as a discontinuity
    partway down a degradation curve.

## 3. Compliance clamp

11. Record the actual clamp current per channel (assembly step 10). Write it
    into `calibration.json` under `compliance_clamp_mA`. This is documentation,
    not correction — it must be reported, because it bounds what the
    instrument can do to a device in a fault.

## 4. Temperature

12. Ice bath, then a stirred bath at 65 °C measured with the reference probe.
13. Two-point fit per RTD.
14. **Acceptance:** ±0.5 °C at 65 °C. The ISOS-L-2 and L-3 tolerance is
    ±2 °C, so the sensor must be several times better than the band it is
    used to police, or the conformance engine will be adjudicating with an
    instrument that cannot resolve the question.
15. Record the bonding location per channel. Again: this is a reportable field.

## 5. Humidity

16. Saturated-salt reference chambers give fixed points at room temperature:
    lithium chloride ≈ 11 % RH, magnesium chloride ≈ 33 %, sodium chloride
    ≈ 75 %. Allow several hours to equilibrate.
17. **Acceptance:** ±2 % RH. Note that the SHT45 is a ±1.0 % part and the
    ISOS-L-3 band is ±10 %, so humidity is comfortable — but only if the
    sensor is in the same air as the device, not in the instrument enclosure.

## 6. Irradiance

18. Under the solar simulator, set 1000 W/m² using the certified reference
    cell. Record the pvvigil reference-cell reading and fit a single gain.
19. Record the spectral mismatch factor between the reference cell and the
    device under test. **This does not cancel out** and it belongs in the
    reporting checklist.

## 7. End-to-end verification

20. Measure a stable reference device (a silicon cell is ideal — it does not
    degrade on the timescale of the check) on pvvigil and on a calibrated
    commercial source-measure unit within the same hour.
21. **Acceptance:** Voc within 0.5 %, Isc within 1 %, Pmax within 1.5 %.
22. Repeat this comparison monthly during any long campaign and log it. This
    single check catches drift that every per-parameter calibration above
    will miss, because it exercises the whole chain at once.

## 8. Recalibration interval

- Voltage and current: every 12 months, or after any repair to a channel.
- Temperature and humidity: every 12 months.
- Irradiance: every 6 months, or whenever the lamp is replaced.
- Reference-device comparison: monthly during a campaign.

Record every calibration in `data/raw/CALIBRATION_LOG.csv` with date,
operator, reference instruments and certificate numbers. A stability dataset
whose calibration history cannot be reconstructed cannot support the lifetime
claims made from it.
