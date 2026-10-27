# cyberaudit-ai

Pipeline pro AI podporovaný audit souladu a bezpečnosti (ZoKB / NIS2 / GDPR …) s využitím Gemini „skillů“.

## Workflow

| # | Krok (`--only`) | Co dělá | Výstup |
|---|---|---|---|
| 1 | `profile` | Profil firmy: velikost, rozpočet, sektor, KII (ruční vstup + volitelně `--enrich` ARES/Gemini) | `profile.json` |
| 2 | `scan` | Komplexní sken sítě (nmap + kolektory), s ochranou rozsahu a autorizací | `scan.json` |
| 3 | `legal` | Skill `legal_scope` – pod které předpisy firma spadá | `legal.json` |
| 4 | `assets` | Skill `asset_identification` – identifikace aktiv | `assets.json` |
| 5 | `risks` | Skill `risk_assessment` – rizika (L×I) | `risks.json` |
| 6 | `measures` | Skill `security_measures` – minimální opatření dle předpisů + gap | `measures.json` |
| 7 | `todo` | Skill `todo_planner` – prioritizovaný seznam úkolů | `todo.json`, `report.md`, `report.json` |

Pořadí je oproti zadání upraveno: nejdřív se vše lokální (profil, sken), pak kroky s AI; aktiva a rizika se řeší **před** opatřeními a TODO, protože opatření
a úkoly mají vycházet z rizik. Pořadí se mění v `auditor/pipeline.py` (`STEPS`).

## Rychlý start

```bash
sudo apt install nmap
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
export GEMINI_API_KEY=...

cp config.example.yaml config.yaml
cp company.example.yaml company.yaml
cp scope.example.yaml scope.yaml        # vyplň autorizaci!

# plný běh (sken vyžaduje root kvůli -sS/-O/-sU)
sudo -E .venv/bin/python -m auditor run --enrich

# bez skenu (hotový JSON) / jen jeden krok / pokračování
python -m auditor run --scan-file scan.json
python -m auditor run --run-id 20261027-101500 --from risks
python -m auditor run --run-id 20261027-101500 --only todo
```

## Automatické zjištění lokální sítě

V `scope.yaml` lze nastavit `auto_detect_local_network: true` (vyžaduje `psutil`). Program zjistí privátní IPv4 podsítě aktivních síťových rozhraní. **Neznamená to automatické oprávnění skenovat**: před spuštěním musí být potvrzen písemný souhlas a je nutné zkontrolovat, že zjištěné rozsahy patří do schváleného rozsahu. Automatické zjištění nemusí zachytit VLAN, VPN, IPv6 ani zařízení za routerem.

## Výstupní dokumenty

`report.json` je kompletní konsolidovaný JSON se skenem, profilem, právním posouzením, aktivy, riziky, opatřeními, TODO a souhrnnými počty. `report.md` je čitelná zpráva se seznamem aktiv, top riziky, mezerami v opatřeních a prioritizovaným plánem. Původní dílčí JSON soubory zůstávají zachovány.

## Odesílání dat do AI (`--ai-mode`)
Nic se neodešle bez tvého vědomí. Každý prompt se uloží do `output/<run>/prompts/`, odpověď do `output/<run>/responses/`.

| Režim | Chování |
|---|---|
| `ask` (výchozí) | Před každým voláním ukáže velikost a cestu k promptu a zeptá se: `Y` odeslat, `A` odeslat vše, `V` zobrazit, `M` ručně, `N` zastavit |
| `auto` | Odesílá bez ptaní |
| `manual` | Nic neodesílá (nepotřebuje API klíč). Prompt se uloží/vypíše, vložíš ho do své AI, odpověď (JSON) uložíš do uvedeného souboru a stiskneš Enter. `P` vypíše prompt, `C` zkopíruje do schránky |

Stejný vstup se nikdy nezpracovává dvakrát – odpověď se vezme z `responses/` (šetří kvótu a umožňuje navázat po chybě).

## Bezpečnost a právo
- Sken se **nespustí**, dokud `scope.yaml` neobsahuje `authorization.confirmed: true`, kdo souhlas dal, datum a číslo dokumentu.
- Veřejné IP rozsahy vyžadují `allow_public: true`. Počet hostů limituje `max_hosts`.
- Skenuj jen sítě, ke kterým máš písemný souhlas. Profil `full` je hlučný – plánuj okno mimo provoz (OT/IoT mohou na sken reagovat nestabilně).
- Na Gemini se posílá **zhuštěný** sken (IP, služby, nálezy). Zvaž anonymizaci a smluvní podmínky API (data firem klientů).

## Jak snížit halucinace v právní části
Vlož znění předpisů do `knowledge/laws/` (viz `knowledge/README.md`) a doplň `rules/laws.yaml`. Bez znění skill označuje požadavky jako „ověřit“.
Výstupy jsou předběžné a nenahrazují právní posouzení ani audit.

## Struktura
```
auditor/
  cli.py, pipeline.py, context.py, models.py, report.py
  ai/        gemini.py (načítá skilly), digest.py (zhuštění skenu)
  scanner/   scope.py (autorizace), collectors/ (nmap, dns, …)
  steps/     profile, legal, scan, assets, risks, measures, todo
skills/      markdown „skilly“ pro Gemini (system instruction + výstupní JSON)
rules/       katalog předpisů
knowledge/   znění zákonů (zdroj pravdy)
```

## Další kroky (nápady)
- Další kolektory: SNMP, AD (read-only LDAP), TLS/DNS/SPF/DMARC, M365/Azure/AWS inventory, externí povrch (CT logy).
- JSON Schema pro `scan.json`, napojení na NVD/CVE feed pro zranitelnosti dle CPE.
- Evals pro skilly (testovací firmy + očekávané výstupy), `response_schema` místo ručního parsování.
- Export TODO do Jira/GitHub Issues, HTML/PDF report.
