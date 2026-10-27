from __future__ import annotations

from pathlib import Path


def load_knowledge(knowledge_dir: Path, law_ids: list[str], max_chars: int = 400_000) -> str:
    """Spojí texty předpisů z knowledge/laws/ (soubory začínající law_id)."""
    parts: list[str] = []
    for f in sorted((knowledge_dir / "laws").glob("*")):
        if f.suffix in {".md", ".txt"} and any(f.stem.startswith(i) for i in law_ids):
            parts.append(f"### {f.stem}\n{f.read_text(encoding='utf-8')}")
    return "\n\n".join(parts)[:max_chars]
