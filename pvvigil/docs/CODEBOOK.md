# Codebook

Every column pvvigil writes, its units, and how it is produced.

## `<run_id>_timeseries.csv`

One row per channel per sample interval.

| Column | Unit | Definition |
| --- | --- | --- |
| `timestamp_utc` | ISO 8601 | Sample time, UTC, from the DS3231 RTC |
| `elapsed_h` | h | Hours since the run started |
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
| `protocol` | Declared ISOS code, family, level, description |
| `preflight` | Whether the rig could support the declaration before the run started |
| `conditions` | Per-measurand mean, min, max, n, and fraction of samples outside the protocol band |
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
| `T80_extrapolated` | Stretched-exponential extrapolation, computed **only** when T80 was not reached, always flagged, model parameters always reported |
| `burn_in_h` | Time at which the smoothed decay rate first falls below 20 % of its initial magnitude. Returns nothing, with a reason, when the break lies past half the run — that is long-term decay, not burn-in |

Every metric that cannot be computed returns a reason string rather than a
null, so a blank in a report can always be traced to why it is blank.
