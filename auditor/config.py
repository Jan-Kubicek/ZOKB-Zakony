from __future__ import annotations

import os
import sys
from pathlib import Path

import yaml
from pydantic import BaseModel


class Settings(BaseModel):
    gemini_model_pro: str = "gemini-3.1-pro-preview"
    gemini_model_fast: str = "gemini-flash-latest"
    host_chunk_size: int = 25
    skills_dir: Path = Path("skills")
    knowledge_dir: Path = Path("knowledge")
    rules_dir: Path = Path("rules")
    output_dir: Path = Path("output")


def load_settings(path: str | Path = "config.yaml") -> Settings:
    p = Path(path)
    data: dict = {}
    if p.exists():
        data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        unknown = [k for k in data if k not in Settings.model_fields]
        if unknown:
            print(f"! V {p} neznámé klíče (ignoruji): {', '.join(unknown)}", file=sys.stderr)
        src = str(p.resolve())
    else:
        src = f"NENALEZEN ({p.resolve()}) – používám výchozí hodnoty"

    # proměnné prostředí mají přednost (jednoduché přepsání bez editace souboru)
    for key, env in (("gemini_model_pro", "GEMINI_MODEL_PRO"), ("gemini_model_fast", "GEMINI_MODEL_FAST")):
        if os.environ.get(env):
            data[key] = os.environ[env]

    s = Settings(**{k: v for k, v in data.items() if k in Settings.model_fields})
    print(f"config: {src}\nmodely: pro={s.gemini_model_pro}, fast={s.gemini_model_fast}", file=sys.stderr)
    return s
