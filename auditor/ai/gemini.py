"""Vrstva nad Gemini: skilly (markdown), schvalování odeslání (Y/N), ruční režim a cache odpovědí.

Režimy (ai_mode):
  ask    – před každým voláním ukáže, co se odešle, a zeptá se Y/N (výchozí)
  auto   – odesílá bez ptaní
  manual – nic neodesílá; prompt uloží do souboru/vypíše a čeká na tvoji odpověď ze souboru
Každý prompt se ukládá do <run>/prompts/, každá odpověď do <run>/responses/ (a znovu se použije).
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from google import genai
from google.genai import errors, types

from ..config import Settings
from .exceptions import AIDeclined

PRINT_LIMIT = 6000  # kratší prompty se v ručním režimu rovnou vypíšou do konzole


@dataclass
class Skill:
    name: str
    description: str
    model: str  # "pro" | "fast"
    body: str


def load_skill(skills_dir: Path, name: str) -> Skill:
    text = (skills_dir / f"{name}.md").read_text(encoding="utf-8")
    meta: dict[str, str] = {}
    body = text
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                meta[k.strip()] = v.strip()
        body = m.group(2)
    return Skill(meta.get("name", name), meta.get("description", ""), meta.get("model", "pro"), body.strip())


def extract_json(text: str):
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
        end = max(text.rfind("}"), text.rfind("]"))
        if not starts or end < 0:
            raise
        return json.loads(text[min(starts) : end + 1])


def _read(prompt: str) -> str:
    try:
        return input(prompt).strip().lower()
    except EOFError:  # neinteraktivní vstup = nic neodesílat
        raise AIDeclined("žádný interaktivní vstup")


def _clip(text: str) -> None:
    try:
        if sys.platform == "win32":
            subprocess.run(["clip"], input=b"\xff\xfe" + text.encode("utf-16le"), check=True)
        elif sys.platform == "darwin":
            subprocess.run(["pbcopy"], input=text.encode("utf-8"), check=True)
        else:
            subprocess.run(["xclip", "-selection", "clipboard"], input=text.encode("utf-8"), check=True)
        print("  ✓ zkopírováno do schránky (zkontroluj diakritiku po vložení)")
    except Exception as e:  # noqa: BLE001
        print(f"  ! kopírování selhalo ({e}); použij soubor s promptem")


class GeminiRunner:
    def __init__(self, settings: Settings, run_dir: Path, mode: str = "ask"):
        self.s = settings
        self.mode = mode
        self.prompts_dir = Path(run_dir) / "prompts"
        self.responses_dir = Path(run_dir) / "responses"
        self.prompts_dir.mkdir(parents=True, exist_ok=True)
        self.responses_dir.mkdir(parents=True, exist_ok=True)
        self._client = None

    @property
    def client(self):
        # vytváří se až při skutečném volání API -> ruční režim nepotřebuje klíč
        if self._client is None:
            self._client = genai.Client(http_options=types.HttpOptions(timeout=300_000))
        return self._client

    # ---------- veřejné rozhraní ----------
    def run_skill(self, skill_name: str, payload: dict, extra_context: str = "",
                  grounded: bool = False, retries: int = 2):
        skill = load_skill(self.s.skills_dir, skill_name)
        model = self.s.gemini_model_pro if skill.model == "pro" else self.s.gemini_model_fast
        contents = (
            (f"## KONTEXT (znalostní báze)\n{extra_context}\n\n" if extra_context else "")
            + "## VSTUP (JSON)\n"
            + json.dumps(payload, ensure_ascii=False)
        )
        prompt = (
            f"# INSTRUKCE (role a pravidla)\n\n{skill.body}\n\n---\n\n{contents}\n\n---\n\n"
            "# ÚKOL\nZpracuj VSTUP podle INSTRUKCÍ výše a odpověz POUZE validním JSON "
            "ve specifikovaném formátu (bez dalšího textu).\n"
        )
        key = f"{skill_name}_{hashlib.sha1(prompt.encode('utf-8')).hexdigest()[:8]}"
        prompt_file = self.prompts_dir / f"{key}.md"
        resp_file = self.responses_dir / f"{key}.json"

        # stejný vstup už byl zpracován -> použij uloženou odpověď (šetří kvótu i čas)
        if resp_file.exists():
            try:
                data = extract_json(resp_file.read_text(encoding="utf-8-sig"))
                print(f"  ↺ {skill_name}: použita uložená odpověď ({resp_file.name})")
                return data
            except Exception:  # noqa: BLE001
                pass

        prompt_file.write_text(prompt, encoding="utf-8")

        if self.mode == "ask":
            self._ask(skill_name, model, prompt, prompt_file)
        if self.mode == "manual":
            return self._manual(skill_name, prompt, prompt_file, resp_file)

        data = self._call_api(skill, model, contents, grounded, retries, skill_name)
        resp_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return data

    # ---------- schvalování ----------
    def _ask(self, skill_name, model, prompt, prompt_file):
        size = f"{len(prompt):,}".replace(",", " ")
        tokens = f"{round(len(prompt) / 3.5):,}".replace(",", " ")
        print(f"\n─── AI: {skill_name}  (model: {model})")
        print(f"    Do Google Gemini API by se odeslalo ~{size} znaků (~{tokens} tokenů).")
        print(f"    Plný prompt: {prompt_file}")
        while True:
            a = _read("    [Y] odeslat  [A] odeslat vše  [V] zobrazit  [M] ručně  [N] zastavit > ")
            if a == "y":
                return
            if a == "a":
                self.mode = "auto"
                return
            if a == "m":
                self.mode = "manual"
                return
            if a == "n":
                raise AIDeclined(skill_name)
            if a == "v":
                print("\n" + prompt + "\n")

    # ---------- ruční režim ----------
    def _manual(self, skill_name, prompt, prompt_file, resp_file):
        print(f"\n═══ RUČNÍ REŽIM: {skill_name}")
        print(f"  1) Prompt je v souboru: {prompt_file}")
        print("     Vlož ho celý do své AI (ChatGPT, Claude, Gemini, …).")
        print(f"  2) Odpověď AI (JSON; klidně i s ```json bloky) ulož do souboru:\n     {resp_file}")
        if len(prompt) <= PRINT_LIMIT:
            print("\n" + "─" * 30 + " PROMPT " + "─" * 30 + f"\n{prompt}\n" + "─" * 68)
        else:
            print(f"     (prompt má {len(prompt):,} znaků – pro výpis zde zadej P)".replace(",", " "))
        while True:
            a = _read("  [Enter] odpověď je uložena  [P] vypsat prompt  [C] zkopírovat  [N] zastavit > ")
            if a == "n":
                raise AIDeclined(skill_name)
            if a == "p":
                print("\n" + prompt + "\n")
                continue
            if a == "c":
                _clip(prompt)
                continue
            if not resp_file.exists():
                print(f"  ! Soubor {resp_file.name} zatím neexistuje.")
                continue
            try:
                data = extract_json(resp_file.read_text(encoding="utf-8-sig"))
            except Exception as e:  # noqa: BLE001
                print(f"  ! Odpověď není validní JSON ({e}). Oprav soubor a stiskni Enter.")
                continue
            print("  ✓ odpověď načtena")
            return data

    # ---------- volání API ----------
    def _generate(self, model, contents, cfg, attempts=5):
        """Volání Gemini s opakováním při dočasných chybách (429, 500, 503, 504)."""
        for i in range(attempts):
            try:
                return self.client.models.generate_content(model=model, contents=contents, config=cfg)
            except (errors.ServerError, errors.ClientError) as e:
                code = getattr(e, "code", None)
                if code not in (429, 500, 503, 504) or i == attempts - 1:
                    raise
                wait = 5 * 2**i
                print(f"  ! Gemini {code}, další pokus za {wait}s")
                time.sleep(wait)

    def _call_api(self, skill, model, contents, grounded, retries, skill_name):
        cfg = types.GenerateContentConfig(
            system_instruction=skill.body,
            temperature=0.2,
            # JSON mime nelze kombinovat s Google Search groundingem
            response_mime_type=None if grounded else "application/json",
            tools=[types.Tool(google_search=types.GoogleSearch())] if grounded else None,
        )
        last_err: Exception | None = None
        for _ in range(retries + 1):
            resp = self._generate(model, contents, cfg)
            try:
                return extract_json(resp.text or "")
            except Exception as e:  # noqa: BLE001
                last_err = e
                contents += "\n\nPředchozí odpověď nebyla validní JSON. Vrať POUZE validní JSON."
        raise RuntimeError(f"Skill {skill_name}: nevalidní JSON po {retries + 1} pokusech: {last_err}")