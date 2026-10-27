from __future__ import annotations

import datetime as dt
import shutil
import subprocess
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PROFILES = {
    "quick": ["-sS", "-F", "-sV", "-T4"],
    "standard": [
        "-sS", "-sV", "-O", "--top-ports", "1000", "-T3",
        "--script", "default and safe",
    ],
    # full: všech 65535 TCP, verze služeb, OS, bezpečné NSE skripty, top 50 UDP
    "full": [
        "-sS", "-sU", "-p", "T:-,U:53,67,69,123,137,138,161,500,514,1900,5353",
        "-sV", "--version-intensity", "7", "-O", "-T3",
        "--script", "default and safe",
    ],
}

# Lze přepsat proměnnou prostředí AUDITOR_NMAP_TIMEOUT (sekundy).
# Výchozí limit je 600 s; rozsáhlý profil může potřebovat více času.
import os
DEFAULT_NMAP_TIMEOUT = int(os.environ.get("AUDITOR_NMAP_TIMEOUT", "600"))


def _log(message: str) -> None:
    """Časově označená diagnostika; flush zajistí okamžitý výpis v terminálu."""
    now = dt.datetime.now().astimezone().strftime("%H:%M:%S")
    print(f"  [{now}] [nmap] {message}", flush=True)


def _run(args: list[str], *, stage: str = "příkaz", timeout: int | None = None) -> str:
    """Spustí Nmap, vypíše diagnostiku a při chybě vrátí užitečné informace."""
    cmd = ["nmap", *args]
    limit = DEFAULT_NMAP_TIMEOUT if timeout is None else timeout
    _log(f"START — {stage}")
    _log(f"Příkaz: {' '.join(cmd)}")
    _log(f"Časový limit: {limit} s")
    started = time.monotonic()

    try:
        p = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=limit,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        elapsed = time.monotonic() - started
        _log(f"TIMEOUT — {stage} překročil limit po {elapsed:.1f} s")
        partial = exc.stderr or exc.stdout or ""
        if isinstance(partial, bytes):
            partial = partial.decode("utf-8", errors="replace")
        if partial:
            _log(f"Částečný výstup: {str(partial)[-1200:]}")
        raise RuntimeError(
            f"Nmap překročil časový limit {limit} s během fáze '{stage}'. "
            "Zvaž kratší rozsah nebo rychlejší profil."
        ) from exc
    except OSError as exc:
        _log(f"CHYBA při spuštění Nmapu: {exc}")
        raise RuntimeError(f"Nmap se nepodařilo spustit: {exc}") from exc

    elapsed = time.monotonic() - started
    _log(f"KONEC — {stage}; návratový kód={p.returncode}; čas={elapsed:.1f} s")

    if p.stdout.strip():
        # Nmap může při úspěchu vracet XML; logujeme jen krátký konec výstupu,
        # abychom nezahltili terminál XML dokumentem.
        lines = p.stdout.strip().splitlines()
        _log(f"stdout: {len(lines)} řádků")
    if p.stderr.strip():
        _log(f"stderr: {p.stderr.strip()[-1200:]}")

    if p.returncode != 0:
        raise RuntimeError(
            f"Nmap selhal ve fázi '{stage}' (kód {p.returncode}): "
            f"{p.stderr.strip()[-1000:] or p.stdout.strip()[-1000:]}"
        )
    return p.stdout


def _ip(h: ET.Element) -> str | None:
    for a in h.findall("address"):
        if a.get("addrtype") in ("ipv4", "ipv6"):
            return a.get("addr")
    return None


def parse_host(h: ET.Element) -> dict:
    mac = next((a for a in h.findall("address") if a.get("addrtype") == "mac"), None)
    host = {
        "ip": _ip(h),
        "mac": mac.get("addr") if mac is not None else None,
        "vendor": mac.get("vendor") if mac is not None else None,
        "hostnames": [n.get("name") for n in h.findall("hostnames/hostname")],
        "os": [
            {"name": m.get("name"), "accuracy": int(m.get("accuracy", 0))}
            for m in h.findall("os/osmatch")
        ][:3],
        "ports": [],
        "host_scripts": {
            s.get("id"): (s.get("output") or "")[:2000]
            for s in h.findall("hostscript/script")
        },
    }
    for p in h.findall("ports/port"):
        st, sv = p.find("state"), p.find("service")
        if st is None or not st.get("state", "").startswith("open"):
            continue
        host["ports"].append({
            "port": int(p.get("portid")),
            "proto": p.get("protocol"),
            "state": st.get("state"),
            "service": sv.get("name") if sv is not None else None,
            "product": sv.get("product") if sv is not None else None,
            "version": sv.get("version") if sv is not None else None,
            "cpe": [c.text for c in sv.findall("cpe")] if sv is not None else [],
            "scripts": {
                s.get("id"): (s.get("output") or "")[:2000]
                for s in p.findall("script")
            },
        })
    return host


class NmapCollector:
    name = "nmap"

    def run(self, scope, result: dict) -> None:
        total_started = time.monotonic()
        _log("Kolektor spuštěn")

        nmap_path = shutil.which("nmap")
        if not nmap_path:
            raise RuntimeError(
                "Nmap není dostupný v PATH. Nainstaluj Nmap a ověř příkazem `nmap --version`."
            )
        _log(f"Nmap nalezen: {nmap_path}")
        _log(f"Profil: {scope.nmap_profile}")

        if scope.nmap_profile not in PROFILES:
            raise RuntimeError(
                f"Neznámý Nmap profil '{scope.nmap_profile}'. "
                f"Možnosti: {', '.join(PROFILES)}"
            )
        if not scope.targets:
            raise RuntimeError("Rozsah skenování (scope.targets) je prázdný.")

        _log(f"Cílové rozsahy: {', '.join(scope.targets)}")
        _log(f"Vyloučené rozsahy: {', '.join(scope.exclude) if scope.exclude else '(žádné)'}")
        _log(f"Časový limit na Nmap příkaz: {DEFAULT_NMAP_TIMEOUT} s")

        version_output = _run(["--version"], stage="zjištění verze", timeout=30)
        result["meta"]["nmap_version"] = version_output.splitlines()[0] if version_output.splitlines() else "unknown"
        _log(f"Verze: {result['meta']['nmap_version']}")

        excl = ["--exclude", ",".join(scope.exclude)] if scope.exclude else []

        # 1) Discovery – zjistíme živé hosty.
        _log("FÁZE 1/2 — zjišťuji dostupné hosty")
        discovery_args = [
            "-sn", "-PE", "-PP", "-PS22,80,443,445,3389",
            "-PA80,443", "-PU53", "-oX", "-", *excl, *scope.targets,
        ]
        disc_xml = _run(discovery_args, stage="discovery / hledání hostů")
        try:
            disc = ET.fromstring(disc_xml)
        except ET.ParseError as exc:
            _log(f"Chyba při parsování XML discovery: {exc}")
            _log(f"Začátek XML výstupu: {disc_xml[:500]!r}")
            raise RuntimeError(f"Nmap vrátil neplatné XML při hledání hostů: {exc}") from exc

        live = [
            ip for h in disc.findall("host")
            if (
                h.find("status") is not None
                and h.find("status").get("state") == "up"
            )
            and (ip := _ip(h))
        ]
        # Zachovej pořadí a odstraň případné duplicity.
        live = list(dict.fromkeys(live))
        result["meta"]["live_hosts"] = len(live)
        _log(f"Discovery dokončeno — nalezeno {len(live)} živých hostů")

        if not live:
            _log("Nebyly nalezeny žádné živé hosty; podrobný sken se přeskočí")
            result["hosts"] = []
            result["meta"]["nmap_finished"] = dt.datetime.now(dt.timezone.utc).isoformat()
            result["meta"]["nmap_elapsed_seconds"] = round(time.monotonic() - total_started, 2)
            return

        # 2) Podrobný sken jen živých hostů.
        _log(f"FÁZE 2/2 — skenuji porty a služby na {len(live)} hostech")
        _log(f"Použitý profil: {' '.join(PROFILES[scope.nmap_profile])}")
        temp_path: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "w", suffix=".txt", delete=False, encoding="utf-8"
            ) as f:
                f.write("\n".join(live))
                temp_path = f.name

            _log(f"Seznam hostů uložen do dočasného souboru ({len(live)} IP adres)")
            scan_xml = _run(
                [*PROFILES[scope.nmap_profile], "-oX", "-", "-iL", temp_path],
                stage=f"podrobný sken ({len(live)} hostů)",
            )
        finally:
            if temp_path:
                try:
                    Path(temp_path).unlink(missing_ok=True)
                    _log("Dočasný soubor se seznamem hostů odstraněn")
                except OSError as exc:
                    _log(f"Varování: dočasný soubor se nepodařilo odstranit: {exc}")

        try:
            root = ET.fromstring(scan_xml)
        except ET.ParseError as exc:
            _log(f"Chyba při parsování XML podrobného skenu: {exc}")
            _log(f"Začátek XML výstupu: {scan_xml[:500]!r}")
            raise RuntimeError(f"Nmap vrátil neplatné XML při podrobném skenu: {exc}") from exc

        result["hosts"] = [parse_host(h) for h in root.findall("host")]
        open_ports = sum(len(h.get("ports", [])) for h in result["hosts"])
        _log(f"Podrobný sken dokončen — hosté ve výsledku: {len(result['hosts'])}; otevřené porty: {open_ports}")

        result["meta"]["nmap_finished"] = dt.datetime.now(dt.timezone.utc).isoformat()
        result["meta"]["nmap_elapsed_seconds"] = round(time.monotonic() - total_started, 2)
        _log(f"CELKEM hotovo za {result['meta']['nmap_elapsed_seconds']} s")
