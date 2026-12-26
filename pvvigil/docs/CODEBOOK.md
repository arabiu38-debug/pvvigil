# Codebook

Every column pvvigil writes, its units, and how it is produced.

## `<run_id>_timeseries.csv`

One row per channel per sample interval.

| Column | Unit | Definition |
| --- | --- | --- |
| `timestamp_utc` | ISO 8601 | Time the row's measurement was taken, UTC: run start plus the clock reading (DS3231 RTC / monotonic clock on hardware, the simulator's clock in simulation) |
| `elapsed_h` | h | Hours since the run started, read from the same clock, not counted. A sample taken late because earlier work overran is recorded when it was taken |
| `channel` | integer 0–7 | Measurement channel |
| `voltage_V` | V | Device voltage, 4-wire Kelvin, calibration applied |
| `current_A` | A | Device current. Positive = device generating. Autoranged; the active shunt is not recorded per row because calibration makes the ranges continuous (verified at calibration step 10) |
| `power_W` | W | `voltage_V × current_A`. Positive = generating |
| `bias_mode` | enum | `oc`, `sc`, `mpp_fixed`, `mppt`, `fixed_bias` |
| `temperature_device_C` | °C | PT1000 bonded to the module backsheet. **Location is a reportable field** |
| `temperature_ambient_C` | °C | SHT45 |
| `relative_humidity_pct` | % | SHT45 |
| `irradiance_W_m2` | W/m² | Calibrated reference cell. Spectral mismatch to the device is *not* corrected here |

## `<run_id>_jv.csv`

One row per J–V point. Both scan directions are always stored; there is no
option to keep only one, because a single-direction J–V on a hysteretic device
is not interpretable without knowing which direction it was.

| Column | Unit | Definition |
| --- | --- | --- |
| `timestamp_utc` | ISO 8601 | Start of the sweep |
| `elapsed_h` | h | Hours since the run started |
| `channel` | integer | Measurement channel |
| `direction` | `forward` \| `reverse` | `forward` = from `v_start` upward; `reverse` = from `v_end` downward |
| `voltage_V` | V | Applied voltage, Kelvin-sensed |
| `current_A` | A | Measured current |

## `<run_id>_metadata.json`

| Key | Content |
| --- | --- |
| `schema_version` | `pvvigil-run-1.0` |
| `backend` | Instrument identity. Contains `Simulated` when no hardware was used |
| `simulated` | Boolean. **If true, nothing in the run is a measurement** |
| `config` | Full run configuration, including MPPT and sweep parameters |
| `protocol` | Declared ISOS code, family, level, description, and the temperature setpoint judged against (65 or 85 °C where the protocol allows both) |
| `timing` | Clock used (`simulated` or `monotonic`), samples taken, sample slots missed because earlier work overran, longest gap between samples, elapsed seconds |
| `preflight` | Whether the rig could support the declaration before the run started |
| `conditions` | Per-measurand mean, min, max, n; fraction of samples outside each band the family uses (`frac_out_of_band_by_setpoint`) and the declared one (`frac_out_of_band`); fraction of samples illuminated (`frac_lit`); completed thermal cycles (`n_cycles`, ISOS-T only); longest gap between J–V sweeps |
| `conformance` | Declared vs achieved protocol, failures, warnings |
| `reporting_checklist` | Checklist fields, auto-filled where the instrument knows them, `NOT_SUPPLIED` where only the operator can |

## Derived quantities (`analysis/pvvigil_analysis`)

| Quantity | Definition |
| --- | --- |
| `pmax_W` | Maximum of `V × I` over a sweep, per channel per direction |
| `voc_V` | Linear interpolation of voltage at `I = 0`. Interpolated, not snapped to the sample grid, which would bias Voc by up to one step |
| `isc_A` | Linear interpolation of current at `V = 0` |
| `fill_factor` | `pmax / (voc × isc)` |
| `hysteresis_index` | `(P_reverse − P_forward) / max(P_reverse, P_forward)`. **Positive means the reverse scan reports more power**, the usual sign for p-i-n perovskite devices |
| `T80` | Time from the start of the run to 80 % of the **initial** Pmax |
| `Ts80` | Time from the start of the run to 80 % of the **post-burn-in peak** Pmax |
| `T80_extrapolated` | Computed **only** when T80 was not reached, always flagged. Linear and stretched-exponential (`A·exp(−(t/τ)^β)`, A free) fits to the decay after burn-in; `range_h` holds both results and `value_h` the conservative (lower) one. Model parameters always reported |
| `burn_in_h` | Three time constants of an exponential burn-in fitted, together with a linear long-term decay, to the first half of the run. Accepted only as a loss of at least 1 % decaying at least 4× faster than what follows (pvvigil defaults). Returns nothing, with a reason, when there is no distinct burn-in or it would end past half the run |

Every metric that cannot be computed returns a reason string rather than a
null, so a blank in a report can always be traced to why it is blank.

## Checklist values derived from the data

`pvvigil_analysis.checklist.summarise` fills `t80_h`, `ts80_h`, `burn_in_h`,
`initial_voc_V`, `initial_ff`, `hysteresis_index` and, when the operator gives
the active area, `initial_pce_pct`, each as the **median across channels**
(first sweep for the initial values), and sets `reporting_statistic`
accordingly. `initial_jsc_mA_cm2` stays `NOT_SUPPLIED`: for a series module it
depends on the sub-cell area, which only the operator knows.
