"""Ochrana proti neautorizovanému skenování: sken se nespustí bez vyplněné autorizace."""
from __future__ import annotations

import ipaddress
from dataclasses import dataclass, field
from pathlib import Path

import yaml


class ScopeError(Exception):
    pass


@dataclass
class Scope:
    targets: list[str]
    authorization: dict
    exclude: list[str] = field(default_factory=list)
    allow_public: bool = False
    max_hosts: int = 1024
    nmap_profile: str = "full"
    auto_detect_local_network: bool = False

    @classmethod
    def load(cls, path: str | Path) -> "Scope":
        d = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return cls(
            targets=d.get("targets", []),
            authorization=d.get("authorization", {}),
            exclude=d.get("exclude", []),
            allow_public=d.get("allow_public", False),
            max_hosts=d.get("max_hosts", 1024),
            nmap_profile=d.get("nmap_profile", "full"),
            auto_detect_local_network=bool(d.get("auto_detect_local_network", False)),
        )

    def validate(self) -> None:
        a = self.authorization
        if not a.get("confirmed"):
            raise ScopeError("authorization.confirmed není true – sken odmítnut.")
        for k in ("authorized_by", "date", "document_ref"):
            if not a.get(k):
                raise ScopeError(f"authorization.{k} je prázdné – doplň údaje o souhlasu vlastníka sítě.")
        if self.auto_detect_local_network or self.targets == ["auto"]:
            try:
                import psutil
            except ImportError as e:
                raise ScopeError("Pro automatické zjištění lokální sítě nainstaluj psutil.") from e
            detected = []
            for iface, entries in psutil.net_if_addrs().items():
                for entry in entries:
                    if entry.family.name != "AF_INET" or not entry.address or not entry.netmask:
                        continue
                    try:
                        addr = ipaddress.ip_address(entry.address)
                        if addr.is_loopback or addr.is_link_local or not addr.is_private:
                            continue
                        net = ipaddress.ip_network(f"{entry.address}/{entry.netmask}", strict=False)
                        if net not in detected:
                            detected.append(net)
                    except ValueError:
                        continue
            if not detected:
                raise ScopeError("Nepodařilo se zjistit lokální privátní IPv4 síť; nastav targets ručně.")
            self.targets = [str(n) for n in detected]
        if self.nmap_profile not in {"quick", "standard", "full"}:
            raise ScopeError("nmap_profile musí být quick, standard nebo full.")
        total = 0
        for t in self.targets:
            net = ipaddress.ip_network(t, strict=False)
            if net.is_global and not self.allow_public:
                raise ScopeError(f"{t} je veřejný rozsah; nastav allow_public: true jen se souhlasem.")
            total += net.num_addresses
        if total > self.max_hosts:
            raise ScopeError(f"Rozsah ({total}) překračuje max_hosts ({self.max_hosts}).")
