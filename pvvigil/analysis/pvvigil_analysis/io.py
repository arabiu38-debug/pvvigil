"""Loading pvvigil run outputs and reducing J-V sweeps to a performance series."""
from __future__ import annotations

import json
import pathlib

import numpy as np
import pandas as pd


def load_run(outdir, run_id: str) -> dict:
    d = pathlib.Path(outdir)
    meta = json.loads((d / f"{run_id}_metadata.json").read_text())
    ts = pd.read_csv(d / f"{run_id}_timeseries.csv")
    jv = pd.read_csv(d / f"{run_id}_jv.csv")
    return {"metadata": meta, "timeseries": ts, "jv": jv}


def jv_performance(jv: pd.DataFrame, direction: str = "reverse") -> pd.DataFrame:
    """Per channel, per sweep: Pmax, Voc, Isc, FF from the stored J-V points."""
    rows = []
    sub = jv[jv["direction"] == direction]
    for (ch, t), g in sub.groupby(["channel", "elapsed_h"]):
        g = g.sort_values("voltage_V")
        v = g["voltage_V"].to_numpy()
        i = g["current_A"].to_numpy()
        p = v * i
        k = int(np.argmax(p))
        isc = float(np.interp(0.0, v, i))
        voc = None
        for m in range(len(v) - 1):
            if i[m] > 0 >= i[m + 1]:
                f = i[m] / (i[m] - i[m + 1])
                voc = float(v[m] + f * (v[m + 1] - v[m]))
                break
        ff = (p[k] / (voc * isc)) if voc and isc and voc * isc > 0 else np.nan
        rows.append({
            "channel": int(ch), "elapsed_h": float(t), "direction": direction,
            "pmax_W": float(max(p[k], 0.0)), "voc_V": voc, "isc_A": isc,
            "fill_factor": ff,
        })
    return pd.DataFrame(rows).sort_values(["channel", "elapsed_h"])


def hysteresis_series(jv: pd.DataFrame) -> pd.DataFrame:
    f = jv_performance(jv, "forward").set_index(["channel", "elapsed_h"])["pmax_W"]
    r = jv_performance(jv, "reverse").set_index(["channel", "elapsed_h"])["pmax_W"]
    j = pd.concat([f.rename("forward"), r.rename("reverse")], axis=1).dropna()
    denom = j[["forward", "reverse"]].max(axis=1)
    j["hysteresis_index"] = (j["reverse"] - j["forward"]) / denom
    return j.reset_index()
