"""Krok 6 – identifikace aktiv (hosty po dávkách + logická aktiva)."""
from __future__ import annotations

from ..ai.digest import host_digest
from ..models import Asset, validate_list


def run(ctx) -> dict:
    hosts = ctx.state["scan"].get("hosts", [])
    n = ctx.settings.host_chunk_size
    company = {k: ctx.state["profile"].get(k) for k in ("name", "sector", "subsector", "size_class")}
    assets: list[dict] = []
    for i in range(0, len(hosts), n):
        chunk = [host_digest(h) for h in hosts[i : i + n]]
        res = ctx.ai.run_skill("asset_identification", {"mode": "hosts", "company": company, "hosts": chunk})
        assets += res.get("assets", [])
    # logická aktiva (data, aplikace, procesy) odvozená z fyzických
    res = ctx.ai.run_skill(
        "asset_identification",
        {"mode": "logical", "company": ctx.state["profile"], "existing_assets": assets},
    )
    assets += res.get("assets", [])
    for k, a in enumerate(assets, 1):
        a["id"] = f"A{k:03d}"  # jednotné ID (Gemini v dávkách ID nekoordinuje)
    ok, errors = validate_list(assets, Asset)
    return {"assets": ok, "validation_errors": errors}
