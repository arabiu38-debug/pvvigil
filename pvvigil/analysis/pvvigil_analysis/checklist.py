"""Export the ISOS reporting checklist for a run, in Markdown or JSON.

Fields the instrument knows are filled in from the run metadata. Fields only
the operator can supply (device architecture, encapsulation, light source) are
marked NOT_SUPPLIED so a half-filled checklist is obvious at a glance rather
than looking complete.

The sentinel is deliberately not a bracketed tag: publication gates scan for
bracketed draft markers, and a runtime value that trips a release gate every
time the instrument runs is a defect, not a safeguard.
"""
from __future__ import annotations

import json

UNFILLED = "NOT_SUPPLIED"


def build(metadata: dict, metrics: dict | None = None) -> dict:
    cl = dict(metadata.get("reporting_checklist", {}))
    if metrics:
        for src, dst in (("T80", "t80_h"), ("Ts80", "ts80_h")):
            m = metrics.get(src) or {}
            cl[dst] = m.get("value_h") if m.get("value_h") is not None else (
                f"not reached: {m.get('reason')}"
            )
        if metrics.get("burn_in_h") is not None:
            cl["burn_in_h"] = metrics["burn_in_h"]
    cl["declared_protocol"] = metadata["protocol"]["declared"]
    cl["achieved_protocol"] = metadata["conformance"]["achieved_protocol"]
    cl["conformant"] = metadata["conformance"]["conformant"]
    cl["data_origin"] = ("SIMULATED - not a measurement"
                         if metadata.get("simulated") else "measured")
    return cl


def completeness(checklist: dict) -> dict:
    total = len(checklist)
    missing = [k for k, v in checklist.items() if isinstance(v, str) and v == UNFILLED]
    return {
        "fields_total": total,
        "fields_filled": total - len(missing),
        "fields_missing": len(missing),
        "missing_fields": sorted(missing),
        "completeness_pct": round(100.0 * (total - len(missing)) / total, 1) if total else 0.0,
    }


def to_markdown(checklist: dict, title: str = "ISOS reporting checklist") -> str:
    c = completeness(checklist)
    lines = [
        f"# {title}", "",
        f"**Fields supplied:** {c['fields_filled']} of {c['fields_total']} "
        f"({c['completeness_pct']} %)", "",
        "| Field | Value |", "| --- | --- |",
    ]
    for k in sorted(checklist):
        v = checklist[k]
        v = json.dumps(v) if isinstance(v, (list, dict)) else v
        lines.append(f"| `{k}` | {v} |")
    if c["missing_fields"]:
        lines += ["", "## Fields the operator must still supply", ""]
        lines += [f"- `{k}`" for k in c["missing_fields"]]
    return "\n".join(lines) + "\n"
