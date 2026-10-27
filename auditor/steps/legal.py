"""Krok 2 – pod které předpisy společnost spadá."""
from __future__ import annotations

from pathlib import Path

import yaml

from ..ai.knowledge import load_knowledge


def run(ctx) -> dict:
    catalogue = yaml.safe_load((ctx.settings.rules_dir / "laws.yaml").read_text(encoding="utf-8"))
    knowledge = load_knowledge(ctx.settings.knowledge_dir, [l["id"] for l in catalogue])
    result = ctx.ai.run_skill(
        "legal_scope",
        {"company": ctx.state["profile"], "catalogue": catalogue},
        extra_context=knowledge,
    )
    result["disclaimer"] = "Předběžné posouzení generované AI – před použitím ověřit s právníkem / NÚKIB."
    return result
