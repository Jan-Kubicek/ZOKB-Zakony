from __future__ import annotations

import json
from datetime import datetime, timezone


def write(ctx) -> None:
    """Vytvoří strojově čitelný souhrn i lidsky čitelný report."""
    s = ctx.state
    scan = s.get("scan", {})
    assets = s.get("assets", {}).get("assets", [])
    risks = s.get("risks", {}).get("risks", [])
    measures = s.get("measures", {}).get("measures", [])
    todo = s.get("todo", {}).get("todo", [])
    legal = s.get("legal", {})
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "company": s.get("profile", {}),
        "executive_summary": {
            "discovered_hosts": len(scan.get("hosts", [])),
            "identified_assets": len(assets),
            "risks_total": len(risks),
            "critical_risks": sum(1 for r in risks if r.get("score", 0) >= 15),
            "measures_not_confirmed_met": sum(1 for m in measures if m.get("status") != "met"),
            "todo_total": len(todo),
            "todo_by_priority": {p: sum(1 for t in todo if t.get("priority") == p) for p in ("P1", "P2", "P3", "P4")},
        },
        "network_scan": scan,
        "legal_applicability": legal,
        "assets": assets,
        "risks": risks,
        "security_measures": measures,
        "todo": todo,
        "quality_notes": [
            "Síťový sken zobrazuje pouze dosažitelné hosty a služby; neprokazuje absenci zranitelností.",
            "Stav organizačních opatření nelze potvrdit pouze síťovým skenem.",
            "Právní závěry a použitelnost předpisů musí být ověřeny proti aktuálnímu znění a konkrétním okolnostem organizace.",
        ],
        "disclaimer": legal.get("disclaimer", "Výstup AI je předběžný a nenahrazuje odborný audit ani právní posouzení."),
    }
    (ctx.run_dir / "report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    p = s.get("profile", {})
    L = [f"# Bezpečnostní a compliance audit – {p.get('name', 'organizace')}", "",
         f"**Vygenerováno:** {summary['generated_at']}  ",
         f"**Velikost:** {p.get('size_class') or 'neznámá'} · **Sektor:** {p.get('sector') or 'neznámý'} · **KII:** {p.get('is_kii_operator')}", "",
         "## 1. Shrnutí", "",
         f"- Nalezené síťové hosty: **{summary['executive_summary']['discovered_hosts']}**",
         f"- Identifikovaná aktiva: **{summary['executive_summary']['identified_assets']}**",
         f"- Rizika: **{len(risks)}** (skóre ≥ 15: {summary['executive_summary']['critical_risks']})",
         f"- Opatření, která nejsou potvrzena jako splněná: **{summary['executive_summary']['measures_not_confirmed_met']}**",
         f"- Úkoly k realizaci: **{len(todo)}**", "",
         "## 2. Předpisy a otevřené otázky", ""]
    for law in legal.get("applicable", []):
        L.append(f"- **{law.get('law_id', 'předpis')}** – {law.get('applies', 'unknown')} ({law.get('regime') or 'režim neurčen'}): {law.get('rationale', '')}")
        for q in law.get("open_questions", []): L.append(f"  - K ověření: {q}")
    L += ["", "## 3. Aktiva a priorita", "", "| ID | Aktivum | Typ | Kritičnost (1–5) | Jistota | Důkazy |", "|---|---|---|---:|---|---|"]
    for a in sorted(assets, key=lambda x: x.get("criticality", 0), reverse=True):
        L.append(f"| {a.get('id')} | {a.get('name')} | {a.get('type')} | {a.get('criticality')} | {a.get('confidence')} | {'; '.join(a.get('evidence', []))} |")
    L += ["", "## 4. Nejvýznamnější rizika", "", "| ID | Skóre | Hrozba | Zranitelnost | Aktiva | Stav důkazů |", "|---|---:|---|---|---|---|"]
    for r in sorted(risks, key=lambda x: x.get("score", 0), reverse=True):
        L.append(f"| {r.get('id')} | {r.get('score')} | {r.get('threat')} | {r.get('vulnerability')} | {', '.join(r.get('asset_ids', []))} | {'; '.join(r.get('evidence', [])) or 'neověřeno'} |")
    L += ["", "## 5. Mezery v opatřeních", "", "| ID | Stav | Opatření | Požadavek |", "|---|---|---|---|"]
    for m in measures:
        if m.get("status") != "met": L.append(f"| {m.get('id')} | {m.get('status')} | {m.get('title')} | {m.get('requirement_ref', 'ověřit')} |")
    L += ["", "## 6. TODO – plán nápravy", ""]
    for t in sorted(todo, key=lambda x: (x.get("priority", "P4"), x.get("title", ""))):
        L.append(f"- [ ] **{t.get('priority')}/{t.get('effort')} – {t.get('title')}**")
        L.append(f"  - Odpovědnost: {t.get('owner_role') or 'neurčeno'}; vazba na rizika: {', '.join(t.get('risk_ids', [])) or 'neuvedeno'}; opatření: {', '.join(t.get('measure_ids', [])) or 'neuvedeno'}")
        if t.get("description"): L.append(f"  - {t['description']}")
        for c in t.get("acceptance_criteria", []): L.append(f"  - Kritérium dokončení: {c}")
    L += ["", "## 7. Omezení a interpretace", "",
          "- Síťový sken není plnohodnotný penetrační test ani sken všech koncových zařízení; firewall, segmentace, oprávnění a nedostupná zařízení mohou výsledky ovlivnit.",
          "- Otevřený port sám o sobě neprokazuje zranitelnost. Zjištění bez přímého důkazu jsou označena jako neověřená.",
          "- Síťový sken nemůže sám potvrdit MFA, zálohování, školení, smlouvy, procesy incidentů ani jiné organizační požadavky.",
          "- Předpisy a jejich aktuální znění ověřte v oficiálních zdrojích; tento dokument není právním stanoviskem.", "",
          f"> {summary['disclaimer']}", "", "**Strojově čitelný úplný výstup:** `report.json`"]
    (ctx.run_dir / "report.md").write_text("\n".join(L), encoding="utf-8")
