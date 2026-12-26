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
| Hardware compliance clamp | ≈271 mA (simulated) | 6.2 Ω limiter, `hardware/spice/` |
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

`Rlim` is 6.2 Ω, sized from the *simulated* clamp point rather than the
textbook 0.6 V ÷ I: the discrete limiter has a soft knee and clamps well above
the ideal value.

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

- **No routed PCB.** Schematic capture, netlist and simulation only. Layout,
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
python code/01_validate_frontend.py
```

Writes `hardware/spice/frontend_validation.json` with checks C1–C4 and the
simulated J–V curve used in Figure 1.
