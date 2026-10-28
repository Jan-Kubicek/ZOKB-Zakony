#!/usr/bin/env python3
"""build_report.py – složí výsledný dokument z NEJNOVĚJŠÍHO běhu ve složce output/.

Spuštění (PowerShell, z kořene projektu):
    py build_report.py                       # nejnovější běh v .\\output
    py build_report.py --run 20261027-231341 # konkrétní běh
    py build_report.py --output-dir D:\\x\\output --open

Vstup:  output\\<RRRRMMDD-HHMMSS>\\ profile.json, legal.json, scan.json, assets.json (+ risks/measures/todo.json)
        a responses\\*.json (syrové odpovědi Gemini – použijí se, když hlavní soubor chybí).
Výstup: vysledny_dokument.md + vysledny_dokument.html (samostatné, v prohlížeči Ctrl+P -> PDF)
        1) Úvod (popis společnosti)  2) Identifikace aktiv  3) Identifikace rizik  4) Doporučení dle AI

Jen standardní knihovna Pythonu. Chybějící soubory nevadí – sekce se označí jako "zatím nevygenerováno".
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

RUN_RE = re.compile(r"^\d{8}-\d{6}$")
LAW_NAMES = {"zokb_2025": "Zákon o kybernetické bezpečnosti (ZoKB)", "nis2": "Směrnice NIS2",
             "gdpr": "GDPR", "pci_dss": "PCI DSS"}
PLACEHOLDERS = {"název tvé firmy", "nazev tve firmy", "your company", "12345678"}
APPLIES_CZ = {"yes": "ano", "likely": "pravděpodobně", "unlikely": "spíše ne", "no": "ne", "unknown": "nejasné"}
WARNINGS: list[str] = []


def warn(msg: str) -> None:
    WARNINGS.append(msg)
    print(f"  ! {msg}")


# ----------------------------------------------------------------- načítání
def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return None
    except (json.JSONDecodeError, OSError) as e:
        warn(f"{path.name}: nelze načíst ({e})")
        return None


def find_run(base: Path, name: str | None) -> Path:
    if not base.is_dir():
        sys.exit(f"Složka {base} neexistuje. Spusť skript z kořene projektu nebo použij --output-dir.")
    if name:
        d = base / name
        if not d.is_dir():
            sys.exit(f"Běh {d} neexistuje.")
        return d
    runs = sorted((d for d in base.iterdir() if d.is_dir() and RUN_RE.match(d.name)), reverse=True)
    for d in runs:  # nejnovější, který vůbec obsahuje nějaká data
        if any(d.glob("*.json")) or any((d / "responses").glob("*.json")):
            if d != runs[0]:
                warn(f"Nejnovější adresář {runs[0].name} je prázdný – použit {d.name}.")
            return d
    sys.exit(f"V {base} není žádný běh (adresář ve tvaru RRRRMMDD-HHMMSS) s daty.")


def as_list(data, *keys) -> list:
    """Soubor může být seznam, nebo objekt s klíčem (assets/risks/...)."""
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        for k in keys:
            if isinstance(data.get(k), list):
                return [x for x in data[k] if isinstance(x, dict)]
    return []


def load_responses(run: Path) -> list[tuple[Path, object]]:
    files = sorted((run / "responses").glob("*.json"), key=lambda p: p.stat().st_mtime)
    return [(p, d) for p in files if (d := read_json(p)) is not None]


def classify(data) -> str | None:
    """Druh odpovědi podle obsahu, ne podle názvu souboru."""
    if isinstance(data, dict):
        for kind, keys in (("assets", ("assets",)), ("risks", ("risks",)), ("measures", ("measures",)),
                           ("todo", ("todo", "todos", "tasks")), ("legal", ("applicable",))):
            if any(k in data for k in keys):
                return kind
    return None


def first(d: dict, *keys, default=""):
    for k in keys:
        v = d.get(k)
        if v not in (None, "", []):
            return v
    return default


def merge(items: list[dict], keyfn) -> list[dict]:
    seen: dict = {}
    for it in items:
        seen[keyfn(it)] = it  # pozdější odpověď přepíše dřívější
    return list(seen.values())


# ----------------------------------------------------------------- formátování
def cell(v) -> str:
    if v in (None, "", []):
        return "–"
    if isinstance(v, (list, tuple)):
        v = "; ".join(str(x) for x in v)
    if isinstance(v, dict):
        v = "; ".join(f"{k}: {x}" for k, x in v.items())
    return str(v).replace("|", "\\|").replace("\r", "").replace("\n", " ").strip()


def table(headers: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    out += ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]
    return out + [""]


def to_int(v, default=0) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def risk_level(score: int) -> str:
    return "Kritické" if score >= 15 else "Vysoké" if score >= 10 else "Střední" if score >= 5 else "Nízké"


def prio_key(p) -> int:
    m = re.search(r"\d", str(p))
    return int(m.group()) if m else 9


def law_label(law_id) -> str:
    return LAW_NAMES.get(str(law_id), str(law_id or "–"))


def size_class(p: dict) -> str:
    sc = {"micro": "mikropodnik", "small": "malý podnik", "medium": "střední podnik", "large": "velký podnik"}
    return sc.get(p.get("size_class"), p.get("size_class") or "–")


# ----------------------------------------------------------------- sekce
def sec_intro(profile: dict, legal: list[dict], scan: dict, run: Path) -> list[str]:
    L = ["## 1. Úvod – popis společnosti", ""]
    if not profile:
        return L + ["> Profil společnosti (profile.json) nebyl nalezen.", ""]
    name = str(profile.get("name", ""))
    if name.lower() in PLACEHOLDERS or str(profile.get("ico", "")) == "12345678":
        L += ["> **POZOR: profil obsahuje zástupné údaje** (název/IČO z `company.example.yaml`). Všechny výstupy "
              "(předpisy, aktiva, rizika) jsou proto jen ilustrativní. Vyplň `company.yaml` skutečnými údaji a spusť pipeline znovu.", ""]
    yn = lambda v: "ano" if v is True else "ne" if v is False else "nezjištěno"  # noqa: E731
    money = lambda v: f"{float(v):,.0f} EUR".replace(",", " ") if v not in (None, "") else "–"  # noqa: E731
    L += table(["Údaj", "Hodnota"], [
        ["Název", name], ["IČO", profile.get("ico")], ["Země", profile.get("country")],
        ["Odvětví / podsektor", " / ".join(x for x in (profile.get("sector"), profile.get("subsector")) if x)],
        ["NACE", profile.get("nace")], ["Velikost", f"{size_class(profile)} ({profile.get('employees', '–')} zaměstnanců)"],
        ["Roční obrat", money(profile.get("annual_turnover_eur"))], ["Bilanční suma", money(profile.get("balance_sheet_eur"))],
        ["Veřejná správa", yn(profile.get("is_public_admin"))], ["Služby pro stát", yn(profile.get("provides_services_to_state"))],
        ["Provozovatel kritické infrastruktury", yn(profile.get("is_kii_operator"))],
        ["Zpracovává osobní údaje", yn(profile.get("processes_personal_data"))],
        ["Přijímá platby kartou", yn(profile.get("accepts_card_payments"))]])
    if profile.get("notes"):
        L += [f"**Poznámky:** {profile['notes']}", ""]
    if profile.get("unverified_fields"):
        L += [f"**Neověřená pole profilu:** {cell(profile['unverified_fields'])}", ""]

    L += ["### Předpisy, které se na společnost vztahují", ""]
    if legal:
        L += table(["Předpis", "Vztahuje se", "Režim", "Jistota", "Zdůvodnění", "Otevřené otázky"],
                   [[law_label(x.get("law_id")), APPLIES_CZ.get(x.get("applies"), x.get("applies")), x.get("regime"),
                     x.get("confidence"), x.get("rationale"), x.get("open_questions")] for x in legal])
    else:
        L += ["_Posouzení předpisů (legal.json / legal_scope_*.json) zatím nebylo vygenerováno._", ""]

    hosts = scan.get("hosts", []) if isinstance(scan, dict) else []
    L += ["### Rozsah technického podkladu (sken sítě)", ""]
    if hosts:
        ports = sum(len(h.get("ports", [])) for h in hosts)
        targets = (scan.get("meta") or {}).get("targets")
        L += [f"Sken zachytil **{len(hosts)}** hostů a **{ports}** otevřených portů" + (f" (rozsah: {cell(targets)})." if targets else "."), ""]
        L += table(["IP", "Hostname", "OS", "Otevřené porty"], [
            [h.get("ip"), h.get("hostnames"), (h.get("os") or [{}])[0].get("name") if h.get("os") else None,
             ", ".join(f"{p.get('port')}/{p.get('proto', 'tcp')} {p.get('service') or ''}".strip() for p in h.get("ports", []))]
            for h in hosts])
    else:
        L += ["_scan.json neobsahuje žádné hosty._", ""]
    return L


def sec_assets(assets: list[dict]) -> list[str]:
    L = ["## 2. Identifikace aktiv", ""]
    if not assets:
        return L + ["_Aktiva zatím nebyla vygenerována (chybí assets.json i odpovědi asset_identification_*.json)._", ""]
    assets = sorted(assets, key=lambda a: -to_int(a.get("criticality")))
    crit = lambda a: to_int(a.get("criticality"))  # noqa: E731
    L += [f"Celkem **{len(assets)}** aktiv; kritičnost 1 (nízká) – 5 (nejvyšší). Seřazeno od nejdůležitějších.", ""]
    L += table(["Priorita", "ID", "Název", "Typ", "Hosty", "Kritičnost", "Data", "Funkce / význam", "Důkazy", "Jistota"], [
        [{5: "P1 kritická", 4: "P2 vysoká", 3: "P3 střední"}.get(crit(a), "P4 nízká"), a.get("id"), a.get("name"), a.get("type"),
         a.get("host_refs"), crit(a), a.get("data_classification"), a.get("business_function"), a.get("evidence"),
         a.get("confidence")] for a in assets])
    return L


def sec_risks(risks: list[dict], names: dict[str, str]) -> list[str]:
    L = ["## 3. Identifikace rizik", ""]
    if not risks:
        return L + ["_Rizika zatím nebyla vygenerována (chybí risks.json i odpověď risk_assessment_*.json). "
                    "Spusť `py -m auditor run --from risks`._", ""]
    rows = []
    for r in risks:
        score = to_int(r.get("score")) or to_int(r.get("likelihood")) * to_int(r.get("impact"))
        ids = first(r, "asset_ids", "assets", default=[])
        ids = [ids] if isinstance(ids, str) else ids
        rows.append((score, r, [f"{i} ({names[i]})" if i in names else i for i in ids]))
    rows.sort(key=lambda x: -x[0])
    counts = {lvl: sum(1 for s, _, _ in rows if risk_level(s) == lvl) for lvl in ("Kritické", "Vysoké", "Střední", "Nízké")}
    L += [f"Celkem **{len(rows)}** rizik – " + ", ".join(f"{k.lower()}: {v}" for k, v in counts.items())
          + ". Skóre = pravděpodobnost × dopad (1–25); ≥15 kritické, 10–14 vysoké, 5–9 střední, <5 nízké.", ""]
    L += table(["Úroveň", "Skóre", "ID", "Riziko", "Aktiva", "Hrozba", "Zranitelnost", "P", "D", "Stávající opatření"], [
        [risk_level(s), s, r.get("id"), first(r, "title", "name", "risk"), a, first(r, "threat", "description"),
         r.get("vulnerability"), r.get("likelihood"), r.get("impact"), first(r, "existing_controls", "controls")] for s, r, a in rows])
    return L


def sec_recommendations(measures: list[dict], todo: list[dict], legal: list[dict]) -> list[str]:
    L = ["## 4. Doporučení dle AI", ""]
    if not (measures or todo):
        L += ["_Opatření ani TODO zatím nebyla vygenerována (chybí measures/todo.json a odpovědi security_measures/todo_planner)._", ""]
    if todo:
        todo = sorted(todo, key=lambda t: prio_key(t.get("priority")))
        L += ["### 4.1 Akční plán (TODO)", "", "P1–P3 = nutné pro minimální splnění požadavků, P4 = doporučení nad rámec.", ""]
        L += table(["Priorita", "ID", "Úkol", "Popis", "Náročnost", "Vlastník", "Předpis", "Rizika", "Kritéria splnění"], [
            [t.get("priority"), t.get("id"), first(t, "title", "name"), t.get("description"), first(t, "effort", "effort_estimate"),
             first(t, "owner", "owner_role"), law_label(t.get("law_id")) if t.get("law_id") else None, t.get("risk_ids"),
             first(t, "acceptance_criteria", "acceptance")] for t in todo])
    if measures:
        L += ["### 4.2 Opatření a stav plnění požadavků", ""]
        L += table(["Předpis", "Požadavek", "Opatření", "Stav", "Mezera (gap)", "Aktiva / rizika"], [
            [law_label(m.get("law_id")) if m.get("law_id") else None, first(m, "requirement_ref", "requirement"),
             first(m, "title", "name", "description"), first(m, "status", "state"), first(m, "gap", "gap_description"),
             [*(m.get("asset_ids") or []), *(m.get("risk_ids") or [])]] for m in measures])
    open_q = [(law_label(x.get("law_id")), q) for x in legal for q in (x.get("open_questions") or [])]
    if open_q:
        L += ["### 4.3 Otevřené otázky k ověření", ""] + [f"- **{l}:** {q}" for l, q in open_q] + [""]
    return L


# ----------------------------------------------------------------- Markdown -> HTML (jen podmnožina, kterou generujeme)
def inline(s: str) -> str:
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    return re.sub(r"(?<![\w*])_(.+?)_(?![\w*])", r"<em>\1</em>", s)


def md_to_html(md: str, title: str) -> str:
    out, lines, i = [], md.splitlines(), 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("|"):
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append(lines[i]); i += 1
            split = lambda r: [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", r.strip())[1:-1]]  # noqa: E731
            head, body = split(block[0]), [split(r) for r in block[2:]]
            out.append("<div class='tw'><table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in head) + "</tr></thead><tbody>")
            out += ["<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in body]
            out.append("</tbody></table></div>")
            continue
        m = re.match(r"^(#{1,3}) (.*)", ln)
        if m:
            out.append(f"<h{len(m.group(1))}>{inline(m.group(2))}</h{len(m.group(1))}>")
        elif ln.startswith("> "):
            out.append(f"<blockquote>{inline(ln[2:])}</blockquote>")
        elif ln.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{inline(lines[i][2:])}</li>"); i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        elif ln.strip():
            out.append(f"<p>{inline(ln)}</p>")
        i += 1
    css = ("body{font:14px/1.5 'Segoe UI',Arial,sans-serif;max-width:1200px;margin:2rem auto;padding:0 1rem;color:#1b1f24}"
           "h1{border-bottom:3px solid #1f4e79;padding-bottom:.3rem}h2{margin-top:2.2rem;color:#1f4e79;border-bottom:1px solid #ccd}"
           "table{border-collapse:collapse;width:100%;font-size:12.5px}th{background:#1f4e79;color:#fff;text-align:left}"
           "th,td{border:1px solid #cdd;padding:4px 7px;vertical-align:top}tr:nth-child(even) td{background:#f4f7fb}"
           ".tw{overflow-x:auto;margin:.6rem 0}blockquote{background:#fff4e0;border-left:4px solid #e08a00;margin:1rem 0;padding:.6rem 1rem}"
           "code{background:#eef;padding:0 3px}@media print{body{max-width:none;margin:0}.tw{overflow:visible}}")
    return (f"<!doctype html><html lang='cs'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(title)}</title><style>{css}</style></head><body>\n" + "\n".join(out) + "\n</body></html>")


# ----------------------------------------------------------------- main
def build(run: Path) -> tuple[str, str]:
    profile = read_json(run / "profile.json") or {}
    scan = read_json(run / "scan.json") or {}
    resp = load_responses(run)
    by_kind: dict[str, list] = {}
    for p, d in resp:
        by_kind.setdefault(classify(d) or "other", []).append((p, d))
    used: list[str] = []

    def pick(file_name: str, kind: str, *keys) -> list[dict]:
        """Hlavní soubor z pipeline má přednost; jinak sloučíme syrové odpovědi z responses/."""
        main = as_list(read_json(run / file_name), *keys)
        if main:
            used.append(file_name)
            return main
        items = []
        for p, d in by_kind.get(kind, []):
            items += as_list(d, *keys)
            used.append(f"responses/{p.name}")
        return items

    assets = pick("assets.json", "assets", "assets")
    assets = merge(assets, lambda a: (a.get("name") or a.get("id") or json.dumps(a, sort_keys=True)).strip().lower())
    for n, a in enumerate(assets, 1):  # ID doplňuje až pipeline; v syrových odpovědích bývá prázdné
        a["id"] = a.get("id") or f"A-{n:03d}"
    legal = pick("legal.json", "legal", "applicable")
    if legal:
        legal = merge(legal, lambda x: x.get("law_id"))
    risks = pick("risks.json", "risks", "risks")
    measures = pick("measures.json", "measures", "measures")
    todo = pick("todo.json", "todo", "todo", "todos", "tasks")
    names = {a["id"]: a.get("name", "") for a in assets}

    title = f"Bezpečnostní audit – {profile.get('name', 'společnost')}"
    stamp = datetime.now().strftime("%d. %m. %Y %H:%M")
    md = [f"# {title}", "", f"_Vygenerováno {stamp} z běhu `{run.name}`. Výstup je předběžný, generovaný AI – před použitím ověř "
          "u právníka / bezpečnostního specialisty._", ""]
    md += sec_intro(profile, legal, scan, run) + sec_assets(assets) + sec_risks(risks, names) + sec_recommendations(measures, todo, legal)
    md += ["## Příloha – zdroje dat", "", *[f"- `{u}`" for u in dict.fromkeys(used)], ""]
    if WARNINGS:
        md += ["### Upozornění při sestavení", ""] + [f"- {w}" for w in WARNINGS] + [""]
    text = "\n".join(md)
    return text, md_to_html(text, title)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Sestaví výsledný dokument z nejnovějšího běhu v output/.")
    ap.add_argument("--output-dir", default="output", help="složka s běhy (výchozí: ./output)")
    ap.add_argument("--run", help="konkrétní běh, např. 20261027-231341 (výchozí: nejnovější)")
    ap.add_argument("--name", default="vysledny_dokument", help="název výstupních souborů bez přípony")
    ap.add_argument("--open", action="store_true", help="po dokončení otevřít HTML v prohlížeči")
    a = ap.parse_args()

    run = find_run(Path(a.output_dir), a.run)
    print(f"Běh: {run}")
    md, page = build(run)
    (run / f"{a.name}.md").write_text(md, encoding="utf-8")
    html_path = run / f"{a.name}.html"
    html_path.write_text(page, encoding="utf-8")
    print(f"Hotovo:\n  {run / (a.name + '.md')}\n  {html_path}")
    if a.open:
        try:
            os.startfile(html_path)  # type: ignore[attr-defined]  # Windows
        except AttributeError:
            import webbrowser
            webbrowser.open(html_path.as_uri())


if __name__ == "__main__":
    main()
