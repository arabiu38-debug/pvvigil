# pvvigil hardware design

**Status:** v1.0.0, author-verified. Schematic-level design, validated in
simulation. No board has been fabricated. See `docs/LIMITATIONS.md` before
relying on anything here.

An eight-channel four-quadrant source-measure instrument for ageing thin-film
photovoltaic modules and minimodules under a declared ISOS protocol, hosted on
a Raspberry Pi 5.

## 1. Why not an existing open design

Two open-hardware stability loggers already serve this community well, and
pvvigil is not a replacement for either. The 12-channel MPPT logger published
at IEEE PVSC 48 covers devices up to roughly 150 mA and 3 V, with schematics,
layouts and firmware released. `perovskino` publishes a galvanostatic MPPT
tracker with a companion assembly protocol. Both target *cells*.

A series-interconnected minimodule sits outside that envelope. An 11 cm²
p-i-n minimodule with seven sub-cells operates near 8 V open-circuit, so a
3 V front end cannot reach its Voc, let alone sweep past it. pvvigil exists
for the module regime and adds one thing neither design attempts: the run's
conformance to its declared ISOS protocol is enforced by the instrument and
recorded in the data, rather than left to the operator's notebook.

## 2. Electrical envelope

| Parameter | Value | Set by |
| --- | --- | --- |
| Channels | 8 | Two ADS131M08, two AD5686R |
| Voltage range at the device | −2.0 to +14.5 V | DAC ×3.3 scaler with −2 V offset |
| Current envelope | ±200 mA | Design specification |
| Hardware compliance clamp | 123 mA in the corrected simulation; inside the envelope, open (§9) | 6.2 Ω limiter, `hardware/spice/` |
| Voltage sense | 4-wire Kelvin, differential | INA828, G = 1/6 |
| Current sense | dual range, 1 Ω / 100 Ω, autoranged | INA828 G = 5, ADG1219 |
| Positive rail | +18 V | LM317 from 24 V |
| Negative rail | −5 V | LT1054 charge pump |

The negative rail is not optional. Reverse-bias holds are what ISOS-V
protocols are for, and a single-supply front end cannot produce them.

## 3. Per-channel front end

```
 DAC ──► ×3.3 scaler ──► error ──► Vbe-multiplier ──► class-AB ──► Rlim ──► Rsh ──► FORCE
         (−2 V offset)    amp        split drive       Q1/Q2      6.2 Ω    1 Ω│100 Ω
                            ▲                                                    │
                            └──────────── Kelvin SENSE (INA828) ◄────────────────┘
```

Three design decisions came out of simulation rather than inspection, and each
is reproducible by running `code/01_validate_frontend.py`:

**The amplifier must sink, not source.** An illuminated module pushes current
out. To hold it anywhere below Voc the front end has to absorb that current,
which is quadrant IV operation and needs a complementary output pair, not a
single-ended driver. Check C1 confirms the negative rail carries the
photocurrent across the whole generating region.

**Compliance limiting is mandatory, not a nicety.** Without it, a sweep that
continues past Voc runs to several amps in simulation — enough to destroy the
module and saturate the shunt amplifier. Firmware-only limiting is not
adequate, because a firmware fault then becomes a destroyed sample. The
limiter is a Vbe-sense pair across `Rlim`.

**The limiter cannot share a drive node with the output pair.** With a single
drive node, the limiter transistors' base–collector junctions forward-bias in
the opposite quadrant and steal roughly 9 mA even at Isc — a 28 % current
error that would have looked like a calibration problem on the bench. The
Vbe-multiplier split drive gives each limiter its own reference.

`Rlim` is 6.2 Ω. v1.0 sized it from a simulated clamp point of 266–271 mA,
but that number came from the output-pair currents of a deck with an
unbounded amplifier model. Corrected, the deck clamps at 123 mA, inside the
envelope, so `Rlim` and the base drive need redesign (§9).

## 4. Kelvin sensing

Force and sense are separate terminals at each of the four poles of `J1`.
In simulation, 0.25 Ω of lead and contact resistance per side puts about
16 mV of error into a two-wire reading at the maximum power point. On a
module whose Voc is 8 V that is a 0.2 % error that drifts with contact
condition over a six-week run, which is exactly the kind of slow drift that
gets mistaken for degradation. Four-pole terminal blocks are why the
per-channel connector cost is what it is.

## 5. Environmental instrumentation

| Measurand | Part | Notes |
| --- | --- | --- |
| Device temperature | PT1000 class A + MAX31865 | One per channel, bonded to the backsheet. The mounting location is a reportable field, because a sensor on the chamber wall measures something different from one on the device. |
| Ambient T and RH | SHT45 | ±1.0 % RH |
| Irradiance | calibrated reference cell | Spectral match to the device and calibration interval are recorded by the operator in `data/raw/CALIBRATION_LOG.csv`; the mismatch factor does not cancel and is a reportable field |
| Time | DS3231 | Battery-backed; a six-week run must survive a power cut without losing its time base |

## 6. Characterisation lamp

Dark-storage (ISOS-D) and electrical-bias (ISOS-V) protocols age devices
without illumination, but a J–V curve measured in the dark carries no power
and yields no lifetime metric. `K1` switches a characterisation lamp for the
sweep and restores the ageing condition afterwards. The applied irradiance is
written into the run metadata, because it is part of how the reported
performance was obtained.

This is not a detail. Without it, every dark-storage run produces a
divide-by-zero where its T80 should be — which is how the omission was found.

## 7. What is not in this release

- **No schematic or netlist file.** `hardware/schematic/` is empty; the design
  exists as this document, the BOM and the single-channel SPICE deck.
- **No routed PCB.** Layout,
  particularly the guarding around the Kelvin sense traces and the thermal
  design for the output transistors, is the first task of v1.1.
- **No bench-verified drivers.** `firmware/pvvigil/hal/pi.py` is written
  against the datasheets and raises `NotImplementedError` at the four
  hardware-specific methods rather than pretending to work.
- **No measured performance.** Every number in this repository is either a
  circuit simulation or a device model, and is labelled as such at every
  point of use.

## 8. Reproducing the validation

```bash
sudo apt-get install ngspice
python code/01_validate_frontend.py   # fails if ngspice writes no output
```

Writes `hardware/spice/frontend_validation.json` with checks C1–C4 and the
simulated J–V curve used in Figure 1.

## 9. Open design issues (review of 2026-12-25)

These were found after the v1.0.0 release and are **not resolved**. Each needs
a design decision by the author before a PCB is routed. None is fixed by a
firmware change.

1. **The compliance clamp sits inside the envelope.** v1.0 read device current
   from the output-pair collector currents and modelled the error amplifier
   as an unbounded source; measured at the shunt, that model drove 3.35 A into
   the device and the reported 266 mA clamp was not what the deck showed.
   With the amplifier limited to its rails and current measured at the shunt,
   the limiter clamps at **123 mA**, below the ±200 mA envelope (check C4
   fails). The clamp point also depends on the base drive the amplifier can
   deliver, which the deck represents only by the 1 kΩ output impedance of the
   amplifier model. Design the base-drive network, then size `Rlim` from the
   corrected simulation.
2. **The voltage-sense chain saturates at 7.2 V.** An INA828 at G = 1/6 into an
   ADS131M08 (±1.2 V full scale with its internal reference) clips above
   1.2 × 6 = 7.2 V, below the ~8 V Voc this instrument exists for. The INA828's
   minimum gain is 1, so G = 1/6 also needs a divider ahead of it. About 1/14
   attenuation covers −2 to +14.5 V. `firmware/pvvigil/hal/pi.py`
   (`INA_GAIN_VOLTAGE`) must change with the hardware.
3. **The −5 V rail is overloaded.** In quadrant IV the photocurrent sinks into
   the negative rail (check C1). Eight channels at ~33 mA is ~265 mA plus the
   amplifier supply current; the LT1054 is rated for 100 mA.
4. **The range switch's ratings are unchecked.** The ADG1219 is an SPDT switch
   with ~120 Ω typical on-resistance; a continuous-current rating of about
   30 mA is reported but has not been confirmed from the datasheet. If it sits
   in the current path it cannot carry a module's current or sit in series
   with a 1 Ω shunt. The design does not yet show where it sits.
