# LLM-Model Proxy & Cost-Quality Router

Der **LLM-Model Proxy** ist das wirtschaftliche und qualitative Kontrollzentrum der Software Factory. 
Er sorgt dafür, dass jede Aufgabe an das **kostenoptimalste Modell** verteilt wird, das die geforderte Qualität zuverlässig liefert. 
Über ein kontinuierliches Feedback-Logging (Quality & Cost Flywheel) bewertet das System Modelle nach realen Erfolgsraten.

---

## 🎯 Die Modell-Tiers (Aufgabenverteilung)

Drei Cloud-Tiers (1–3) plus die optionale lokale Stufe **Tier L**. Die Tabelle ist von teuer nach günstig sortiert; beim Routing
wird von unten nach oben eskaliert (Tier L → 3 → 2 → 1). Lokal betriebene Modelle gehören immer zu Tier L, nie zu Tier 3.

| Tier | Modell-Beispiele | Kosten / 1M Tokens (Richtwert) | Ideale Aufgaben |
| :--- | :--- | :--- | :--- |
| **Tier 1: Heavyweight** *(High Reasoning)* | Claude 3.5 Sonnet, GPT-4o, Gemini 1.5 Pro | \$3.00 – \$15.00 | • Epic-Zerlegung & Architektur<br>• Komplexe Refactorings über viele Dateien<br>• Eskalations-Stufe bei hartnäckigen QA-Fails |
| **Tier 2: Workhorse** *(Mid / Efficient Code)* | GPT-4o-mini, Gemini 1.5 Flash, Claude 3.5 Haiku | \$0.15 – \$1.00 | • Standard User-Story Implementierung<br>• Test-Suite Generierung (SDET)<br>• Review-Feedback Auswertung |
| **Tier 3: Utility / Fast** *(Low-Cost, Cloud)* | DeepSeek Coder, Llama 3 8B (gehostet), Gemini Flash-Lite | \$0.05 – \$0.10 | • Regex-Fixes & Syntax-Korrekturen<br>• Git Commit Messages & PR-Formatierung<br>• Diktat-/Voice-Bereinigung im Interview |
| **Tier L: Local** *(optional, kostenfrei)* | Ollama, z. B. `qwen3-coder:30b` | \$0 (lokal) | • Siehe Abschnitt „Tier L (Local)“<br>• Nur risikoarme, leicht prüfbare Aufgaben |

---

## 🏠 Tier L (Local) – optionale, kostenfreie Stufe

Tier L ist ein lokal betriebenes Modell (Referenz: Ollama auf `127.0.0.1:11434`, Modell `qwen3-coder:30b`; Richtwerte aus
einem eigenen lokalen Benchmark, der nicht Teil dieses Repos ist: Ø ~24 s, max. ~61 s je Aufgabe, ~20 GB; Qualitätsbewertung noch offen). **Arbeitshypothese:** mit `qwen3-coder:30b` einfach starten, Erfahrungen über das Logging (`local_latency_ms`, `escalated_from_local`) sammeln und das Modell bei Bedarf austauschen. Es ist **optional** und ändert die
Architektur nicht: Ohne Tier L gilt das Routing oben unverändert. Konfiguration: [`templates/routing-local.example.yaml`](templates/routing-local.example.yaml).

### Eignung
Aufgaben mit **geringem Risiko** und **leicht prüfbarem Ergebnis**:
* Commit-Message-Entwurf (Prüfung: Conventional-Commits-Format)
* Zusammenfassung von Log- und Testausgaben
* Formatierung von Specs und PR-Texten
* Boilerplate und Testgerüste (Prüfung: Tests/Lint laufen)
* Kontext-Verdichtung für den Scrum Master (Ergebnis wird gegen das Quell-Material gegengelesen)

### Ausschluss (harte Regel)
Tier L trifft **nie** ein Qualitäts- oder Sicherheitsurteil. Ausgeschlossen sind:
* QA-Gatekeeper-Verdikt (`VERIFIED` / `QA_FAILED`)
* Secret-Prüfung und Duplikat-Prüfung
* Red/Green-Zertifizierung
* Security-Review (jedes Ergebnis eines lokalen Modells wäre allenfalls ein Hinweis, keine Prüfung)

Diese Prüfungen bleiben deterministisch (Tests, Tools, Linter) oder laufen auf höheren Tiers; verbindlich entscheidet der Mensch.

### Eskalation
```text
[ Aufgabe, Tier L zugeordnet ] ──▶ [ lokaler Versuch (max. 1) ] ──▶ [ Prüfung: Schema / Tests / Lint ]
                                                                     ├── [OK]   ──▶ fertig
                                                                     └── [FAIL oder offensichtliches Scheitern]
                                                                              (Timeout, leere/abgeschnittene Antwort)
                                                                              ▼ automatisch
                                                                      Tier 3 (oder Tier 2)
```
* **Maximal ein lokaler Versuch pro Aufgabe**, kein Retry-Loop auf Tier L.
* Die Eskalation wird geloggt (`escalated_from_local: true`); danach gelten die normalen Regeln für Tier 3 / 2.
* Ist der lokale Endpoint nicht erreichbar, wird die Aufgabe ohne Versuch wie ohne Tier L geroutet.
* Endpoint nur `localhost`; vertraulicher Code verlässt den Rechner nicht.
* Die Ollama-API hat keine Authentifizierung. Der Dienst muss daher selbst nur auf `127.0.0.1` lauschen
  (Standard; `OLLAMA_HOST` nicht auf `0.0.0.0` oder eine Netzwerk-Adresse setzen), sonst ist das Modell im Netz erreichbar.

### Zusätzliche Logfelder (optional, abwärtskompatibel)
`tier` darf `"L"` sein; `runtime` (`local`/`cloud`), `local_latency_ms`, `escalated_from_local`, `estimated_tokens_saved`.
Siehe `templates/model-eval-schema.json`. Bestehende Pflichtfelder sind unverändert.

---

## 🔄 Dynamic Escalation Routing & Retry Budget

Statt standardmäßig das teuerste Modell zu nutzen, startet der Proxy immer mit dem **günstigsten qualifizierten Modell** und eskaliert
entlang einer festen Leiter. Wiederholungen sind dabei **endlich**: Modellwahl und Retry-Budget stehen gemeinsam in
[`templates/retry-budget.example.json`](templates/retry-budget.example.json), Referenzlogik und Prüfung in [`retry_budget.py`](retry_budget.py).

```text
 [ Task vom Scrum Master ] ──▶ Leiter des Aufgabentyps, z. B. CODE_GEN: Tier 2 ×2 → Tier 1 ×2  (= 1 Versuch + 3 Retries)
             │
             ▼
   [ Versuch X von N auf Tier T ] ──▶ [ QA / Security Gate ]
                                        ├── [PASS] ──▶ fertig
                                        └── [FAIL] ──▶ nächster Versuch (Hint vom Scrum Master)
                                                        ├── Versuche der Stufe aufgebraucht ──▶ nächste Stufe (Tier hoch)
                                                        ├── gleicher Fehler 2× in Folge     ──▶ Stufe vorzeitig beenden
                                                        └── Budget leer / kein Fortschritt auf letzter Stufe
                                                            / Kosten-Cap / Stop-Bedingung   ──▶ BLOCKED → Mensch
```

* **Ein Budget pro Work Package**, geteilt von QA- und Security-Gate; der Scrum Master zählt. Ein unveränderter Versuch setzt nichts zurück.
* **Leitern nur aufwärts** (L → 3 → 2 → 1); Tier L höchstens als erste Stufe mit genau einem Versuch. Ist Tier L aus oder nicht erreichbar, entfällt die Stufe ohne Budgetverbrauch.
* **Innere Schleife begrenzt:** Coder und SDET dürfen pro Versuch höchstens `inner_loop.max_iterations_per_attempt` (Standard 5) eigene Test-und-Fix-Runden drehen, dann übergeben sie mit Bericht.
* **Gate-Rollen** (QA-Verdikt, Security-Review) urteilen und haben kein eigenes Retry-Budget.
* **Logging:** `attempt`, `max_attempts`, `escalated_from_tier`, `stop_reason` in `model-eval.jsonl` (optional, abwärtskompatibel).
* Prüfen: `python3 retry_budget.py --check templates/retry-budget.example.json`

---

## 📊 Observability & Flywheel (Das Evaluations-Schema)

Jeder API-Call wird in `logs/model-eval.jsonl` erfasst:

```json
{
  "timestamp": "2026-09-29T12:20:00Z",
  "task_id": "01-task-extractor-cli",
  "task_type": "CODE_IMPLEMENTATION",
  "model_used": "gemini-1.5-flash",
  "tier": 2,
  "tokens": {
    "prompt_tokens": 1250,
    "completion_tokens": 340,
    "total_cost_usd": 0.00032
  },
  "qa_result": {
    "first_time_pass": false,
    "attempts_needed": 2,
    "final_status": "VERIFIED"
  },
  "efficiency_score": 0.85
}
```

### Der Efficiency Score
$$\text{Efficiency Score} = \frac{\text{Erfolgsquote (\%)}}{\text{Kosten pro gelöster Story (\$) \times 1000}}$$

Das System kann automatisch Berichte erstellen, welches Modell für welchen Aufgabentyp die beste Rendite (höchste Pass-Rate bei geringsten Token-Kosten) bietet.

### Retrospektive (Flywheel schließen)

`../scripts/factory_retrospective.py` wertet `model-eval.jsonl` für ein Zeitfenster aus: pro Task-Typ und Tier First-Time-Pass-Rate, durchschnittliche Versuche, Eskalationsrate, `stop_reason`-Verteilung und Kosten pro gelöstem Arbeitspaket; mit `--trace-dir` zusätzlich die häufigsten Fehlerkategorien aus den Execution Traces (`../templates/execution-trace-schema.json`). Mit `--budget templates/retry-budget.example.json` leitet es Vorschläge zur Leiter ab (z. B. „auf höherem Tier starten“, „Budget verkleinern“) — nur Vorschläge, Routing und Budget ändert ein Mensch. Wöchentlich als Issue: `../templates/workflows/factory-retrospective.example.yml`.
