"""Krok 3 – komplexní sken sítě, výstup JSON."""
from __future__ import annotations

import datetime as dt
import json
import uuid

from ..scanner.collectors import REGISTRY
from ..scanner.scope import Scope


def run(ctx) -> dict:
    if ctx.scan_file:  # použij existující sken (např. z jiného nástroje)
        return json.loads(ctx.scan_file.read_text(encoding="utf-8"))
    scope = Scope.load(ctx.scope_path)
    scope.validate()
    result = {
        "meta": {
            "scan_id": str(uuid.uuid4()),
            "started": dt.datetime.now(dt.timezone.utc).isoformat(),
            "targets": scope.targets,
            "exclude": scope.exclude,
            "profile": scope.nmap_profile,
            "authorization": {k: scope.authorization[k] for k in ("authorized_by", "date", "document_ref")},
        },
        "hosts": [],
        "collectors": {},
    }
    for c in REGISTRY:
        print(f"  · kolektor: {c.name}")
        c.run(scope, result)
    result["meta"]["finished"] = dt.datetime.now(dt.timezone.utc).isoformat()
    return result
