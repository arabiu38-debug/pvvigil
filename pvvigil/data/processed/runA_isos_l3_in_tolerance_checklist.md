# ISOS reporting checklist -- runA_isos_l3_in_tolerance

**Fields supplied:** 22 of 32 (68.8 %)

| Field | Value |
| --- | --- |
| `achieved_protocol` | ISOS-L-3 |
| `atmosphere` | NOT_SUPPLIED |
| `bias_condition` | mppt |
| `burn_in_h` | 66.5575 |
| `conformant` | True |
| `data_origin` | SIMULATED - not a measurement |
| `declared_protocol` | ISOS-L-3 |
| `device_active_area_cm2` | 11.0 |
| `device_architecture` | NOT_SUPPLIED |
| `encapsulation` | NOT_SUPPLIED |
| `hysteresis_index` | 0.007 |
| `initial_ff` | None |
| `initial_jsc_mA_cm2` | NOT_SUPPLIED |
| `initial_pce_pct` | 19.3851 |
| `initial_voc_V` | None |
| `jv_dwell_s` | 0.05 |
| `jv_scan_directions` | ["forward", "reverse"] |
| `jv_scan_rate_V_per_s` | 1.0 |
| `light_source` | NOT_SUPPLIED |
| `mppt_algorithm` | perturb_and_observe_dwelled |
| `mppt_dwell_s` | 2.0 |
| `mppt_hardware` | SimulatedHAL (NO HARDWARE -- all values are modelled) |
| `n_devices` | 8 |
| `n_subcells` | NOT_SUPPLIED |
| `preconditioning` | none |
| `reporting_statistic` | median across 8 channels |
| `spectral_match` | NOT_SUPPLIED |
| `substrate` | NOT_SUPPLIED |
| `t80_h` | 520.3135 |
| `temperature_measurement_location` | NOT_SUPPLIED |
| `ts80_h` | 928.9875 (median of the 6 of 8 channels that reached it) |
| `uv_content` | NOT_SUPPLIED |

## Fields the operator must still supply

- `atmosphere`
- `device_architecture`
- `encapsulation`
- `initial_jsc_mA_cm2`
- `light_source`
- `n_subcells`
- `spectral_match`
- `substrate`
- `temperature_measurement_location`
- `uv_content`
