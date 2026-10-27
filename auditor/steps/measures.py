"""Krok 4 – návrh bezpečnostních opatření dle vybraných předpisů (skill) + gap analýza."""
from __future__ import annotations

from ..ai.digest import scan_summary
from ..ai.knowledge import load_knowledge
from ..models import Measure, validate_list

APPLIES = {"yes", "likely"}


def run(ctx) -> dict:
    laws = [l for l in ctx.state["legal"].get("applicable", []) if l.get("applies") in APPLIES]
    law_ids = [l["law_id"] for l in laws]
    knowledge = load_knowledge(ctx.settings.knowledge_dir, law_ids)
    res = ctx.ai.run_skill(
        "security_measures",
        {
            "company": ctx.state["profile"],
            "applicable_laws": laws,
            "assets": ctx.state["assets"]["assets"],
            "risks": ctx.state["risks"]["risks"],
            "scan_summary": scan_summary(ctx.state["scan"]),
            "knowledge_loaded": bool(knowledge),
        },
        extra_context=knowledge,
    )
    items = res.get("measures", [])
    for k, m in enumerate(items, 1):
        m["id"] = f"M{k:03d}"
    ok, errors = validate_list(items, Measure)
    return {"measures": ok, "validation_errors": errors, "knowledge_loaded": bool(knowledge)}
