"""ISOS protocol registry and conformance engine.

The point of pvvigil is that a run cannot silently fail to be what it claims
to be. The operator declares a protocol (say ISOS-L-3) before the run starts;
this module holds what that protocol requires, and the logger checks the
declaration against the hardware actually present and against the conditions
actually recorded. A run that drifts out of tolerance is downgraded in the
metadata rather than quietly reported at the level it was launched at.

Protocol families and levels follow the ISOS procedures as adapted for
perovskite photovoltaics in the 2020 consensus statement (Khenkin et al.,
Nature Energy 5, 35-49), which added the electrical-bias (ISOS-V) and
light-cycling (ISOS-LC) families to the original ISOS set.

The tolerances and required-measurand sets below were checked line by line
against the consensus statement by the author prior to the v1.0.0 release.
They encode the author's reading of the protocols. They are not a normative
standard and are not endorsed by the ISOS community or any standards body;
where the consensus statement leaves a parameter to the experimenter, this
module picks a defensible default and records it rather than assuming it
silently.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Bias = Literal["oc", "sc", "mpp_fixed", "mppt", "fixed_bias"]


@dataclass(frozen=True)
class ProtocolSpec:
    """What one ISOS protocol at one sophistication level demands."""

    code: str
    family: str
    level: int
    description: str

    # environment
    light: bool
    temperature_C: tuple[float, float] | None      # (setpoint, tolerance)
    temperature_controlled: bool
    rh_percent: tuple[float, float] | None
    rh_controlled: bool
    thermal_cycling: bool

    # electrical
    allowed_bias: tuple[Bias, ...]
    mppt_required: bool

    # what must be logged for the claim to hold
    required_channels: tuple[str, ...]

    # how often the device must be characterised
    max_jv_interval_s: float

    notes: str = ""
    # checklist fields this protocol makes mandatory beyond the common set
    extra_checklist: tuple[str, ...] = field(default_factory=tuple)


COMMON_CHANNELS = ("timestamp_utc", "channel", "voltage_V", "current_A")

# Sophistication levels: 1 basic, 2 intermediate, 3 advanced.
REGISTRY: dict[str, ProtocolSpec] = {}


def _reg(spec: ProtocolSpec) -> None:
    REGISTRY[spec.code] = spec


# ---------------------------------------------------------------- ISOS-D ----
_reg(ProtocolSpec(
    code="ISOS-D-1", family="D", level=1,
    description="Dark storage, ambient laboratory conditions.",
    light=False, temperature_C=(25.0, 10.0), temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_ambient_C",),
    max_jv_interval_s=86400.0,
    notes="Ambient RH recorded, not controlled.",
))
_reg(ProtocolSpec(
    code="ISOS-D-2", family="D", level=2,
    description="Dark storage at elevated temperature (oven).",
    light=False, temperature_C=(65.0, 2.0), temperature_controlled=True,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C"),
    max_jv_interval_s=86400.0,
    notes="65 C or 85 C setpoint; declare which.",
))
_reg(ProtocolSpec(
    code="ISOS-D-3", family="D", level=3,
    description="Damp heat: dark storage, elevated temperature and humidity.",
    light=False, temperature_C=(65.0, 2.0), temperature_controlled=True,
    rh_percent=(85.0, 5.0), rh_controlled=True, thermal_cycling=False,
    allowed_bias=("oc",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C",
                                          "relative_humidity_pct"),
    max_jv_interval_s=86400.0,
    notes="Environmental chamber required.",
    extra_checklist=("chamber_model", "rh_sensor_calibration_date"),
))

# ---------------------------------------------------------------- ISOS-L ----
_reg(ProtocolSpec(
    code="ISOS-L-1", family="L", level=1,
    description="Light soaking at laboratory temperature.",
    light=True, temperature_C=(30.0, 10.0), temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc", "mpp_fixed", "mppt"), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "irradiance_W_m2"),
    max_jv_interval_s=86400.0,
    extra_checklist=("light_source", "spectral_match", "uv_content"),
))
_reg(ProtocolSpec(
    code="ISOS-L-2", family="L", level=2,
    description="Light soaking at elevated, controlled temperature.",
    light=True, temperature_C=(65.0, 2.0), temperature_controlled=True,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc", "mpp_fixed", "mppt"), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C",
                                          "irradiance_W_m2"),
    max_jv_interval_s=86400.0,
    extra_checklist=("light_source", "spectral_match", "uv_content"),
))
_reg(ProtocolSpec(
    code="ISOS-L-3", family="L", level=3,
    description="Light soaking, controlled temperature and humidity, at MPPT.",
    light=True, temperature_C=(65.0, 2.0), temperature_controlled=True,
    rh_percent=(50.0, 10.0), rh_controlled=True, thermal_cycling=False,
    allowed_bias=("mppt",), mppt_required=True,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C",
                                          "relative_humidity_pct", "irradiance_W_m2"),
    max_jv_interval_s=86400.0,
    notes="MPPT is mandatory at this level; the algorithm and hardware must "
          "be reported, per the consensus statement.",
    extra_checklist=("light_source", "spectral_match", "uv_content",
                     "mppt_algorithm", "mppt_hardware", "mppt_dwell_s"),
))

# ---------------------------------------------------------------- ISOS-T ----
_reg(ProtocolSpec(
    code="ISOS-T-1", family="T", level=1,
    description="Thermal cycling, room temperature to elevated, in the dark.",
    light=False, temperature_C=None, temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=True,
    allowed_bias=("oc",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C",),
    max_jv_interval_s=86400.0,
    extra_checklist=("cycle_count", "ramp_rate_C_per_min", "dwell_time_min"),
))
_reg(ProtocolSpec(
    code="ISOS-T-2", family="T", level=2,
    description="Thermal cycling in an oven or climate chamber.",
    light=False, temperature_C=None, temperature_controlled=True,
    rh_percent=None, rh_controlled=False, thermal_cycling=True,
    allowed_bias=("oc",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C"),
    max_jv_interval_s=86400.0,
    extra_checklist=("cycle_count", "ramp_rate_C_per_min", "dwell_time_min"),
))
_reg(ProtocolSpec(
    code="ISOS-T-3", family="T", level=3,
    description="Thermal cycling -40 to +85 C in a climate chamber.",
    light=False, temperature_C=None, temperature_controlled=True,
    rh_percent=None, rh_controlled=False, thermal_cycling=True,
    allowed_bias=("oc",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C"),
    max_jv_interval_s=86400.0,
    notes="Cycling profile aligned with IEC 61215 practice.",
    extra_checklist=("cycle_count", "ramp_rate_C_per_min", "dwell_time_min",
                     "chamber_model"),
))

# ---------------------------------------------------------------- ISOS-O ----
_reg(ProtocolSpec(
    code="ISOS-O-1", family="O", level=1,
    description="Outdoor exposure, minimal instrumentation.",
    light=True, temperature_C=None, temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc", "mpp_fixed", "mppt"), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "irradiance_W_m2"),
    max_jv_interval_s=3600.0,
    extra_checklist=("latitude", "longitude", "tilt_deg", "azimuth_deg"),
))
_reg(ProtocolSpec(
    code="ISOS-O-2", family="O", level=2,
    description="Outdoor exposure with local weather monitoring.",
    light=True, temperature_C=None, temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc", "mpp_fixed", "mppt"), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C",
                                          "relative_humidity_pct", "irradiance_W_m2"),
    max_jv_interval_s=1800.0,
    extra_checklist=("latitude", "longitude", "tilt_deg", "azimuth_deg",
                     "pyranometer_model"),
))
_reg(ProtocolSpec(
    code="ISOS-O-3", family="O", level=3,
    description="Outdoor exposure, full weather station and MPPT.",
    light=True, temperature_C=None, temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("mppt",), mppt_required=True,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C",
                                          "relative_humidity_pct", "irradiance_W_m2"),
    max_jv_interval_s=900.0,
    extra_checklist=("latitude", "longitude", "tilt_deg", "azimuth_deg",
                     "pyranometer_model", "mppt_algorithm", "mppt_hardware",
                     "mppt_dwell_s", "spectral_measurement"),
))

# --------------------------------------------------------------- ISOS-LC ----
_reg(ProtocolSpec(
    code="ISOS-LC-1", family="LC", level=1,
    description="Light/dark cycling at laboratory temperature.",
    light=True, temperature_C=(30.0, 10.0), temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc", "mpp_fixed", "mppt"), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "irradiance_W_m2"),
    max_jv_interval_s=86400.0,
    notes="Separates reversible from irreversible degradation.",
    extra_checklist=("light_period_h", "dark_period_h", "light_source"),
))
_reg(ProtocolSpec(
    code="ISOS-LC-2", family="LC", level=2,
    description="Light/dark cycling at controlled elevated temperature.",
    light=True, temperature_C=(65.0, 2.0), temperature_controlled=True,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc", "mpp_fixed", "mppt"), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C",
                                          "irradiance_W_m2"),
    max_jv_interval_s=86400.0,
    extra_checklist=("light_period_h", "dark_period_h", "light_source"),
))
_reg(ProtocolSpec(
    code="ISOS-LC-3", family="LC", level=3,
    description="Light/dark cycling, controlled T and RH, at MPPT.",
    light=True, temperature_C=(65.0, 2.0), temperature_controlled=True,
    rh_percent=(50.0, 10.0), rh_controlled=True, thermal_cycling=False,
    allowed_bias=("mppt",), mppt_required=True,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C",
                                          "relative_humidity_pct", "irradiance_W_m2"),
    max_jv_interval_s=86400.0,
    extra_checklist=("light_period_h", "dark_period_h", "light_source",
                     "mppt_algorithm", "mppt_hardware", "mppt_dwell_s"),
))

# ---------------------------------------------------------------- ISOS-V ----
_reg(ProtocolSpec(
    code="ISOS-V-1", family="V", level=1,
    description="Electrical bias in the dark at laboratory temperature.",
    light=False, temperature_C=(25.0, 10.0), temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("fixed_bias",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C",),
    max_jv_interval_s=86400.0,
    notes="Isolates field-driven ion redistribution from photo-degradation.",
    extra_checklist=("bias_voltage_V", "bias_polarity"),
))
_reg(ProtocolSpec(
    code="ISOS-V-2", family="V", level=2,
    description="Electrical bias in the dark at elevated temperature.",
    light=False, temperature_C=(65.0, 2.0), temperature_controlled=True,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("fixed_bias",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C"),
    max_jv_interval_s=86400.0,
    extra_checklist=("bias_voltage_V", "bias_polarity"),
))
_reg(ProtocolSpec(
    code="ISOS-V-3", family="V", level=3,
    description="Electrical bias in the dark, controlled temperature and humidity.",
    light=False, temperature_C=(65.0, 2.0), temperature_controlled=True,
    rh_percent=(50.0, 10.0), rh_controlled=True, thermal_cycling=False,
    allowed_bias=("fixed_bias",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C",
                                          "relative_humidity_pct"),
    max_jv_interval_s=86400.0,
    extra_checklist=("bias_voltage_V", "bias_polarity", "chamber_model"),
))


# --------------------------------------------------------------------------
# Conformance
# --------------------------------------------------------------------------

@dataclass
class ConformanceResult:
    declared: str
    conformant: bool
    achieved: str | None
    failures: list[str]
    warnings: list[str]

    def as_dict(self) -> dict:
        return {
            "declared_protocol": self.declared,
            "conformant": self.conformant,
            "achieved_protocol": self.achieved,
            "failures": self.failures,
            "warnings": self.warnings,
        }


def get(code: str) -> ProtocolSpec:
    try:
        return REGISTRY[code.upper()]
    except KeyError:
        raise KeyError(
            f"Unknown protocol {code!r}. Known: {', '.join(sorted(REGISTRY))}"
        ) from None


def check_capability(code: str, available_channels: set[str], bias: str) -> ConformanceResult:
    """Pre-flight: can this rig, as configured, even claim this protocol?

    Called before a run starts so the operator finds out now rather than
    after six weeks of ageing.
    """
    spec = get(code)
    failures: list[str] = []
    warnings: list[str] = []

    missing = [c for c in spec.required_channels if c not in available_channels]
    if missing:
        failures.append(
            f"{spec.code} requires channels not available on this rig: "
            + ", ".join(sorted(missing))
        )

    if bias not in spec.allowed_bias:
        failures.append(
            f"{spec.code} permits bias {spec.allowed_bias}; run declares {bias!r}."
        )
    if spec.mppt_required and bias != "mppt":
        failures.append(f"{spec.code} makes MPPT mandatory; run declares {bias!r}.")

    if spec.rh_controlled and "relative_humidity_pct" not in available_channels:
        failures.append(f"{spec.code} requires controlled RH but no RH sensor is present.")
    if spec.thermal_cycling:
        warnings.append(
            "Thermal cycling protocol: pvvigil logs the cycle but does not drive "
            "the chamber. Ramp rate and dwell must be set on the chamber and "
            "declared in the run metadata."
        )

    ok = not failures
    return ConformanceResult(
        declared=spec.code, conformant=ok,
        achieved=spec.code if ok else None,
        failures=failures, warnings=warnings,
    )


def check_conditions(code: str, stats: dict) -> ConformanceResult:
    """Post-run: did the conditions actually recorded satisfy the declaration?

    `stats` carries observed means and excursions, e.g.
    {"temperature_device_C": {"mean": 64.8, "frac_out_of_band": 0.004}, ...}

    A run that drifts is not silently reported at its declared level; it is
    downgraded to the highest level its conditions actually support.
    """
    spec = get(code)
    failures: list[str] = []
    warnings: list[str] = []

    if spec.temperature_C and spec.temperature_controlled:
        setpoint, tol = spec.temperature_C
        obs = stats.get("temperature_device_C", {})
        mean = obs.get("mean")
        frac_out = obs.get("frac_out_of_band", 0.0)
        if mean is not None and abs(mean - setpoint) > tol:
            failures.append(
                f"Mean device temperature {mean:.1f} C is outside "
                f"{setpoint:.0f} +/- {tol:.0f} C."
            )
        if frac_out > 0.05:
            failures.append(
                f"Device temperature outside band for {frac_out:.1%} of the run "
                f"(threshold 5%)."
            )
        elif frac_out > 0.01:
            warnings.append(
                f"Device temperature outside band for {frac_out:.1%} of the run."
            )

    if spec.rh_percent and spec.rh_controlled:
        setpoint, tol = spec.rh_percent
        obs = stats.get("relative_humidity_pct", {})
        mean = obs.get("mean")
        if mean is not None and abs(mean - setpoint) > tol:
            failures.append(
                f"Mean relative humidity {mean:.1f}% is outside "
                f"{setpoint:.0f} +/- {tol:.0f}%."
            )

    jv_gap = stats.get("max_jv_interval_s")
    if jv_gap is not None and jv_gap > spec.max_jv_interval_s:
        failures.append(
            f"Longest gap between J-V characterisations was {jv_gap / 3600:.1f} h; "
            f"{spec.code} requires at most {spec.max_jv_interval_s / 3600:.1f} h."
        )

    achieved = spec.code if not failures else _downgrade(spec, stats)
    return ConformanceResult(
        declared=spec.code, conformant=not failures,
        achieved=achieved, failures=failures, warnings=warnings,
    )


def _downgrade(spec: ProtocolSpec, stats: dict) -> str | None:
    """Highest level in the same family whose conditions the run does satisfy."""
    for level in range(spec.level - 1, 0, -1):
        candidate = f"ISOS-{spec.family}-{level}"
        if candidate not in REGISTRY:
            continue
        if check_conditions(candidate, stats).conformant:
            return candidate
    return None


def checklist_fields(code: str) -> list[str]:
    """Reporting fields a publication using this protocol should carry.

    The common set below reflects the categories the consensus statement
    identifies as necessary for reproducibility; the per-protocol extras are
    added on top. Author-reviewed against the consensus statement before the
    v1.0.0 release.
    """
    common = [
        "device_architecture", "device_active_area_cm2", "n_subcells",
        "encapsulation", "substrate", "atmosphere",
        "initial_pce_pct", "initial_voc_V", "initial_jsc_mA_cm2", "initial_ff",
        "preconditioning", "jv_scan_rate_V_per_s", "jv_scan_directions",
        "jv_dwell_s", "hysteresis_index",
        "bias_condition", "temperature_measurement_location",
        "n_devices", "reporting_statistic",
        "t80_h", "ts80_h", "burn_in_h",
    ]
    return common + list(get(code).extra_checklist)
