import builtins

import pytest

from auditor.ai.exceptions import AIDeclined
from auditor.ai.gemini import GeminiRunner
from auditor.config import Settings


def make(tmp_path, mode):
    sk = tmp_path / "skills"
    sk.mkdir()
    (sk / "demo.md").write_text("---\nname: demo\nmodel: fast\n---\nVrať JSON.", encoding="utf-8")
    return GeminiRunner(Settings(skills_dir=sk), tmp_path / "run", mode)


def test_ask_no_declines_and_saves_prompt(tmp_path, monkeypatch):
    r = make(tmp_path, "ask")
    monkeypatch.setattr(builtins, "input", lambda *_: "n")
    with pytest.raises(AIDeclined):
        r.run_skill("demo", {"a": 1})
    assert list((tmp_path / "run" / "prompts").glob("demo_*.md"))


def test_manual_flow_and_cache(tmp_path, monkeypatch):
    r = make(tmp_path, "manual")

    def answer(*_):
        f = next((tmp_path / "run" / "prompts").glob("demo_*.md"))
        (tmp_path / "run" / "responses" / (f.stem + ".json")).write_text(
            '```json\n{"ok": true}\n```', encoding="utf-8")
        return ""

    monkeypatch.setattr(builtins, "input", answer)
    assert r.run_skill("demo", {"a": 1}) == {"ok": True}

    def no_ask(*_):
        raise AssertionError("nemělo se ptát – odpověď je v cache")

    monkeypatch.setattr(builtins, "input", no_ask)
    assert r.run_skill("demo", {"a": 1}) == {"ok": True}
