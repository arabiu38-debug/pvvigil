#!/usr/bin/env python3
"""Generate the pvvigil bill of materials.

Prices are indicative unit prices at low volume and WILL be stale; they are
here to establish the order of magnitude of the build, not to be quoted.
Part selection, packages and absolute-maximum ratings at the 18 V rail were
reviewed by the author before the v1.0.0 release. Availability changes
constantly, so confirm stock at the distributor before ordering a board.

Writes hardware/bom/bom.csv and hardware/bom/bom_summary.json.
"""
from __future__ import annotations

import csv
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
BOM = ROOT / "hardware" / "bom"
N_CH = 8

# (ref, qty, part, manufacturer, description, unit_usd, per, notes)
PARTS = [
    # --- host ---
    ("A1", 1, "Raspberry Pi 5 4GB", "Raspberry Pi", "Host computer, runs the pvvigil firmware", 60.00, "board", ""),
    ("A2", 1, "SanDisk Extreme 64GB A2", "SanDisk", "microSD, endurance grade for long logging runs", 12.00, "board", ""),
    # --- conversion ---
    ("U1-U2", 2, "ADS131M08IPBSR", "Texas Instruments", "8-channel 24-bit simultaneous-sampling delta-sigma ADC, SPI", 12.50, "board",
     "16 ADC channels total: V and I per measurement channel"),
    ("U3-U4", 2, "AD5686RBRUZ", "Analog Devices", "Quad 16-bit DAC, 2.5 V internal reference, SPI", 14.80, "board",
     "8 DAC channels, one per measurement channel"),
    ("U5", 1, "REF5025AIDR", "Texas Instruments", "2.5 V precision voltage reference, 3 ppm/degC", 5.40, "board", ""),
    # --- per-channel analog front end ---
    ("U10", 1, "OPA192IDR", "Texas Instruments", "Precision zero-drift op-amp, error amplifier", 3.90, "channel", ""),
    ("Q1", 1, "BD139", "onsemi", "NPN output transistor, sourcing half of the class-AB pair", 0.45, "channel", ""),
    ("Q2", 1, "BD140", "onsemi", "PNP output transistor, sinking half of the class-AB pair", 0.45, "channel", ""),
    ("Q3", 1, "BC847B", "Nexperia", "NPN compliance limiter, source direction", 0.10, "channel", ""),
    ("Q4", 1, "BC857B", "Nexperia", "PNP compliance limiter, sink direction", 0.10, "channel", ""),
    ("U11", 1, "INA828IDR", "Texas Instruments", "Instrumentation amplifier, Kelvin voltage sense", 4.60, "channel", ""),
    ("U12", 1, "INA828IDR", "Texas Instruments", "Instrumentation amplifier, shunt current sense", 4.60, "channel", ""),
    ("U13", 1, "ADG1219BRJZ", "Analog Devices", "SPDT analog switch, shunt range selection", 2.10, "channel",
     "Check continuous-current rating and on-resistance against its place in the current path (hardware/DESIGN.md s9)"),
    ("R1", 1, "PCS2512 1R0 0.1%", "Vishay", "1 ohm precision shunt, high-current range", 3.20, "channel",
     "0.1 % tolerance, 15 ppm/degC; the dominant current-accuracy term"),
    ("R2", 1, "PCS2512 100R 0.1%", "Vishay", "100 ohm precision shunt, low-current range", 3.20, "channel", ""),
    ("R3", 1, "MRA05 6R2 1% 2W", "TE Connectivity", "6.2 ohm compliance-limit resistor, 2 W", 0.55, "channel",
     "UNDER REDESIGN: the corrected simulation clamps at 123 mA, inside the 200 mA "
     "envelope; resize with the base drive before ordering (hardware/DESIGN.md s9)"),
    ("R4-R9", 6, "0.1% thin film 0805", "Vishay", "Scaler and divider network, 0.1 %, 25 ppm/degC", 0.22, "channel", ""),
    ("J1", 1, "Phoenix 1803633", "Phoenix Contact", "4-pole terminal block: force high/low, sense high/low", 1.85, "channel",
     "Four poles per channel is what makes Kelvin sensing possible"),
    # --- environmental sensing ---
    ("U20-U21", 2, "MAX31865ATP+", "Analog Devices", "4-wire RTD-to-digital converter, SPI", 6.90, "board", ""),
    ("RT1-RT8", 8, "PT1000 class A adhesive", "Heraeus", "Device backsheet temperature sensor, one per channel", 8.50, "board",
     "Bonded to the backsheet; mounting location must be declared in the checklist"),
    ("U22", 1, "SHT45-AD1B-R2", "Sensirion", "Ambient temperature and humidity sensor, I2C, +/-1.0 % RH", 6.20, "board", ""),
    ("U23", 1, "DS3231SN", "Analog Devices", "Temperature-compensated RTC with battery backup", 6.50, "board",
     "Timestamps must survive power loss on a six-week run"),
    ("PD1", 1, "Reference PV cell, calibrated", "-", "Irradiance reference, spectrally matched to the DUT", 180.00, "board",
     "Calibration certificate number and interval must be recorded in "
     "data/raw/CALIBRATION_LOG.csv at calibration time"),
    # --- power ---
    ("PS1", 1, "MEAN WELL RS-50-24", "MEAN WELL", "24 V 50 W supply", 18.00, "board", ""),
    ("U30", 1, "LM317T + heatsink", "Texas Instruments", "18 V analog positive rail regulator", 2.40, "board", ""),
    ("U31", 1, "LT1054CN8", "Analog Devices", "Charge-pump inverter for the -5 V rail", 4.30, "board",
     "The negative rail is what allows reverse bias for ISOS-V. Rated 100 mA: too "
     "little for eight channels sinking ~33 mA each (hardware/DESIGN.md s9)"),
    ("U32", 1, "TPS7A4901DGNR", "Texas Instruments", "Low-noise LDO, analog supply", 3.10, "board", ""),
    # --- chamber and lamp interface ---
    ("K1", 1, "G5V-2-H1 relay module", "Omron", "Characterisation-lamp switching for dark-storage protocols", 6.80, "board",
     "Required for ISOS-D and ISOS-V: J-V under illumination, ageing in the dark"),
    ("J10", 1, "MAX3485 RS-485 header", "Analog Devices", "Chamber telemetry interface (Modbus RTU)", 3.60, "board", ""),
    # --- mechanical ---
    ("PCB1", 1, "4-layer PCB 160x100 mm", "-", "Main board, ENIG finish", 42.00, "board",
     "Layout not yet routed; scheduled for v1.1, see docs/NEXT_STEPS.md"),
    ("ENC1", 1, "Hammond 1455T1601", "Hammond", "Extruded aluminium enclosure", 28.00, "board", ""),
    ("MISC", 1, "Passives, connectors, hardware", "-", "Decoupling, bulk capacitance, standoffs, wiring", 45.00, "board", ""),
]


def main() -> dict:
    BOM.mkdir(parents=True, exist_ok=True)
    rows, board_total, channel_total = [], 0.0, 0.0

    for ref, qty, part, mfr, desc, unit, per, notes in PARTS:
        total_qty = qty * N_CH if per == "channel" else qty
        ext = unit * total_qty
        if per == "channel":
            channel_total += unit * qty
        else:
            board_total += ext
        rows.append({
            "ref": ref, "qty_per_unit": qty, "scope": per,
            "qty_total_8ch": total_qty, "part_number": part,
            "manufacturer": mfr, "description": desc,
            "unit_price_usd": f"{unit:.2f}", "extended_usd": f"{ext:.2f}",
            "notes": notes,
        })

    total = board_total + channel_total * N_CH
    with open(BOM / "bom.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    summary = {
        "channels": N_CH,
        "n_line_items": len(rows),
        "board_level_usd": round(board_total, 2),
        "per_channel_usd": round(channel_total, 2),
        "channel_subtotal_usd": round(channel_total * N_CH, 2),
        "total_usd": round(total, 2),
        "cost_per_channel_usd": round(total / N_CH, 2),
        "price_basis": "indicative low-volume unit prices, 2026; NOT quotes",
        "review_status": "Parts, packages and 18 V ratings author-reviewed "
                         "for v1.0.0; confirm distributor stock before ordering",
    }
    (BOM / "bom_summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    main()
