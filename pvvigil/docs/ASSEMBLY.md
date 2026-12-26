# Assembly procedure

**This procedure has never been executed.** It is written from the design, not
from a build, because no board has been fabricated. The first person to follow
it — including the author — should expect to correct it, and should record
every correction. That is a statement of fact about this release, not an
outstanding review item.

Budget: roughly 771 USD in parts for eight channels (`hardware/bom/bom.csv`),
about 96 USD per channel. One working day for a builder comfortable with
0.65 mm-pitch SMD, plus a day for calibration.

## Before you start

- [ ] Every part in `bom.csv` confirmed in stock, in the specified package,
      and rated for the 18 V rail. Substitutions recorded in the BOM notes.
- [ ] PCB fabricated and inspected. **The layout does not exist in v1.0** —
      this step is blocked until it does.
- [ ] ESD-safe bench, temperature-controlled iron, hot-air station,
      bench supply with adjustable current limit, DMM with 5½ digits or
      better, oscilloscope.

## Stage 1 — Power, before anything else

Populate only the supply section: PS1, U30, U31, U32 and their passives.

1. Set the bench supply to 24 V with the current limit at 100 mA. Apply
   power. If the limit trips, stop and find the short.
2. Confirm at the test points: +18 V within ±0.3 V, −5 V within ±0.3 V,
   and the regulated analog rail within its tolerance.
3. Leave it powered for fifteen minutes. Check U30's heatsink is warm, not
   hot. LM317 dissipation at full load is the first thermal risk on this
   board.

**Do not populate any analog part until all three rails are confirmed.** A
reversed charge pump puts −5 V where an op-amp expects ground and destroys
the entire channel array at once.

## Stage 2 — Digital and reference

4. Populate U1–U2 (ADC), U3–U4 (DAC), U5 (reference), U23 (RTC).
5. Fit the Pi. Install the firmware:

   ```bash
   git clone <repository-url> && cd pvvigil
   pip install -e firmware/ -e analysis/
   ```

6. Confirm SPI and I²C enumerate, and that U5 reads 2.5000 V ±2 mV on the DMM.
   The reference is the origin of every voltage and current number the
   instrument will ever produce; if it is wrong, everything downstream is
   wrong by the same factor and no later check will catch it.

## Stage 3 — One channel, completely

Populate channel 0 only: U10, Q1–Q4, U11–U13, R1–R9, J1.

7. **Before connecting any device**, put a 220 Ω 2 W resistor across the force
   terminals as a dummy load.
8. Command 1.000 V. Measure at the resistor with the DMM. Expect
   1.000 V ±20 mV before calibration; a larger error means the scaler network
   is wrong.
9. Sweep 0 to 10 V in 1 V steps. Current through 220 Ω should track V/220
   linearly. Departure from linearity above about 8 V means the output stage
   is running out of headroom — check the +18 V rail under load.
10. **Verify the compliance clamp.** Replace the dummy load with 10 Ω. Command
    5 V. Ohm's law would give 500 mA; the limiter must hold it above the
    200 mA envelope and well below damage. **Blocked:** the corrected
    simulation clamps at 123 mA, inside the envelope, so `Rlim` and the base
    drive must be redesigned first (`hardware/DESIGN.md` §9). Record the
    actual clamp current; the built value will differ from any simulation.

    If the current does not clamp, stop. Every subsequent step risks a module.

11. **Verify Kelvin sensing.** Add a deliberate 1 Ω resistor in the force lead.
    The sensed voltage must not change by more than a few hundred microvolts.
    If it moves by roughly 1 Ω × I, the sense lines are shorted to force
    somewhere.

## Stage 4 — Remaining channels

12. Populate channels 1–7. Repeat steps 8, 10 and 11 for each. Record the
    clamp current per channel; spread above ±15 % suggests a resistor
    tolerance problem in `Rlim`.
13. Cross-talk check: hold channel 0 at 5 V into 220 Ω, sweep channel 1 across
    its full range, and watch channel 0. Movement above 1 mV means a ground
    return is shared where it should not be.

## Stage 5 — Sensors

14. Fit U20–U21 and the PT1000s. Confirm all eight read within ±1 °C of each
    other at room temperature. An outlier is usually a broken 4-wire
    connection reading as a 2-wire.
15. Fit U22 (SHT45), confirm plausible ambient values.
16. Fit PD1 (reference cell) and K1 (lamp relay). Confirm the relay switches
    and that the reference cell responds to illumination.

## Stage 6 — Bonding sensors to devices

17. Bond one PT1000 to each module backsheet with thermally conductive
    adhesive, away from the busbars and away from the aperture.
18. **Record where.** Sensor location is a reportable field and materially
    changes the temperature a run claims to have held.

## Stage 7 — End-to-end

19. Run the test suite: `python -m pytest tests/ -q` — all 58 tests must pass.
20. Run a one-hour ISOS-L-1 on dummy loads and confirm the logger writes all
    three files and a conformance verdict.
21. Proceed to `docs/CALIBRATION.md`. **The instrument is not usable for
    reportable measurements until calibration is complete and recorded.**
