"""Krok 5 – výsledný TODO seznam k dosažení minimální úrovně."""
from __future__ import annotations

from ..models import TodoItem, validate_list


def run(ctx) -> dict:
    gaps = [m for m in ctx.state["measures"]["measures"] if m["status"] != "met"]
    res = ctx.ai.run_skill(
        "todo_planner",
        {"company": ctx.state["profile"], "gaps": gaps, "risks": ctx.state["risks"]["risks"]},
    )
    items = res.get("todo", [])
    for k, t in enumerate(items, 1):
        t["id"] = f"T{k:03d}"
    ok, errors = validate_list(items, TodoItem)
    ok.sort(key=lambda t: (t["priority"], t["effort"]))
    return {"todo": ok, "validation_errors": errors}
