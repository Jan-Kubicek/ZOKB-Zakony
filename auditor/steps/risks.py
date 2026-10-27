"""Krok 7 – rizika spojená s aktivy."""
from __future__ import annotations

from ..ai.digest import scan_summary
from ..models import Risk, validate_list


def run(ctx) -> dict:
    res = ctx.ai.run_skill(
        "risk_assessment",
        {
            "company": ctx.state["profile"],
            "assets": ctx.state["assets"]["assets"],
            "scan_summary": scan_summary(ctx.state["scan"]),
            "applicable_laws": ctx.state["legal"].get("applicable", []),
        },
    )
    risks = res.get("risks", [])
    for k, r in enumerate(risks, 1):
        r["id"] = f"R{k:03d}"
        r["score"] = int(r.get("likelihood", 0)) * int(r.get("impact", 0))
    ok, errors = validate_list(risks, Risk)
    ok.sort(key=lambda r: r["score"], reverse=True)
    return {"risks": ok, "validation_errors": errors}
