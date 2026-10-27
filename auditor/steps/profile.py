"""Krok 1 – profil společnosti (velikost, sektor, KII...)."""
from __future__ import annotations

from pathlib import Path

import requests
import yaml

from ..models import CompanyProfile


def size_class(employees, turnover, balance):
    """Definice MSP dle EU (doporučení 2003/361/ES). Chybějící údaje -> None."""
    if employees is None:
        return None
    t, b = turnover, balance
    if employees < 10 and ((t is not None and t <= 2e6) or (b is not None and b <= 2e6)):
        return "micro"
    if employees < 50 and ((t is not None and t <= 10e6) or (b is not None and b <= 10e6)):
        return "small"
    if employees < 250 and ((t is not None and t <= 50e6) or (b is not None and b <= 43e6)):
        return "medium"
    return "large"


def ares_lookup(ico: str) -> dict:
    """Best-effort dotaz do ARES (veřejné API). Nespoléhej na úplnost."""
    try:
        r = requests.get(f"https://ares.gov.cz/ekonomicke-subjekty-v-be/rest/ekonomicke-subjekty/{ico}", timeout=15)
        r.raise_for_status()
        d = r.json()
        return {"name": d.get("obchodniJmeno"), "nace": d.get("czNace"),
                "address": (d.get("sidlo") or {}).get("textovaAdresa")}
    except Exception:  # noqa: BLE001
        return {}


def run(ctx) -> dict:
    raw = yaml.safe_load(Path(ctx.company_path).read_text(encoding="utf-8"))
    profile = CompanyProfile(**raw)

    if ctx.enrich:
        if profile.ico:
            ares = ares_lookup(profile.ico)
            if ares.get("nace") and not profile.nace:
                profile.nace = str(ares["nace"])
                profile.sources.append("ARES")
        missing = [f for f in ("employees", "annual_turnover_eur", "sector", "is_kii_operator") if getattr(profile, f) is None]
        if missing:
            res = ctx.ai.run_skill(
                "company_research",
                {"name": profile.name, "ico": profile.ico, "country": profile.country, "missing_fields": missing},
                grounded=True,
            )
            for k, v in (res.get("fields") or {}).items():
                if k in missing and v is not None:
                    setattr(profile, k, v)
                    profile.unverified_fields.append(k)
            profile.sources += res.get("sources", [])

    profile.size_class = size_class(profile.employees, profile.annual_turnover_eur, profile.balance_sheet_eur)
    return profile.model_dump()
