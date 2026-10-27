"""Registr kolektorů. Nový kolektor = třída s .name a .run(scope, result) a přidání do REGISTRY.

Nápady na rozšíření: SNMP, SMB/AD (read-only LDAP), TLS/cert audit, DNS/SPF/DMARC,
cloud inventory (M365/Azure/AWS read-only), Wi-Fi, OT (pasivně), Shodan/CT logy pro externí povrch.
"""
from __future__ import annotations

from .dns import DnsCollector
from .nmap import NmapCollector

REGISTRY = [NmapCollector(), DnsCollector()]
