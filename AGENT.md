# Contributor Guide – Schienendashboard

## Important Rules

This file applies to the entire repository. Read it before making any substantial change.

-  **Default language:** English. Write code, comments, documentation, commit messages, and PR descriptions in English — commit messages without exception, even if the conversation is in German. UI strings displayed to end users are in German.
- **Steuerung läuft über das GitHub-Projects-Board**, nicht über `roadmap.md` — siehe `docs/github-projects.md`. Neue Arbeit entsteht als Issue im Board. `docs/roadmap.md` ist nur noch Lese-Übersicht (referenziert Issue-Codes, keine Issue-Nummern) und wird bei Phasenabschluss nachgezogen; beim Bearbeiten direkt editieren, aber keine Steuerungs-Semantik mehr hineinlegen. Do NOT implement features unless explicitly asked to implement them.
- Never attempt roadmap items explicitly marked as **human task** — skip them entirely.
- When updating documentation, update ALL documentation layers (README, AGENT.md, roadmap.md, frontend docs, etc.) — not just a single file. Look also at the section ## Keep documentation in this file
- **Roadmap Style**: `docs/roadmap.md` ist eine Lese-Übersicht. Planung und Status passieren im GitHub-Projects-Board (`docs/github-projects.md`), nicht über `[p]`/`[ ]`-Checkboxen in der Roadmap.
 
## Skills

**All skills for the dashboard live in `.claude/skills/<name>/SKILL.md` — one folder, always the current version.** That covers Claude Code skills for working on the repo (e.g. `widerspruchs-check`, `audit-auth`) and skills that drive the Schienendashboard MCP (e.g. `infraplan-import`). `.claude/skills/README.md` lists every skill and how it is used.

- **MCP skills are served by the MCP server itself** (`list_skills`, `get_skill`): mark them with `metadata:` → `mcp: true` in the frontmatter. The folder is copied into the backend image as the named build context `skills`, so clients always get the version that matches the deployed tools. Only the thin entry skill `schienendashboard` is uploaded to claude.ai (once). See `docs/features/feature-mcp-server.md` → „Skills über MCP“.
- Frontmatter stays simple (`key: value` per line, one indented level under `metadata:`); `make test` checks every skill parses.
- A change to an MCP tool, endpoint, workflow or principle that a skill describes updates that skill **in the same commit**.
- A new skill is added to the table in `.claude/skills/README.md`.
- No skill copies elsewhere in the repo.

## Feature Development Workflow

**Principles** that apply to every feature are listed in `docs/architecture.md` → „Principles (Grundsätze)“ (e.g. parent projects always aggregate over sub-projects; the more recent source wins). Before writing or changing a feature file, run the `widerspruchs-check` skill and resolve every conflict with the user — never decide a contradiction silently.

Features are documented in two layers:

- **`docs/roadmap.md`** — coarse overview: order, priority, high-level dependencies. No deep technical detail.
- **`docs/features/feature-<name>.md`** — one file per larger topic: goal, scope, desired behavior, acceptance criteria, technical notes.

**Rule of thumb:** if a topic fits in a few sentences → keep it in the roadmap. If it needs multiple sections → give it its own feature file and link it from the roadmap (`See: docs/features/feature-<name>.md`).

**Do NOT create `docs/superpowers/` or any other tool-internal subfolders under `docs/`.** All documentation and implementation plans belong in `docs/roadmap.md` or `docs/features/feature-<name>.md` — never in folders created by agentic tooling.

**Order of work:**
1. Feature file is written/updated first.
2. Code is written only after the feature file exists.
3. Status lives in the GitHub-Projects board; `docs/roadmap.md` is only updated when a phase is completed.

## Manuelle Tests & Release-Gate

Manuelle Verifikation läuft über das **GitHub-Projects-Board**, nicht mehr über eine `review-checklist.md`. Vollständige Regeln: `docs/github-projects.md`.

- **Sofort testbare** Verifikation einer substanziellen Änderung → das zugehörige Issue auf Board-Status `Needs User Test` setzen und eine konkrete Test-Checkliste als Issue-Kommentar posten (was klicken, welches Ergebnis erwarten, wie bei Fehler reagieren). Issue **nicht** selbst schließen.
- **Aufgeschobene** Tests (heute nicht ausführbar, z. B. fehlendes Setup oder externe Quelle) → in `docs/manual-tests-backlog.md` eintragen; das Issue darf dann nach `Done`. Das spätere Issue, das den Test ermöglicht, zieht den Eintrag in seine Test-Checkliste hoch.
- Test-Punkte sind in German, jeder ein konkreter, abhakbarer Klickpfad (`- [ ]`) — nie „prüfen, dass alles funktioniert".
- **Skip** für reine Doku-Edits, Tippfehler, Kommentar-/Format-Änderungen oder alles ohne Verhaltens-/UI-/Datenänderung.

### Release Gate

Ein Tag `vX.Y.Z` wird erst gesetzt, wenn im Board **kein** Issue mehr im Status `Needs User Test` steht, dessen Änderung schon auf `master` liegt. Milestones werden nicht genutzt.

## Release & Deploy (dispatch per commit SHA)

Produktion läuft auf dem Contabo-Host `vmd92747`. Deployment wird **von Hand per Knopf**
ausgelöst (Actions → deploy → Run workflow, SHA leer = aktueller Stand von `master`, Rollback =
frühere SHA); Prod zieht Images, baut nie. Der Vertrag steht in `DEPLOY.md`, die Begründungen
und Ausnahmen in `docs/workflow.md`, die Handschritte in `docs/uebergabe-deploy.md` — vor jeder
Änderung am Deploy-Ablauf zuerst lesen. Kein Agent startet einen Deploy ohne ausdrückliche Freigabe.

- Jeder Push auf `master` fährt `make test` und baut danach die vier Images
  (`backend`, `frontend`, `db`, `graphhopper`), getaggt mit der Commit-SHA (+ `latest`).
- Ein Tag `vX.Y.Z` benennt einen Stand, rollt aber nichts aus. Beim Cut das Release-Gate
  oben prüfen und `CHANGELOG.md` nachziehen (`[Unreleased]` → datierter Abschnitt,
  Keep-a-Changelog-Format).
- Vor der Migration sichert der One-shot-Dienst `backup` die Datenbank; schlägt das fehl,
  startet das neue Backend nicht und `prod.sh` rollt zurück.

Konventionen für den Agenten:
- **`make test` ist die Prüfung**, lokal wie in der CI; die Workflows haben keine eigenen
  Prüfschritte. Neue Prüfstufen kommen in `docker-bake.hcl`. `make test-local` ist nur die
  schnelle Schleife.
- **Lokal nur gezielt testen**: die betroffenen pytest-/Vitest-Dateien oder `make test-local`.
  Das volle `make test` fährt die CI auf dem PR und nach dem Merge; lokal nur, um einen roten
  CI-Lauf nachzustellen. Test- und Build-Ausgaben in eine Datei umleiten und nur das Ende
  lesen, rote CI-Logs nur als Ausschnitt (`docs/workflow.md`, „Beim Arbeiten“).
- **Build und Run trennen**: In `compose.yaml` stehen ausschließlich
  `image: ghcr.io/jonasprade/raildashboard-<svc>:${IMAGE_TAG}`-Referenzen — nie `build:`.
  Lokale Build-Blöcke gehören in `compose.override.yaml`. Kein `0.0.0.0`-Port: der Host-nginx
  erreicht das Frontend über `127.0.0.1:5000`.
- **`/healthz` ist das Deploy-Tor**; neue harte Abhängigkeiten dort mit abdecken.
- Migrationen rückwärtskompatibel (Expand/Contract), sonst trägt der Rollback nicht. Der
  Entrypoint überspringt die Migration bei einer DB, die weiter ist als der Code
  (`apps/backend/scripts/db_ahead.py`).
- **Skripte unter `apps/backend/scripts/` starten im Runtime-Image ohne Zusatz**
  (`ENV PYTHONPATH=/app`): auf dem Server `cd /srv/raildashboard` +
  `docker compose exec backend python scripts/<name>.py`, nie `make`. Die Stufe `scripts-check`
  (`apps/backend/check_scripts.py`) lädt jedes Skript; es braucht den
  `if __name__ == "__main__":`-Schutz. Regeln: `DEPLOY.md`, „Wartungsskripte im Container“.
- Neue **Pflicht-Felder in `Settings`** (`core/config.py`) brauchen einen Default in
  `apps/backend/tests/conftest.py` (`os.environ.setdefault(...)`), sonst bricht `make test`
  auf einem sauberen Checkout ohne `.env`.
- Neue Config immer in `.env.prod.example` dokumentieren, nie Secrets ins Repo/Image.
- `requirements.txt` bleibt exakt (`==`) gepinnt; Bumps bewusst + Tests grün.
- Bei Änderungen am Deploy-Ablauf `CHANGELOG.md`, `DEPLOY.md` und
  `docs/production_setup.md` nachziehen.

## Python Environment

- Backend Python only via `apps/backend/.venv` (Python 3.13) or the Make targets — never system Python.

## How to approach tasks

Before writing any code:
1. **New API route:** use the `/new-api-route` skill (endpoint + schema + CRUD + test + `make gen-api`).
2. **New frontend feature:** see `apps/frontend/CLAUDE.md`.
3. **Never add a dependency** without first checking whether an existing library already covers the need.

## Where to find more information
- Architecture & project structure: `docs/architecture.md`
- Environment variables: `docs/environment.md`
- Git workflow: `docs/git_workflow.md`
- Testing: `docs/testing.md`


## Keep documentation

- Keep the documentation up to date
  - Keep `README.md` (root) up to date for project-wide setup and workflow changes.
  - Keep `apps/backend/README.md` up to date for backend-specific setup, routing API, and data imports.
  - Keep `apps/frontend/README.md` up to date for frontend-specific setup and project structure.
  - Keep `docs/production_setup.md` up to date for production deployment, backup system, and server configuration.
  - Update `apps/frontend/src/features/documentation/DocumentationPage.tsx` (the in-app docs) whenever the user-facing feature scope changes.
  - Project-wide architecture, data models, and the roadmap live in `docs/` (repo root).
  - Backend-specific implementation details live in `apps/backend/docs/`.
  - **Update `docs/roadmap.md`** when a phase is completed (status itself lives in the GitHub-Projects board).

