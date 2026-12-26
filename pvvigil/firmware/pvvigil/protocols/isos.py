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

Taken from the consensus statement (Table 1): the families and levels, the
65 or 85 C setpoints, the ambient 23 +/- 4 C laboratory condition, 85 % RH for
ISOS-D-3 and ISOS-V-3, ~50 % RH for ISOS-L-3, the thermal-cycling ranges, and
which levels require MPP tracking.

pvvigil defaults, NOT taken from the consensus statement, which leaves them to
the experimenter: the +/-2 C and +/-10 % RH tolerance bands, the 1 % (warning)
and 5 % (failure) out-of-band thresholds, the maximum J-V intervals, and the
irradiance thresholds below. The statement says only that J-V periodicity
"depends on the characteristic degradation timescale of each given device".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

# pvvigil defaults (see module docstring). Named so they can be cited.
EXCURSION_WARN_FRACTION = 0.01   # out-of-band fraction that raises a warning
EXCURSION_FAIL_FRACTION = 0.05   # out-of-band fraction that fails the level
LIGHT_ON_W_M2 = 10.0             # a sample above this counts as illuminated
LIGHT_SOAK_MIN_W_M2 = 800.0      # minimum mean irradiance for ISOS-L; the
                                 # statement recommends 800-1000 W/m2
LC_LIT_FRACTION = (0.25, 0.75)   # ISOS-LC duty cycles are 1:1 or 1:2
DARK_MAX_LIT_FRACTION = 0.01     # dark protocols: at most 1 % of ageing
                                 # samples illuminated (J-V characterisation
                                 # is not an ageing sample)
CYCLE_ROOM_TEMP_MAX_C = 30.0     # "room temperature" end of an ISOS-T cycle
CYCLE_END_TOLERANCE_C = 2.0      # how close a cycle must get to each end
AMBIENT_C = (23.0, 4.0)          # laboratory ambient, from Table 1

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
    temperature_C: tuple[float, float] | None      # (default setpoint, tolerance)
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
    # setpoints the statement allows; the run declares one (default: first)
    allowed_setpoints_C: tuple[float, ...] = ()
    # laboratory-ambient levels (23 +/- 4 C), judged on ambient temperature
    ambient_C: tuple[float, float] | None = None
    # thermal cycling: (low end, high end); None for room temperature low end
    cycle_range_C: tuple[float | None, float] | None = None


COMMON_CHANNELS = ("timestamp_utc", "channel", "voltage_V", "current_A")

# Sophistication levels: 1 basic, 2 intermediate, 3 advanced.
REGISTRY: dict[str, ProtocolSpec] = {}


def _reg(spec: ProtocolSpec) -> None:
    REGISTRY[spec.code] = spec


# ---------------------------------------------------------------- ISOS-D ----
_reg(ProtocolSpec(
    code="ISOS-D-1", family="D", level=1,
    description="Dark storage, ambient laboratory conditions.",
    light=False, temperature_C=None, temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_ambient_C",),
    max_jv_interval_s=86400.0,
    notes="Ambient (23 +/- 4 C) laboratory air; RH recorded, not controlled.",

    ambient_C=AMBIENT_C,))
_reg(ProtocolSpec(
    code="ISOS-D-2", family="D", level=2,
    description="Dark storage at elevated temperature (oven).",
    light=False, temperature_C=(65.0, 2.0), temperature_controlled=True,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C"),
    max_jv_interval_s=86400.0,
    notes="65 C or 85 C setpoint; declare which in RunConfig.temperature_setpoint_C.",

    allowed_setpoints_C=(65.0, 85.0),))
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

    allowed_setpoints_C=(65.0, 85.0),))

# ---------------------------------------------------------------- ISOS-L ----
_reg(ProtocolSpec(
    code="ISOS-L-1", family="L", level=1,
    description="Light soaking at laboratory temperature.",
    light=True, temperature_C=None, temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc", "mpp_fixed", "mppt"), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C",
                                          "irradiance_W_m2"),
    max_jv_interval_s=86400.0,
    extra_checklist=("light_source", "spectral_match", "uv_content"),

    ambient_C=AMBIENT_C,))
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

    allowed_setpoints_C=(65.0, 85.0),))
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

    allowed_setpoints_C=(65.0, 85.0),))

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

    allowed_setpoints_C=(65.0, 85.0),
    cycle_range_C=(None, 65.0),))
_reg(ProtocolSpec(
    code="ISOS-T-2", family="T", level=2,
    description="Thermal cycling in an oven or climate chamber.",
    light=False, temperature_C=None, temperature_controlled=True,
    rh_percent=None, rh_controlled=False, thermal_cycling=True,
    allowed_bias=("oc",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C"),
    max_jv_interval_s=86400.0,
    extra_checklist=("cycle_count", "ramp_rate_C_per_min", "dwell_time_min"),

    allowed_setpoints_C=(65.0, 85.0),
    cycle_range_C=(None, 65.0),))
_reg(ProtocolSpec(
    code="ISOS-T-3", family="T", level=3,
    description="Thermal cycling -40 to +85 C in a climate chamber.",
    light=False, temperature_C=None, temperature_controlled=True,
    rh_percent=None, rh_controlled=False, thermal_cycling=True,
    allowed_bias=("oc",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C"),
    max_jv_interval_s=86400.0,
    notes="Cycling profile aligned with IEC 61215 practice. Table 1 also gives "
          "RH < 55 %, controlled only above 40 C; pvvigil does not yet judge "
          "that conditional humidity requirement.",
    extra_checklist=("cycle_count", "ramp_rate_C_per_min", "dwell_time_min",
                     "chamber_model"),

    cycle_range_C=(-40.0, 85.0),))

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
    light=True, temperature_C=None, temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("oc", "mpp_fixed", "mppt"), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C",
                                          "irradiance_W_m2"),
    max_jv_interval_s=86400.0,
    notes="Separates reversible from irreversible degradation.",
    extra_checklist=("light_period_h", "dark_period_h", "light_source"),

    ambient_C=AMBIENT_C,))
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

    allowed_setpoints_C=(65.0, 85.0),))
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

    allowed_setpoints_C=(65.0, 85.0),
    notes="Table 1 gives RH < 50 % while the text says RH is held at 50 %; "
          "pvvigil uses 50 +/- 10 % pending a ruling.",))

# ---------------------------------------------------------------- ISOS-V ----
_reg(ProtocolSpec(
    code="ISOS-V-1", family="V", level=1,
    description="Electrical bias in the dark at laboratory temperature.",
    light=False, temperature_C=None, temperature_controlled=False,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("fixed_bias",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C"),
    max_jv_interval_s=86400.0,
    notes="Isolates field-driven ion redistribution from photo-degradation.",
    extra_checklist=("bias_voltage_V", "bias_polarity"),

    ambient_C=AMBIENT_C,))
_reg(ProtocolSpec(
    code="ISOS-V-2", family="V", level=2,
    description="Electrical bias in the dark at elevated temperature.",
    light=False, temperature_C=(65.0, 2.0), temperature_controlled=True,
    rh_percent=None, rh_controlled=False, thermal_cycling=False,
    allowed_bias=("fixed_bias",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C"),
    max_jv_interval_s=86400.0,
    extra_checklist=("bias_voltage_V", "bias_polarity"),

    allowed_setpoints_C=(65.0, 85.0),))
_reg(ProtocolSpec(
    code="ISOS-V-3", family="V", level=3,
    description="Electrical bias in the dark, controlled temperature and humidity.",
    light=False, temperature_C=(65.0, 2.0), temperature_controlled=True,
    rh_percent=(85.0, 5.0), rh_controlled=True, thermal_cycling=False,
    allowed_bias=("fixed_bias",), mppt_required=False,
    required_channels=COMMON_CHANNELS + ("temperature_device_C", "temperature_ambient_C",
                                          "relative_humidity_pct"),
    max_jv_interval_s=86400.0,
    extra_checklist=("bias_voltage_V", "bias_polarity", "chamber_model"),

    allowed_setpoints_C=(65.0, 85.0),))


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


def resolve_setpoint(spec: ProtocolSpec, setpoint_C: float | None) -> float | None:
    """The temperature setpoint a run is judged against.

    Protocols at 65 or 85 C take the declared value; with no declaration the
    first (65 C) applies, as in v1.0.
    """
    if not spec.allowed_setpoints_C:
        return spec.temperature_C[0] if spec.temperature_C else None
    if setpoint_C is None:
        return spec.allowed_setpoints_C[0]
    return float(setpoint_C)


def check_capability(code: str, available_channels: set[str], bias: str,
                     setpoint_C: float | None = None) -> ConformanceResult:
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
    if setpoint_C is not None:
        if not spec.allowed_setpoints_C:
            failures.append(
                f"{spec.code} has no selectable temperature setpoint; "
                f"run declares {setpoint_C:g} C."
            )
        elif float(setpoint_C) not in spec.allowed_setpoints_C:
            failures.append(
                f"{spec.code} allows setpoints "
                + " or ".join(f"{t:g}" for t in spec.allowed_setpoints_C)
                + f" C; run declares {setpoint_C:g} C."
            )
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


def _excursion(name: str, frac_out: float, failures: list[str],
               warnings: list[str]) -> None:
    if frac_out > EXCURSION_FAIL_FRACTION:
        failures.append(
            f"{name} outside band for {frac_out:.1%} of the run "
            f"(threshold {EXCURSION_FAIL_FRACTION:.0%})."
        )
    elif frac_out > EXCURSION_WARN_FRACTION:
        warnings.append(f"{name} outside band for {frac_out:.1%} of the run.")


def check_conditions(code: str, stats: dict,
                     setpoint_C: float | None = None) -> ConformanceResult:
    """Post-run: did the conditions actually recorded satisfy the declaration?

    `stats` carries observed means and excursions, e.g.
    {"temperature_device_C": {"mean": 64.8, "frac_out_of_band": 0.004}, ...}

    A condition the protocol depends on but for which no data was recorded is
    a failure, not a pass: an absent humidity log cannot show that humidity
    was in band.

    A run that drifts is not silently reported at its declared level; it is
    downgraded to the highest level its conditions actually support.
    """
    spec = get(code)
    failures: list[str] = []
    warnings: list[str] = []
    setpoint = resolve_setpoint(spec, setpoint_C)

    # --- controlled device temperature ---
    if spec.temperature_C and spec.temperature_controlled:
        tol = spec.temperature_C[1]
        obs = stats.get("temperature_device_C")
        if not obs or obs.get("mean") is None:
            failures.append("No device-temperature data was recorded.")
        else:
            mean = obs["mean"]
            if abs(mean - setpoint) > tol:
                failures.append(
                    f"Mean device temperature {mean:.1f} C is outside "
                    f"{setpoint:.0f} +/- {tol:.0f} C."
                )
            frac = _frac_outside(obs, setpoint, tol)
            _excursion("Device temperature", frac, failures, warnings)

    # --- laboratory-ambient levels (23 +/- 4 C) ---
    if spec.ambient_C:
        sp, tol = spec.ambient_C
        amb = stats.get("temperature_ambient_C")
        if not amb or amb.get("mean") is None:
            failures.append("No ambient-temperature data was recorded.")
        elif abs(amb["mean"] - sp) > tol:
            failures.append(
                f"Mean ambient temperature {amb['mean']:.1f} C is outside the "
                f"laboratory ambient {sp:.0f} +/- {tol:.0f} C."
            )
        dev = stats.get("temperature_device_C")
        # In the dark the device sits at ambient; a device held far above it
        # is being heated, which is a different protocol.
        if not spec.light and dev and dev.get("mean") is not None \
                and abs(dev["mean"] - sp) > tol:
            failures.append(
                f"Mean device temperature {dev['mean']:.1f} C is outside the "
                f"laboratory ambient {sp:.0f} +/- {tol:.0f} C."
            )

    # --- controlled humidity ---
    if spec.rh_percent and spec.rh_controlled:
        rh_sp, tol = spec.rh_percent
        obs = stats.get("relative_humidity_pct")
        if not obs or obs.get("mean") is None:
            failures.append("No relative-humidity data was recorded.")
        else:
            mean = obs["mean"]
            if abs(mean - rh_sp) > tol:
                failures.append(
                    f"Mean relative humidity {mean:.1f}% is outside "
                    f"{rh_sp:.0f} +/- {tol:.0f}%."
                )
            frac = _frac_outside(obs, rh_sp, tol)
            _excursion("Relative humidity", frac, failures, warnings)

    # --- light ---
    irr = stats.get("irradiance_W_m2")
    if spec.light:
        if not irr or irr.get("mean") is None:
            failures.append(f"{spec.code} is an illuminated protocol but no "
                            "irradiance data was recorded.")
        elif spec.family == "L" and irr["mean"] < LIGHT_SOAK_MIN_W_M2:
            failures.append(
                f"Mean irradiance {irr['mean']:.0f} W/m2 is below the "
                f"{LIGHT_SOAK_MIN_W_M2:.0f} W/m2 light-soaking minimum."
            )
        elif spec.family == "LC":
            lit = irr.get("frac_lit")
            lo, hi = LC_LIT_FRACTION
            if lit is None or not lo <= lit <= hi:
                failures.append(
                    "Light/dark cycling needs the device lit for "
                    f"{lo:.0%}-{hi:.0%} of the run; recorded "
                    + ("no lit fraction." if lit is None else f"{lit:.0%}.")
                )
    elif irr and irr.get("frac_lit") is not None:
        if irr["frac_lit"] > DARK_MAX_LIT_FRACTION:
            failures.append(
                f"{spec.code} ages devices in the dark, but "
                f"{irr['frac_lit']:.1%} of ageing samples were illuminated."
            )
    elif not spec.light and spec.family != "T":
        warnings.append("No irradiance was logged, so darkness during ageing "
                        "could not be confirmed.")

    # --- thermal cycling ---
    if spec.cycle_range_C:
        low, high = spec.cycle_range_C
        if spec.allowed_setpoints_C:
            high = setpoint
        dev = stats.get("temperature_device_C")
        if not dev or dev.get("min") is None:
            failures.append("No device-temperature data was recorded, so the "
                            "thermal cycle cannot be confirmed.")
        else:
            low_lim = CYCLE_ROOM_TEMP_MAX_C if low is None else low + CYCLE_END_TOLERANCE_C
            if dev["min"] > low_lim or dev["max"] < high - CYCLE_END_TOLERANCE_C:
                lo_txt = "room temperature" if low is None else f"{low:.0f} C"
                failures.append(
                    f"Device temperature spanned {dev['min']:.1f} to "
                    f"{dev['max']:.1f} C; {spec.code} cycles between {lo_txt} "
                    f"and {high:.0f} C."
                )
            elif not dev.get("n_cycles"):
                failures.append("No complete thermal cycle was recorded.")

    # --- characterisation cadence ---
    jv_gap = stats.get("max_jv_interval_s")
    if jv_gap is None:
        failures.append("No J-V characterisation interval was recorded.")
    elif jv_gap > spec.max_jv_interval_s:
        failures.append(
            f"Longest gap between J-V characterisations was {jv_gap / 3600:.1f} h; "
            f"{spec.code} requires at most {spec.max_jv_interval_s / 3600:.1f} h."
        )

    achieved = spec.code if not failures else _downgrade(spec, stats, setpoint_C)
    return ConformanceResult(
        declared=spec.code, conformant=not failures,
        achieved=achieved, failures=failures, warnings=warnings,
    )


def _frac_outside(obs: dict, setpoint: float, tol: float) -> float:
    """Fraction of samples outside setpoint +/- tol.

    Prefers the raw-sample fraction the logger records against the setpoint
    it judged; falls back to `frac_out_of_band` for externally supplied
    statistics.
    """
    by_sp = obs.get("frac_out_of_band_by_setpoint") or {}
    key = f"{setpoint:g}+/-{tol:g}"
    if key in by_sp:
        return float(by_sp[key])
    return float(obs.get("frac_out_of_band", 0.0))


def _downgrade(spec: ProtocolSpec, stats: dict,
               setpoint_C: float | None = None) -> str | None:
    """Highest level in the same family whose conditions the run does satisfy."""
    for level in range(spec.level - 1, 0, -1):
        candidate = f"ISOS-{spec.family}-{level}"
        if candidate not in REGISTRY:
            continue
        cand = REGISTRY[candidate]
        sp = setpoint_C if setpoint_C in cand.allowed_setpoints_C else None
        if check_conditions(candidate, stats, sp).conformant:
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
