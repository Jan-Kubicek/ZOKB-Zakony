from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

from .config import load_settings
from .context import RunContext
from .pipeline import STEPS, run_pipeline


def latest_run(output_dir: Path) -> Path | None:
    """Nejnovější běh, který už má uložené výsledky kroků (ne prázdný pozůstatek po pádu)."""
    runs = [d for d in output_dir.iterdir() if d.is_dir() and (d / "profile.json").exists()] if output_dir.exists() else []
    return max(runs, key=lambda d: d.name, default=None)


def main() -> None:
    ap = argparse.ArgumentParser(prog="auditor")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="spustí pipeline (nebo její část)")
    r.add_argument("--company", default="company.yaml")
    r.add_argument("--scope", default="scope.yaml")
    r.add_argument("--config", default="config.yaml")
    r.add_argument("--run-id", help="znovupoužije existující běh (resume)")
    r.add_argument("--from", dest="start", choices=STEPS, help="začít od kroku")
    r.add_argument("--only", choices=STEPS, help="pouze jeden krok")
    r.add_argument("--enrich", action="store_true", help="doplnit profil přes ARES + Gemini (grounding)")
    r.add_argument("--scan-file", type=Path, help="použít hotový sken JSON místo spuštění nmapu")
    r.add_argument("--ai-mode", choices=["ask", "auto", "manual"], default="ask",
                   help="ask = před každým odesláním do AI se zeptá Y/N (výchozí); "
                        "auto = odesílá bez ptaní; manual = nic neodesílá, prompty si pošleš do AI sám")
    a = ap.parse_args()

    settings = load_settings(a.config)
    if a.run_id:
        run_id = a.run_id
    elif a.start or a.only:  # navazování: použij poslední běh s daty, ne nový prázdný adresář
        prev = latest_run(settings.output_dir)
        if prev is None:
            raise SystemExit("Není na co navázat: v output/ není žádný běh s profile.json. Spusť nejdřív celou pipeline bez --from/--only.")
        run_id = prev.name
        print(f"navazuji na poslední běh: {run_id}")
    else:
        run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = settings.output_dir / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    ctx = RunContext(settings, run_dir, Path(a.company), Path(a.scope), a.enrich, a.scan_file, a.ai_mode)
    run_pipeline(ctx, start=a.start, only=a.only)


if __name__ == "__main__":
    main()