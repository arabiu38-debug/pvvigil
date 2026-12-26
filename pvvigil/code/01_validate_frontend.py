#!/usr/bin/env python3
"""01 -- Validate the per-channel SMU front end from the SPICE decks.

Runs ngspice on hardware/spice/channel_frontend.cir, then checks the three
claims the rest of the design rests on:

  C1  The amplifier holds the programmed voltage while SINKING the module
      photocurrent (quadrant IV). If this fails, the instrument cannot age a
      module at MPP at all.
  C2  The shunt burden voltage stays inside the instrumentation-amplifier
      input range across the whole sweep.
  C3  Large-signal settling is fast enough for the J-V dwell the firmware
      defaults to.
  C4  The hardware compliance limiter clamps above the +/-200 mA envelope
      and below a level that endangers the device.

Device current is measured across the 1 ohm current-sense shunt. It is not
inferred from the output-pair collector currents, which miss any current
that reaches the device through the drive path.

The previous outputs are deleted before ngspice runs, and the run fails if
they are not written again, so a stale result can never be re-reported.

Writes hardware/spice/frontend_validation.json. Idempotent.
"""
import json
import pathlib
import shutil
import subprocess

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPICE = ROOT / "hardware" / "spice"

# instrumentation-amp input range on the shunt (INA828 on a +/-2.5 V input span)
INA_INPUT_LIMIT_V = 2.5
SETTLE_BAND = 0.001  # 0.1 % settling band
FIRMWARE_DWELL_S = 0.050  # default J-V per-point dwell in the firmware
R_SHUNT_OHM = 1.0         # Rsh in the deck
OUTPUTS = ("out_dc.txt", "out_tran.txt")


def run_spice() -> None:
    # Check first: the outputs below are deleted before the run, and a
    # machine without ngspice must not lose the shipped copies.
    if shutil.which("ngspice") is None:
        raise RuntimeError(
            "ngspice is not on the PATH. Install it (e.g. apt install ngspice) "
            "to re-run the front-end validation; the shipped outputs are unchanged."
        )
    for name in OUTPUTS:
        (SPICE / name).unlink(missing_ok=True)
    proc = subprocess.run(
        ["ngspice", "-b", "channel_frontend.cir"],
        cwd=SPICE, check=True, capture_output=True, text=True,
    )
    missing = [n for n in OUTPUTS if not (SPICE / n).exists()]
    if missing:
        raise RuntimeError(
            "ngspice exited without writing " + ", ".join(missing)
            + ". Its output was:\n" + (proc.stdout + proc.stderr)[-2000:]
        )


def load_pairs(path: pathlib.Path, n_signals: int) -> dict:
    """ngspice wrdata writes (sweep, value) column pairs per signal."""
    arr = np.loadtxt(path)
    out = {"x": arr[:, 0]}
    for i in range(n_signals):
        out[i] = arr[:, 2 * i + 1]
    return out


def main() -> dict:
    run_spice()

    dc = load_pairs(SPICE / "out_dc.txt", 6)
    v_dut = dc[0]          # v(ndut_p, ndut_n)  device voltage, Kelvin
    i_pos = dc[1]          # current out of the positive rail (sourcing)
    i_neg = dc[2]          # current out of the negative rail (sinking)
    v_kelvin = dc[3]   # v(nsense_hi, nsense_lo) -- true Kelvin pair
    v_force = dc[4]    # v(nforce) -- what a 2-wire design would have measured
    v_shunt = dc[5]    # v(nlim, nforce) -- across the current-sense shunt

    # Sign convention: PV generating => current flows out of the device into
    # the force terminal => positive i_dut.
    i_dut = -v_shunt / R_SHUNT_OHM
    i_stage = i_neg - i_pos        # what the output pair alone carries
    p_dut = v_dut * i_dut

    gen = p_dut > 0
    mpp_idx = int(np.argmax(p_dut))
    voc_idx = int(np.argmin(np.abs(i_dut)))

    # C1: is the amplifier actually sinking while generating?
    sinking = bool(np.all(i_neg[gen] > 0))
    max_sink_mA = float(np.max(i_neg) * 1e3)

    # C2: shunt burden = I * Rsh, Rsh = 1 ohm on the high-current range
    burden_max_V = float(np.max(np.abs(v_shunt)))

    # Kelvin rejection: sense node vs true device voltage at MPP.
    # Lead drop is 0.25 ohm each side; a non-Kelvin design would read this off.
    kelvin_err_mV = float(abs(v_kelvin[mpp_idx] - v_dut[mpp_idx]) * 1e3)
    twowire_err_mV = float(abs(v_force[mpp_idx] - v_dut[mpp_idx]) * 1e3)

    tran = load_pairs(SPICE / "out_tran.txt", 2)
    t, v_t = tran["x"], tran[0]
    # settle after the pulse edge at t = 1 ms
    edge = np.searchsorted(t, 1e-3)
    final = float(np.mean(v_t[-50:]))
    band = SETTLE_BAND * abs(final)
    after = np.where(np.abs(v_t[edge:] - final) <= band)[0]
    settle_s = float(t[edge + after[0]] - 1e-3) if len(after) else float("nan")

    # C4: where does the hardware compliance limiter actually clamp? The
    # forward-bias excursion past Voc is where the device absorbs current.
    clamp_mA = float(np.max(-i_dut) * 1e3)
    ENVELOPE_mA = 200.0
    res = {
        "spice_dc_points": int(len(v_dut)),
        "voc_V": round(float(v_dut[voc_idx]), 4),
        "isc_mA": round(float(i_dut[int(np.argmin(np.abs(v_dut)))] * 1e3), 4),
        "mpp_V": round(float(v_dut[mpp_idx]), 4),
        "mpp_I_mA": round(float(i_dut[mpp_idx] * 1e3), 4),
        "mpp_P_mW": round(float(p_dut[mpp_idx] * 1e3), 4),
        "C1_amplifier_sinks_while_generating": sinking,
        "C1_max_sink_mA": round(max_sink_mA, 3),
        "C2_max_shunt_burden_V": round(burden_max_V, 4),
        "C2_within_ina_input_range": bool(burden_max_V < INA_INPUT_LIMIT_V),
        "C2_ina_input_limit_V": INA_INPUT_LIMIT_V,
        "kelvin_sense_error_at_mpp_mV": round(kelvin_err_mV, 4),
        "two_wire_error_at_mpp_mV": round(twowire_err_mV, 4),
        "kelvin_improvement_x": round(twowire_err_mV / max(kelvin_err_mV, 1e-9), 1),
        "C3_settling_to_0p1pct_s": settle_s,
        "C3_firmware_dwell_s": FIRMWARE_DWELL_S,
        "C3_dwell_margin_x": round(FIRMWARE_DWELL_S / settle_s, 1)
        if settle_s and settle_s == settle_s else None,
        "C3_dwell_sufficient": bool(settle_s < FIRMWARE_DWELL_S),
        "C4_hardware_clamp_mA": round(clamp_mA, 1),
        "C4_spec_envelope_mA": ENVELOPE_mA,
        "C4_clamp_above_envelope": bool(clamp_mA > ENVELOPE_mA),
        "C4_clamp_protects_dut": bool(clamp_mA < 400.0),
        "output_stage_max_mA": round(float(np.max(np.abs(i_stage)) * 1e3), 1),
        "current_measured_at": "the 1 ohm current-sense shunt",
        "error_amp_model": "1e5 gain, output limited to the -5/+18 V rails, 1 kohm output impedance",
        "MODEL_NOTE": "SIMULATED. Single-diode module model, not a measurement. "
                      "The clamp point depends on the modelled base drive.",
    }

    out = SPICE / "frontend_validation.json"
    out.write_text(json.dumps(res, indent=2))
    np.savetxt(
        SPICE / "jv_simulated.csv",
        np.column_stack([v_dut, i_dut * 1e3, p_dut * 1e3]),
        delimiter=",", header="V_V,I_mA,P_mW", comments="",
    )
    return res


if __name__ == "__main__":
    r = main()
    print(json.dumps(r, indent=2))
