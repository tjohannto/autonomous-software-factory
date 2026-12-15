# Security Review Report — autonomous-software-factory

**Datum:** 2026-12-15
**Auditor:** Claude Code (security-review skill), im Diff-Modus
**Scope:** Diff PR #33 (`feat/28-29-trace-and-retrospective` gegen `origin/dev`, Commit d870be3)
**Frameworks:** OWASP Top 10 (2021), CWE Top 25 (2024), OWASP Top 10 CI/CD

> Hinweis zur Unabhängigkeit: Dieser Review stammt vom selben Agenten, der den Code geschrieben hat. Er ersetzt keinen unabhängigen Security Gatekeeper und keine menschliche Freigabe.

---

## 1. Executive Summary

Geprüft wurden zwei neue CLI-Skripte (nur Python-Standardbibliothek), ein JSON-Schema, eine Vorlage für einen GitHub-Actions-Workflow und Textänderungen an Prompts und Doku. Es gibt keine Critical-, High- oder Medium-Findings. Ein Low-Finding verletzt ein Abuse-AC aus Spec 09: Tief verschachteltes JSON bringt beide Skripte mit Traceback zum Absturz statt mit einer kontrollierten Meldung. Ein zweites Low-Finding betrifft die Workflow-Vorlage: Die Actions sind per Tag statt per SHA gepinnt, während das Token `issues: write` hat.

| Severity  | Anzahl |
|-----------|--------|
| Critical  | 0 |
| High      | 0 |
| Medium    | 0 |
| Low       | 2 |
| Info      | 0 |
| **Summe** | **2** |

| Exploitability | Anzahl |
|----------------|--------|
| Local          | 1 |
| Supply-Chain   | 1 |

**Top-Risiken:** keine P0/P1.

**Gesamteinschätzung:** Keine blockierenden Findings. Die Kontrollen gegen Datenlecks (keine Werte-Echos, nur Enum-Werte im Report, keine `${{ }}`-Interpolation in Shell-Code) sind wirksam. SEC-01 sollte vor dem Merge behoben werden, weil es ein eigenes Spec-AC verletzt.

**Behebungsaufwand:** etwa **0,5 PT manuell** oder **0,5 PT mit KI-Unterstützung** für beide Findings. P0/P1: 0 PT. Details in Abschnitt 9.

---

## 2. Scope & Methodik

**Geprüft (Diff-Modus):**
- `.agents/skills/software-factory/scripts/check_trace.py` (neu)
- `.agents/skills/software-factory/scripts/factory_retrospective.py` (neu)
- `.agents/skills/software-factory/templates/execution-trace-schema.json` (neu)
- `.agents/skills/software-factory/templates/workflows/factory-retrospective.example.yml` (neu)
- Prompt- und Doku-Änderungen (5 Prompts, Vertrag §4, README, SKILL.md, PROXY_ARCHITECTURE.md): auf Anweisungen geprüft, die Secrets oder personenbezogene Daten in Artefakte schreiben lassen. Keine gefunden.

**Nicht geprüft:** `tests/` und Fixtures (Testcode, kein Produktionspfad); unveränderte Dateien außerhalb des Diffs.

**Phase 1 – Rekonstruktion:**
- **Projekttyp:** Python 3 (nur Standardbibliothek), Anwendungsklasse `cli-tool` plus `ci-template`.
- **Einstiegspunkte:**
  - CLI-Argumente (Pfade, `--since/--until/--days`)
  - Inhalt von Trace- und Eval-Log-Dateien (potenziell untrusted, z. B. aus Beiträgen)
  - `workflow_dispatch`-Input `days`
  - `schedule`
- **Senken:**
  - stdout (CI-Log)
  - Report-Datei, die per `gh issue edit/create` in ein Issue geht
  - Shell im Workflow
- **Vertrauensgrenzen:**
  - Dateiinhalt → Parser
  - Report → öffentliches Issue
  - Workflow-Input → Shell
- **Geladene Module:**
  - `false-positive-rules.md`, `report-template.md`, `cicd-supply-chain.md` (GitHub-Actions-Vorlage), `logging-monitoring.md` (Trace/Audit-Log)
  - Pflichtmodule: `owasp-top10`, `cwe-top25`, `severity-scoring`, `secrets-and-deps`, `language-patterns`, gezielt nach Mustern durchsucht

**Geprüfte Muster:**
- Injection (OS command, Expression Injection in Workflows)
- Log-/Markdown-Injection (CWE-117) in CI-Log und Issue
- Hardcoded Secrets
- Pfad-Traversal
- Deserialisierung
- ReDoS
- unkontrollierte Rekursion
- Token-Rechte
- Action-Pinning
- `pull_request_target`

**Grenzen:** Statische Analyse plus gezielte lokale Ausführung der Skripte mit präparierten Eingaben. Kein Test im echten GitHub-Runner.

---

## 3. Findings-Übersicht

| # | Titel | OWASP | CWE | Datei:Zeile | Severity | Exploitability | Confidence | Prio |
|---|-------|-------|-----|-------------|----------|----------------|------------|------|
| SEC-01 | Unbehandelter `RecursionError` bei tief verschachteltem JSON | — | CWE-674 | `scripts/check_trace.py:177`, `scripts/factory_retrospective.py:177` | Low | Local | Confirmed | P3 |
| SEC-02 | Actions per Tag statt Commit-SHA gepinnt, Job-Token mit `issues: write` | A08:2021 | CWE-829 | `templates/workflows/factory-retrospective.example.yml:45,48` | Low | Supply-Chain | Confirmed | P3 |

---

## 4. Finding-Details

### [SEC-01] Unbehandelter `RecursionError` bei tief verschachteltem JSON

**CWE:** CWE-674 — Uncontrolled Recursion
**Severity:** Low · **Exploitability:** Local · **Confidence:** Confirmed · **Priorität:** P3

**Ort:** `.agents/skills/software-factory/scripts/check_trace.py:177` (identisch in `factory_retrospective.py:177`)

**Code-Beleg:**
```python
176:        try:
177:            entry = json.loads(line.decode("utf-8"))
178:        except (UnicodeDecodeError, json.JSONDecodeError):
179:            findings.append(Finding(name, number, "format", "not valid UTF-8 JSON"))
180:            continue
```

**Beschreibung:** Die Zeilenlänge ist auf 16 KiB bzw. 64 KiB begrenzt. Innerhalb dieser Grenze passen aber mehrere tausend Verschachtelungsebenen. `json.loads` wirft dann `RecursionError`, und den fängt der Code nicht ab. Lokal reproduziert: Eine 16 001 Byte lange Zeile `[[[…]]]` mit 8000 Ebenen beendet beide Skripte mit Traceback.

**Angriffsszenario:** Wer eine Trace- oder Eval-Log-Datei ins Repository bringen kann, lässt damit den Checker oder den wöchentlichen Report abstürzen. Die Ausgabe ist dann ein Traceback statt einer Meldung mit Datei und Zeile.

**Auswirkung:** Nur Verfügbarkeit des Werkzeugs. Der Checker bleibt fail-closed (Exit-Code ≠ 0), und der Traceback enthält keine Dateiinhalte. Verletzt wird aber das Abuse-AC aus Spec 09 („ohne Traceback“), und die Wochen-Retrospektive fällt ganz aus statt die Zeile zu überspringen.

**Behebung:**
```diff
-        except (UnicodeDecodeError, json.JSONDecodeError):
+        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
```
In beiden Skripten, dazu je ein Test mit einer tief verschachtelten Zeile.

**Interne Guide:** Secure Coding Guide `coding/error_handling` — Error Handling (über MCP, siehe 8a).

---

### [SEC-02] Actions per Tag statt Commit-SHA gepinnt, Job-Token mit `issues: write`

**OWASP:** A08:2021 — Software and Data Integrity Failures · CICD-SEC-8
**CWE:** CWE-829 — Inclusion of Functionality from Untrusted Control Sphere
**Severity:** Low · **Exploitability:** Supply-Chain · **Confidence:** Confirmed · **Priorität:** P3

**Ort:** `.agents/skills/software-factory/templates/workflows/factory-retrospective.example.yml:45,48`

**Code-Beleg:**
```yaml
26: permissions:
27:   contents: read
28:   issues: write
...
45:       - uses: actions/checkout@v4
...
48:       - uses: actions/setup-python@v5
```

**Beschreibung:** Beide Actions sind über veränderliche Major-Tags eingebunden. Im selben Job steht das `GITHUB_TOKEN` mit `issues: write` zur Verfügung; `actions/setup-python` bekommt es standardmäßig als `token`-Input.

**Angriffsszenario:** Wird ein Tag eines Upstream-Repos kompromittiert und umgehängt, kann der eingeschleuste Code mit dem Token Issues im Consumer-Repository anlegen oder ändern.

**Auswirkung:** Gering. Es handelt sich um First-Party-Actions von GitHub, und die Rechte sind auf Issues begrenzt (kein Schreibzugriff auf Code). Die gleiche Pinning-Konvention gilt in allen Workflows des Repos. Spec 10 dokumentiert das als Restrisiko.

**Behebung:** In der Vorlage auf volle Commit-SHAs mit Kommentar pinnen (`uses: actions/checkout@<40-stellige SHA> # v4`). Die SHAs beim Umstellen aus den Upstream-Releases übernehmen, nicht raten. Alternativ: bei der Konvention bleiben und das Risiko bewusst akzeptieren (Entscheidung eines Menschen).

**Interne Guide:** Secure Coding Guide `test_release/build_release/cicd_integrity` — CI/CD: Ensuring Build Environment Integrity.

---

## 5. TODO-Liste (priorisiert)

### P3 — Härtung

- [ ] **[SEC-01]** `RecursionError` in `check_trace.py:178` und `factory_retrospective.py:178` abfangen, plus Tests.
- [ ] **[SEC-02]** Actions in `factory-retrospective.example.yml` auf Commit-SHA pinnen, oder das Restrisiko bewusst akzeptieren (betrifft die Konvention aller Workflows).

---

## 6. Hinweise zur weiteren Prüfung (nicht bestätigt)

- `scripts/factory_retrospective.py:354`: `--days` mit sehr großem Wert (z. B. `99999999`) führt zu `OverflowError` mit Traceback. Quelle ist der `workflow_dispatch`-Input, den nur Nutzer mit Schreibrechten setzen können. Folge: Der eigene Lauf schlägt fehl, ohne Sicherheitsauswirkung. Darum kein Finding, aber ein günstiger Robustheits-Fix (Obergrenze, z. B. 366).
- `templates/workflows/factory-retrospective.example.yml`: Das Issue wird über das Label `factory-retrospective` gefunden. Wer Triage-Rechte hat, könnte das Label auf ein anderes offenes Issue setzen, dessen Body der nächste Lauf dann überschreibt. Wer Triage-Rechte hat, darf Issues aber ohnehin bearbeiten. Darum kein Finding.
- Trace-Daten: Ein Handle kann trotz Muster und E-Mail-Filter auf eine Person schließen lassen. Das ist eine Designentscheidung (Spec 09, Restrisiko) und keine Code-Schwachstelle.

**Geprüft und unauffällig:**
- **Werte-Echos:** Werte aus Dateien landen nie in CI-Log oder Report. Unbekannte Feldnamen erscheinen nur, wenn sie zu `^[a-z_]{1,40}$` passen, damit sind keine `::`-Workflow-Commands möglich. Getestet in `tests/test_check_trace.py`.
- **Report-Inhalt:** Im Report stehen nur Enum-Werte und Zahlen; `model_used` und `task_id` werden nie gedruckt (CWE-117). Getestet.
- **Workflow-Input:** `${{ }}` kommt nur in `env:` vor; `DAYS` wird vor der Nutzung numerisch validiert.
- **Rechte und Trigger:** `persist-credentials: false`; kein `pull_request_target`; die Rechte beschränken sich auf `contents: read` und `issues: write`.
- **ReDoS:** Die Längenprüfung (120 Zeichen) läuft vor jedem Regex; die Muster aus dem Schema sind linear.
- **Sonstiges:** keine Aufrufe von `subprocess`, `eval` oder `pickle`; keine Netzwerkzugriffe; keine Secrets im Diff.

---

## 7. Abhängigkeiten und Supply Chain

- **CVE-Lookup:** online (Default). OSV.dev: „not needed (no public packages to check)“; KEV und EPSS nicht verwendet.
- **Aufgelöste Pakete:** 0. Das Repo hat keine Lockfiles oder Manifeste, nur die Standardbibliothek. Der Diff fügt keine Abhängigkeiten hinzu.
- **Verwundbare Pakete:** keine.
- **Supply-Chain-Signale (Resolver):**
  - 5× `action-not-sha-pinned` in bestehenden Workflows unter `.github/workflows/` (nicht Teil dieses Diffs).
  - Die neue Vorlage liegt nicht unter `.github/workflows/` und wurde vom Resolver nicht erfasst; manuell bestätigt, siehe SEC-02.
- ☑ Keine Git-/URL-Abhängigkeiten · ☑ Keine Install-Skripte · ☐ Actions SHA-gepinnt (SEC-02) · ☐ SBOM (nicht anwendbar, keine Pakete)

---

## 8. Compliance-Relevanz

### 8a. Interner Richtlinien-Abgleich (MCP `secure-coding-isms`)

**Datenstand der Policy-Basis:** 29.07.2026 11:49
**Matching-Modus:** semantic (beide Findings)

| Finding | Requirement | Titel | BAM-ID | BAM Domain / Measure | ISCC | Score |
|---------|-------------|-------|--------|----------------------|------|-------|
| SEC-01 | ISREQ-08.04.12 | Error Handling | BAM 11.03 | SecDev / Develop | ISCC-08.04.12.01, ISCC-08.04.12.02 | 0.70 (high) *(secondary; Inhalt per Detailabruf geprüft: „last resort“-Handler, keine Stacktraces)* |
| SEC-01 | ISREQ-08.05.51 | Input Validation and Data Integrity controls | BAM 06.02 | AppSec / Validation, Sanitization and Encoding | — | 0.71 (high) *(secondary)* |
| SEC-02 | ISREQ-08.04.24 | Security Testing | BAM 12.05 | SecDev / Test | ISCC-08.04.24.03 | 0.68 (high) *(Anker — schwacher Match, manuell prüfen)* |

Verworfen:
- **SEC-02:** ISREQ-08.05.50 (Injection Protection) und ISREQ-08.05.51 mit 1.00. Das ist der CWE-Boost; inhaltlich haben beide keinen Bezug zum Action-Pinning.
- **SEC-01:** übrige Treffer unter 0.70 ohne direkten Bezug.

**BAM-Zusammenfassung:**

| BAM Domain / Measure | BAM-ID | Requirement | Findings |
|----------------------|--------|-------------|----------|
| SecDev / Develop | BAM 11.03 | ISREQ-08.04.12 | SEC-01 |
| AppSec / Validation, Sanitization and Encoding | BAM 06.02 | ISREQ-08.05.51 | SEC-01 |
| SecDev / Test | BAM 12.05 | ISREQ-08.04.24 | SEC-02 |

**Interne Guides:**
- SEC-01: `coding/error_handling` — Error Handling
- SEC-02: `test_release/build_release/cicd_integrity` — CI/CD: Ensuring Build Environment Integrity (Inhalt per `get_guide` bestätigt: Least Privilege, explizites Pinning)

**Zusammenfassung:**
- Findings mit Policy-Bezug: 2
- davon im BAM-Scope: 2
- berührte BAM-Anforderungen: 3
- nur über die Anker-Regel aufgenommen: 1 (SEC-02)

> Der Abgleich ist eine Orientierung, keine Compliance-Freigabe. Verbindlich sind der Arvato Systems Secure Coding Guide und das Bertelsmann ISMS (BeNet).

### 8b. Externe Frameworks

- **DSGVO:** Der Trace speichert einen Handle pro menschlicher Entscheidung. Datenminimierung ist im Schema umgesetzt (Allowlist, E-Mail-Filter); Aufbewahrungsfrist und Pseudonymisierung liegen beim nutzenden Team (Spec 09).

---

## 9. Behebungsaufwand

**Annahmen:** 1 PT = 8 Stunden; enthalten sind Umsetzung, Tests, Review und Doku; gerundet auf 0,25 PT.

| ID | Maßnahme | Manuell (PT) | KI-unterstützt (PT) | Kostentreiber |
|----|----------|--------------|---------------------|---------------|
| SEC-01 | `RecursionError` in zwei Skripten abfangen, zwei Tests | 0,25 | 0,25 | Kleine Änderung, Test-Fixture |
| SEC-02 | SHAs ermitteln, Vorlage pinnen, Konvention entscheiden | 0,25 | 0,25 | Entscheidung zur Repo-Konvention, SHA-Ermittlung |
| | **Summe** | **0,5** | **0,5** | |

| Priorität | Findings | Manuell (PT) | KI-unterstützt (PT) |
|-----------|----------|--------------|---------------------|
| P0 | 0 | 0 | 0 |
| P1 | 0 | 0 | 0 |
| P2 | 0 | 0 | 0 |
| P3 | 2 | 0,5 | 0,5 |
| **Summe** | **2** | **0,5** | **0,5** |

---

## 10. Scan-Metadaten

- **Datum:** 2026-12-15
- **Dateien geprüft:** 4 Code- und Konfigurationsdateien, dazu 9 Doku- und Prompt-Dateien (Diff)
- **Sprachen:** Python 3, YAML (GitHub Actions), JSON Schema
- **Policy-Abgleich (MCP):** aktiv (semantic). Quelle: Default `auto`; Server `secure-coding-isms` per Anweisung im Aufruf überschrieben.
- **Dependency-CVE-Lookup:** online (Default); OSV nicht benötigt, KEV und EPSS nicht verwendet.
- **Nicht geprüft:** Laufzeitverhalten im GitHub-Runner, unveränderte Dateien, Testcode.

<!--
[Self-check before delivery]
[x] Every finding has a file path + line number verifiable via view
[x] Every code snippet is copied verbatim from the file
[x] No speculative wording in the findings list
[x] No CVE numbers named
[x] Phase 2.5 ran: section 7 states coverage, sources, online mode
[x] No DEP findings
[x] Confidence stated
[x] No "Possible" findings
[x] No claims about unexamined files
-->

---

## Nachtrag: Stand der Behebung (2026-12-15)

- **SEC-01 — behoben:** `RecursionError` wird in `check_trace.py:178` und `factory_retrospective.py:178` abgefangen und als ungültige Zeile gemeldet bzw. gezählt. Neue Tests: `test_deeply_nested_json_is_reported_without_traceback`, `test_deeply_nested_json_is_skipped`.
- **SEC-02 — behoben:** Die Vorlage pinnt `actions/checkout@11d5960a326750d5838078e36cf38b85af677262 # v4.4.0` und `actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065 # v5.6.0`. Die SHAs stammen per `git ls-remote` aus den Upstream-Tags `v4`/`v4.4.0` bzw. `v5`/`v5.6.0` und sind nicht geraten. Neuer Test: `test_actions_are_pinned_to_commit_shas`. Die bestehenden Workflows unter `.github/workflows/` bleiben unverändert per Tag gepinnt (außerhalb des Scopes).
- **Hinweis `--days`:** Der Wert ist jetzt auf 1–3660 begrenzt; außerhalb gibt es einen Usage-Fehler (Exit 2) statt eines Tracebacks.
- **Testlauf:** `python3 -m unittest discover -s tests` → Ran 168 tests, OK.
