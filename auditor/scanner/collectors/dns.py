from __future__ import annotations

import socket


class DnsCollector:
    name = "dns"

    def run(self, scope, result: dict) -> None:
        resolved = 0
        for h in result.get("hosts", []):
            if h["hostnames"]:
                continue
            try:
                h["hostnames"] = [socket.gethostbyaddr(h["ip"])[0]]
                resolved += 1
            except OSError:
                pass
        result["collectors"]["dns"] = {"reverse_resolved": resolved}
