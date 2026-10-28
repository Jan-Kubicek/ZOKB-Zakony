#!/usr/bin/env python3
"""run_all.py – jeden příkaz: profil -> sken -> předpisy -> aktiva -> rizika -> opatření -> TODO -> výsledný dokument.

    py run_all.py                  # celé od nuly (nový sken); před odesláním do Gemini se zeptá (Y/A/N)
    py run_all.py --reuse-scan     # bez nového skenu: použije scan.json z posledního běhu (rychlé, nepotřebuje admina)
    py run_all.py --yes            # bez ptaní odešle data do Gemini (= --ai-mode auto)
    py run_all.py --reuse-scan --yes --open     # nejrychlejší varianta + otevře výsledek v prohlížeči

Každé spuštění založí NOVÝ běh (output\\RRRRMMDD-HHMMSS), takže výsledky se nemíchají se starými.
Další přepínače se předají `py -m auditor run` (např. --profile, --company, --config, --enrich).
Sken na Windows: PowerShell spusť jako správce (jinak jde jen o neúplný TCP connect sken).
"""
from __future__ import annotations

import argparse
import datetime as dt
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def latest_with(output: Path, filename: str) -> Path | None:
    runs = [d for d in output.iterdir() if d.is_dir() and (d / filename).exists()] if output.exists() else []
    return max(runs, key=lambda d: d.name, default=None)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Spustí celou pipeline a sestaví výsledný dokument.",
                                 epilog="Nerozpoznané přepínače se předají `py -m auditor run`.")
    ap.add_argument("--reuse-scan", action="store_true", help="nespouštět nový sken, použít scan.json z posledního běhu")
    ap.add_argument("--yes", action="store_true", help="odesílat do Gemini bez ptaní (--ai-mode auto)")
    ap.add_argument("--open", action="store_true", help="na konci otevřít HTML dokument")
    ap.add_argument("--output-dir", default="output")
    a, extra = ap.parse_known_args()

    out = (HERE / a.output_dir)
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    cmd = [sys.executable, "-m", "auditor", "run", "--run-id", run_id, "--ai-mode", "auto" if a.yes else "ask"]
    if a.reuse_scan:
        prev = latest_with(out, "scan.json")
        if prev:
            print(f"● používám sken z běhu {prev.name}")
            cmd += ["--scan-file", str(prev / "scan.json")]
        else:
            print("! --reuse-scan: žádný dřívější scan.json, spouštím nový sken")
    cmd += extra

    print(f"═══ 1/2 pipeline (běh {run_id})")
    rc = subprocess.run(cmd, cwd=HERE).returncode
    if rc != 0:
        print(f"\n■ Pipeline skončila s chybou (kód {rc}) – dokument se nesestavuje.")
        return rc

    print("\n═══ 2/2 výsledný dokument")
    cmd2 = [sys.executable, str(HERE / "build_report.py"), "--output-dir", str(out), "--run", run_id]
    if a.open:
        cmd2.append("--open")
    return subprocess.run(cmd2, cwd=HERE).returncode


if __name__ == "__main__":
    sys.exit(main())
