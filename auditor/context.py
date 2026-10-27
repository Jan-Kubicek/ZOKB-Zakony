from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import Settings


@dataclass
class RunContext:
    settings: Settings
    run_dir: Path
    company_path: Path
    scope_path: Path
    enrich: bool = False
    scan_file: Path | None = None
    ai_mode: str = "ask"
    state: dict[str, Any] = field(default_factory=dict)
    _ai: Any = None

    @property
    def ai(self):
        # lazy, aby šel spustit i samotný sken bez API klíče
        if self._ai is None:
            from .ai.gemini import GeminiRunner

            self._ai = GeminiRunner(self.settings, self.run_dir, self.ai_mode)
        return self._ai

    def save(self, name: str, data: Any) -> None:
        self.state[name] = data
        (self.run_dir / f"{name}.json").write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def load(self, name: str) -> Any:
        p = self.run_dir / f"{name}.json"
        if p.exists():
            self.state[name] = json.loads(p.read_text(encoding="utf-8"))
        return self.state.get(name)
