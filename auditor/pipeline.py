from __future__ import annotations

from . import report
from .ai.exceptions import AIDeclined
from .steps import assets, legal, measures, profile, risks, scan, todo

# Nejdřív vše lokální (profil, sken), pak teprve kroky s AI (každé odeslání se schvaluje).
# Aktiva a rizika se zjišťují PŘED opatřeními a TODO.
STEPS = ["profile", "scan", "legal", "assets", "risks", "measures", "todo"]
MODULES = {
    "profile": profile, "scan": scan, "legal": legal,
    "assets": assets, "risks": risks, "measures": measures, "todo": todo,
}


def run_pipeline(ctx, start: str | None = None, only: str | None = None) -> None:
    names = [only] if only else STEPS[STEPS.index(start):] if start else STEPS
    for n in STEPS:  # předchozí výsledky z disku (resume)
        if n not in names:
            ctx.load(n)
    first = STEPS.index(names[0])
    missing = [n for n in STEPS[:first] if n not in ctx.state]
    if missing:
        raise SystemExit(f"Chybí výsledky předchozích kroků ({', '.join(missing)}) v {ctx.run_dir}.\n"
                         f"  Zvol běh, který je má: py -m auditor run --run-id <RRRRMMDD-HHMMSS> --from {names[0]}")
    for n in names:
        print(f"▶ {n}")
        try:
            data = MODULES[n].run(ctx)
        except AIDeclined:
            print(f"\n■ Zastaveno před odesláním dat do AI (krok {n}). Hotové kroky jsou uloženy v {ctx.run_dir}.")
            print(f"  Pokračování: py -m auditor run --run-id {ctx.run_dir.name} --from {n}")
            print("  (přidej --ai-mode manual, pokud chceš prompty poslat do AI sám)")
            return
        ctx.save(n, data)
    if all(k in ctx.state for k in STEPS):
        report.write(ctx)
        print(f"✔ hotovo: {ctx.run_dir}/report.md")