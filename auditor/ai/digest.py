"""Zhušťování scanu, aby se vešel do kontextu Gemini."""
from __future__ import annotations

from collections import Counter

RISKY_PORTS = {
    21: "ftp", 23: "telnet", 69: "tftp", 135: "msrpc", 139: "netbios", 445: "smb", 161: "snmp",
    1433: "mssql", 3306: "mysql", 3389: "rdp", 5432: "postgres", 5900: "vnc", 6379: "redis",
    9200: "elasticsearch", 27017: "mongodb",
}
INTERESTING_SCRIPTS = ("vuln", "smb-security", "smb2-security", "ssl-enum", "ssl-cert", "ssh2", "http-title", "http-server")


def host_digest(h: dict) -> dict:
    ports, flags, findings = [], [], []
    for p in h.get("ports", []):
        ports.append(f"{p['port']}/{p['proto']} {p.get('service') or ''} {p.get('product') or ''} {p.get('version') or ''}".strip())
        if p["port"] in RISKY_PORTS:
            flags.append(f"risky_port:{p['port']}({RISKY_PORTS[p['port']]})")
        for sid, out in (p.get("scripts") or {}).items():
            if any(k in sid for k in INTERESTING_SCRIPTS):
                findings.append(f"{p['port']}:{sid}: {out[:300]}")
    return {
        "ip": h["ip"],
        "hostnames": h.get("hostnames", []),
        "vendor": h.get("vendor"),
        "os": (h.get("os") or [{}])[0].get("name"),
        "ports": ports,
        "flags": flags,
        "findings": findings[:15],
    }


def scan_summary(scan: dict, max_flagged: int = 200) -> dict:
    hosts = scan.get("hosts", [])
    svc = Counter(p.get("service") or "unknown" for h in hosts for p in h.get("ports", []))
    flagged = [d for d in map(host_digest, hosts) if d["flags"] or d["findings"]]
    return {
        "host_count": len(hosts),
        "service_histogram": dict(svc.most_common(30)),
        "flagged_hosts": flagged[:max_flagged],
    }
