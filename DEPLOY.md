# Deploy-Vertrag — raildashboard

Drei Workflow-Dateien, ohne `if`-Verzweigungen darin
(Begründungen: [`docs/workflow.md`](docs/workflow.md)):

```
.github/workflows/ci.yml        on: pull_request      — die Prüfung (Job „Prüfung")
.github/workflows/release.yml   on: push [master]     — Prüfung und Build, ohne Auslieferung
.github/workflows/deploy.yml    on: workflow_dispatch — Auslieferung, von Hand gestartet
```

Leitsatz: *Jeder Commit auf `master` hat seine Images; ausgeliefert wird nichts, bis
jemand den Knopf drückt.*

## Ablauf

```
PR öffnen
   │  ci.yml: make test   (derselbe Befehl, den du lokal fährst)
   ▼
Merge nach master
   │  release.yml: make test noch einmal (anderer SHA nach dem Merge; über den
   │               gemeinsamen Layer-Cache läuft nur neu, was der PR-Lauf nicht geprüft hat)
   │               -> ghcr.io/jonasprade/raildashboard-{backend,frontend,db,graphhopper}:<commit-sha> + :latest
   ▼
Actions -> deploy -> Run workflow        ← das Tor
   │  SHA leer = aktueller Stand von master · Rollback = frühere SHA eintragen
   │  ein zweiter Klick wartet, bis der laufende Deploy fertig ist (kein Abbruch)
   │  docker manifest inspect: gibt es alle vier Images?
   │  SSH -> /srv/raildashboard/prod.sh <sha>
   ▼  prod.sh (auf vmd92747, Benutzer `deploy`)
   │  SHA prüfen -> vier Images ziehen -> IMAGE_TAG in .env -> up -d
   ▼  compose.yaml
   │  db healthy -> `backup` (One-shot): pg_dump nach backups/ (schlägt er fehl -> Abbruch)
   │  -> backend-Entrypoint: alembic upgrade head (außer die DB ist weiter: Rollback) -> uvicorn
   ▼
prod.sh wartet auf „healthy" (/healthz); sonst automatischer Rollback auf den vorherigen SHA.
deploy.yml ruft danach https://dashboard.schienengruen.de/healthz von außen auf.
```

**Einmalige Nacharbeiten nach einem Deploy** stehen im `CHANGELOG.md` beim jeweiligen
Eintrag. Die Skript-Befehle laufen auf dem Server im Dienstverzeichnis, ohne `make`
(Regeln: „Wartungsskripte im Container“ unten). Aktuell: Nach der Migration `20261022004`
(Datumsqualifikation) einmal

```bash
cd /srv/raildashboard
docker compose exec backend python scripts/refresh_progress_dates.py
```

ausführen (lokal im Checkout: `make docker-refresh-progress-dates`). Das füllt den
Termin-Cache der Projektlisten; bis dahin sind dort die Bau- und IB-Termine leer. Es ist
idempotent, und ein Rollback braucht es nicht.

Nach jedem Deploy (und Rollback) berechnet der Worker den Planungsstand aller Projekte von
selbst neu, ein Handgriff ist nicht nötig. Nur wenn `ROUTINE_JOBS_ENABLED=false` gesetzt ist:
unter *Einstellungen → Planungsstand-Konflikte* „Alle Projekte neu berechnen“ drücken oder
auf dem Server

```bash
cd /srv/raildashboard
docker compose exec backend python scripts/recompute_progress.py
```

ausführen (lokal: `make docker-recompute-progress`). Das schreibt Planungsstand und
Termin-Cache aller Projekte neu (schließt `refresh_progress_dates.py` ein), ist idempotent
und braucht keinen Rollback.
Aktuell nötig nach dem Fix für VIB-PFA-Prognosen (#262): erst danach verschwinden die
falschen „In Betrieb“-Beobachtungen aus „vsl.“-Terminen in allen Listen.

Nach dem Deploy von #363 (Routing über S-Bahn, U-Bahn, Straßenbahn) einmal die Haltestellen
einlesen, zuerst nur zählen, dann schreiben (wiederholbar). Das Backend braucht Zugang zu
`overpass-api.de`; ein anderer Endpunkt geht mit `--overpass-url <url>`:

```bash
cd /srv/raildashboard
docker compose exec backend python scripts/import_osm_stops.py --dry-run
docker compose exec backend python scripts/import_osm_stops.py
```

Kein Handschritt braucht die Migration `20261027001` (Überlappungen auf der Karte): Findet das
Backend beim Start die Tabelle `project_map_geometry` leer, stößt es selbst einmal die
Celery-Aufgabe `recompute_all_overlaps_task` an (Worker, blockiert weder Start noch
`/healthz`). Bis sie fertig ist, zeichnet die Karte alle Projekte wie bisher.

**Es gibt keinen automatischen Auslöser.** Bis v0.0.15 rollte ein Version-Tag
(`v*`) Test, Build und Ausrollen in einem Zug aus. Das nahm den Moment weg, in dem
jemand „jetzt" sagt, und band die Auslieferung an eine Versionsnummer, obwohl das
Image am Commit hängt. Tags und `CHANGELOG.md` bleiben
nützlich, um Stände zu benennen; ausgerollt wird über den SHA.

### Wartungsskripte im Container

Die Skripte unter `apps/backend/scripts/` laufen auf dem Server **im laufenden
`backend`-Container**. Dort liegt kein Makefile und kein Checkout; `make docker-…` gibt es
nur im lokalen Checkout.

- Immer im Dienstverzeichnis: `cd /srv/raildashboard`, dann
  `docker compose exec backend python scripts/<name>.py …`. Kein `--env-file .env`
  nötig, Compose liest die `.env` im Projektverzeichnis selbst.
- Arbeitsverzeichnis im Container ist `/app`, Benutzer `appuser`. Ohne Terminal (z. B.
  per `ssh … '…'`) `exec -T` verwenden; Skripte mit Passwortabfrage (`change_password.py`)
  brauchen das Terminal.
- Das Image setzt `PYTHONPATH=/app`, sonst findet ein Skript `dashboard_backend` nicht
  (`ModuleNotFoundError`). Die Stufe `scripts-check` in `make test` lädt jedes Skript im
  Runtime-Image und hält das fest; ein neues Skript startet dort ohne Zusatz oder der Build
  bricht ab.
- **Images vor diesem Fix** (auch nach einem Rollback auf eine ältere SHA) haben kein
  `PYTHONPATH`: dann `docker compose exec -e PYTHONPATH=/app backend python scripts/<name>.py …`.
  Erste SHA auf `master` mit dem Fix: `6dd79017197529728e6c5985d4cc6fb725272ccc` (Merge von
  PR 379); erstmals ausgerollt am 2026-12-03 mit `d194fb0720642982861cbccefc6652fab55343cb`.
  Ein Rollback auf `6dd7901` oder neuer braucht den Zusatz nicht.

| Zweck | Befehl (nach `cd /srv/raildashboard`) |
|---|---|
| Ersten Admin anlegen | `docker compose exec backend python scripts/create_initial_user.py --username <name> --role admin` |
| Passwort ändern | `docker compose exec backend python scripts/change_password.py --username <name>` |
| Nutzer auflisten | `docker compose exec backend python scripts/list_users.py` |
| Nutzer löschen | `docker compose exec backend python scripts/delete_user.py --username <name>` |
| Planungsstand und Termin-Cache neu berechnen | `docker compose exec backend python scripts/recompute_progress.py` (oder der Knopf im Admin-Bereich) |
| Termin-Cache füllen | `docker compose exec backend python scripts/refresh_progress_dates.py` |
| OSM-Haltestellen einlesen (#363) | `docker compose exec backend python scripts/import_osm_stops.py [--dry-run]` |
| Infraplan-Entwürfe reparieren | `docker compose exec backend python scripts/repair_infraplan_full_stops.py [--apply]` |

## Server-Layout (`/srv/raildashboard/` auf vmd92747, Benutzer `deploy`)

| Datei | Herkunft | Zweck |
|---|---|---|
| `compose.yaml` | aus dem Repo kopiert | referenziert `ghcr.io/jonasprade/raildashboard-<dienst>:${IMAGE_TAG}`, der Server baut nie selbst. Dienste: `db`, `backup` (One-shot), `redis`, `backend`, `worker`, `scheduler` (Celery Beat, seit #340), `graphhopper`, `frontend`. Ändert sich die Datei im Repo, muss sie von Hand auf den Server (`docs/uebergabe-deploy.md`, Schritt 5) |
| `.env` | von Hand angelegt, nie im Repo | alle Werte aus `.env.prod.example` **mit echten Werten** + `IMAGE_TAG` (pflegt `prod.sh`) |
| `prod.sh` | `deploy/prod.sh` aus dem Repo, `chmod +x` | wird von der Pipeline per SSH aufgerufen |
| `backups/` | Bind-Mount des `backup`-Dienstes | `pre-migrate_<zeit>_<sha12>.dump`, dazu ältere `pre-deploy_*.dump` aus der Zeit vor der Umstellung |

Volumes `raildashboard_pgdata`, `raildashboard_uploads`, `raildashboard_ghdata`;
`compose.yaml` setzt `name: raildashboard`, damit die Namen nicht vom Verzeichnis
abhängen. `compose.override.yaml` (lokaler Build) gehört **nicht** auf den Server,
`prod.sh` verweigert sonst den Dienst.

### Weg hinein: Host-nginx auf Loopback

Auf vmd92747 terminiert ein **nginx auf dem Host** (systemd, kein Container) TLS für
`dashboard.schienengruen.de` und leitet auf `http://localhost:5000` weiter
(`/etc/nginx/sites-available/dashboard.schienengruen.de`, `client_max_body_size 50m`).
Ein Host-Prozess erreicht Container nicht über ein Docker-Netz unter ihrem Namen,
deshalb bleibt **ein** Port — aber nur auf Loopback:

```yaml
frontend:
  ports:
    - "127.0.0.1:5000:80"
```

Bis zur Umstellung stand dort `0.0.0.0:5000` (Weg an nginx und TLS vorbei) und
`0.0.0.0:8989` für GraphHopper (Routing-Dienst offen im Netz, von niemandem genutzt;
das Backend spricht ihn über `graphhopper:8989`). Beides ist weg. Abweichung vom
Standard „Caddy über Netz `web`": `docs/workflow.md`, Ausnahmen.

## GitHub-Konfiguration

- **Environment `production`** (Settings → Environments), Deployment branches auf
  `master`. Ablage und Protokoll, kein Tor: *Required Reviewers* gibt es auf Free,
  Pro und Team nur für öffentliche Repositories; in einem privaten Repo legt GitHub
  die Umgebung stillschweigend ohne Regeln an. Das Tor ist der Dispatch.
- **Secrets** (im Environment `production`): `DEPLOY_HOST`, `DEPLOY_USER` (`deploy`),
  `DEPLOY_SSH_KEY`, `DEPLOY_FINGERPRINT` (Host-Schlüssel des Servers als `SHA256:…`;
  leer = keine Prüfung), optional `DEPLOY_PORT`. Für den Fingerabdruck zählt der
  Schlüsseltyp, den die Action aushandelt: Die SSH-Bibliothek von Go bevorzugt ECDSA vor
  ED25519, auf vmd92747 also `ssh-keygen -lf /etc/ssh/ssh_host_ecdsa_key.pub`. Passt der
  Wert nicht, scheitert der Schritt „Ausrollen" schon beim Verbindungsaufbau — bevor
  `prod.sh` läuft, auf dem Server ändert sich nichts. Die alten `SSH_HOST`, `SSH_USER`,
  `SSH_PRIVATE_KEY`, `GHCR_TOKEN` braucht nichts mehr.
- **Repo-Variable** `TILE_LAYER_URL`: wird in `release.yml` ins Frontend-Bundle gebacken.
  Optional `TILE_LAYER_URL_DARK`: Kachel-URL für die dunkle Fassung, ebenso gebacken;
  leer = die helle Karte bleibt auch dunkel.
- **Fassung in der Fußzeile:** `release.yml` übergibt dem Frontend-Image die kurze
  Commit-SHA als Build-Arg `VITE_APP_VERSION` („Fassung 1a2b3c4“). Damit zeigt die
  Fußzeile, welche SHA ausgerollt ist; kein Secret, keine Variable nötig.
- **Branch Protection: nicht verfügbar.** GitHub setzt Branch Protection und Rulesets
  in privaten Repositories erst mit einem bezahlten Plan durch. Ein Merge an einer
  roten PR-Prüfung vorbei ist deshalb möglich. **In Produktion kommt trotzdem nichts
  Ungeprüftes:** `release.yml` baut Images erst nach grünem `make test` auf `master`,
  und `deploy.yml` bricht ab, wenn es zur SHA kein Image gibt. Mit einem Upgrade:
  Regel auf `master`, Pflicht-Check **`Prüfung`** (der Job-Name, nicht der Dateiname).

### Eingeschränkter Deploy-Schlüssel

In `/home/deploy/.ssh/authorized_keys`:

```
command="/srv/raildashboard/prod.sh",no-pty,no-agent-forwarding,no-port-forwarding,no-X11-forwarding ssh-ed25519 AAAA… github-actions-deploy
```

**Ohne Interpolation.** `prod.sh` liest `SSH_ORIGINAL_COMMAND` selbst, nimmt das letzte
Wort und verlangt eine vollständige Commit-SHA (`^[0-9a-f]{40}$`); alles andere endet
mit Rückgabewert 2, bevor irgendetwas passiert. Bis zur Umstellung trug der Schlüssel
**kein** erzwungenes Kommando: die Pipeline rief `mkdir`, `scp` und `chmod` frei auf.
Dateien kommen deshalb nicht mehr per Pipeline auf den Server, sondern von Hand
(`docs/uebergabe-deploy.md`, Schritt 5).

### GHCR-Zugriff des Servers

Das Repo ist privat, also sind auch die Images privat. Einmalig auf dem Server:

```bash
# als Benutzer deploy; der Token wird verdeckt abgefragt
read -rs -p "Token: " GHCR_PAT; echo
printf '%s' "$GHCR_PAT" | docker login ghcr.io -u <github-user> --password-stdin
unset GHCR_PAT
```

- Es muss ein **classic** Token mit `read:packages` sein. Fine-grained Tokens nimmt
  GHCR nicht an; `docker login` endet dann mit `denied`.
- **Der Token läuft ab.** Danach scheitert jeder Deploy beim Pull. Am 07.10.2026 ist
  der Release v0.0.15 genau daran gescheitert (`denied: denied`). Ablaufdatum notieren.
- Fehlt oder verfällt der Login, bricht `prod.sh` beim Pull ab, **bevor** es die
  `.env` anfasst; der laufende Stand bleibt unberührt.
- Früher meldete `deploy.sh` den Server bei jedem Lauf mit einem Token aus den
  GitHub-Secrets an, der dabei in der Befehlszeile stand. Das entfällt.

## Healthcheck

- `GET /healthz` (Backend, über den Container-nginx als `location = /healthz`
  durchgereicht) liefert `200` nur, wenn
  - die Datenbank erreichbar ist,
  - eine vollständige `Project`-Zeile ladbar ist (alle gemappten Spalten existieren —
    `SELECT 1` bliebe grün, wenn Schema und Code nicht zusammenpassen),
  - `SESSION_SECRET_KEY` gesetzt und kein Platzhalter aus `.env.prod.example` ist,
  - `UPLOAD_DIR`, `IMPORT_STAGING_DIR`, `INFRAPLAN_PDF_DIR` und `CONDITION_PDF_DIR` beschreibbar sind;

  sonst `503` mit Problemliste. `/api/v1/health` bleibt als reine Erreichbarkeitsprobe.
- Ohne die `location = /healthz` im Container-nginx beantwortete der SPA-Fallback den
  Pfad mit `index.html` und `200` — der Außen-Check wäre bei totem Backend grün.
- `prod.sh` wartet darauf (180 s, inklusive Backup und Migration) und rollt bei
  Misserfolg auf den vorherigen SHA zurück.
- Extern: `https://dashboard.schienengruen.de/healthz`. `deploy.yml` ruft sie nach dem
  Ausrollen auf. Der Container-Healthcheck sieht den Host-nginx nicht; zeigt der ins
  Leere, wäre der Deploy sonst grün bei einer toten Seite. Dieser Schritt rollt nicht
  zurück, er macht den Lauf rot.

## Backup & Restore

1. **Vor jeder Migration** zieht der One-shot-Dienst `backup` (`docker/db/backup.sh`,
   im db-Image) einen `pg_dump -Fc` nach `backups/pre-migrate_<zeit>_<sha12>.dump`.
   Das Backend — dessen Entrypoint `alembic upgrade head` fährt — startet erst, wenn
   `backup` mit 0 endete (`depends_on: condition: service_completed_successfully`).
   Kein Backup, kein Update. Retention: die neuesten `BACKUP_KEEP` (Default 10)
   `pre-migrate_*`-Dumps; andere Dateien in `backups/` bleiben unberührt.
   Der Dienst sitzt im Stack, damit er auch bei einem `docker compose up -d` von Hand
   greift, und im db-Image, damit `pg_dump` exakt zur Server-Version passt.
   **Scheitert das Backup**, endet `up` mit Fehler — Compose hat den alten
   Backend-Container zu diesem Zeitpunkt aber schon ersetzt. `prod.sh` rollt dann
   zurück, und zwar mit `BACKUP_SKIP=1`: der Rückweg braucht keinen neuen Dump
   (entweder lief keine Migration, oder der Dump vom Vorwärtslauf liegt schon da),
   und ein dauerhaft scheiterndes Backup (Platte voll) hielte sonst auch den
   vorherigen Stand unten. Mit echtem Docker durchgespielt (PR-Beschreibung).
   Bei einer **frischen** Datenbank kann der allererste Lauf scheitern, weil Postgres
   während `initdb` kurz bereit meldet und dann neu startet; ein zweites `up` geht durch.
2. **Nächtlich um 04:05** sichert `/root/create_backup.sh` (root-Crontab) den Host nach
   **Borg** (Log `/var/log/borg/backup.log`):
   - vorher `docker exec raildashboard-db-1 pg_dump … | gzip` nach
     `/srv/db_dumps/raildashboard.sql.gz`,
   - dann stoppt es **alle** laufenden Container, archiviert `/root`, `/srv`, `/home`,
     `/etc`, `/var/lib/docker/volumes/raildashboard_pgdata`,
     `/var/lib/docker/volumes/raildashboard_uploads` (und `streckeninfo_daten`) und
     startet die zuvor laufenden Container wieder.

   `/srv` enthält `/srv/raildashboard/backups/`, die `pre-migrate_*`-Dumps landen also
   mit im Archiv. Das `uploads`-Volume (Textanhänge) steckt nicht im Pre-Migrate-Dump,
   wohl aber seit dem 10.10.2026 im Borg-Lauf (vorher fehlte es dort).

   **Daran hängen die Container-Namen.** Backup-Skript (`raildashboard-db-1`),
   `/root/check_containers.sh` mit `/root/expected_containers.txt` (frontend, backend,
   worker, db, redis, graphhopper; `scheduler` kommt mit #340 als Handschritt dazu,
   `docs/uebergabe-deploy.md`) und `/root/monitored_software.yaml` (`raildashboard-redis-1`)
   sprechen die Container mit Namen an. `compose.yaml` setzt deshalb
   `name: raildashboard`; Projektname oder Dienstnamen nicht ändern, ohne diese drei
   Stellen mitzuziehen. Der One-shot `raildashboard-backup-1` steht nach jedem Lauf auf
   `exited`; er ist dort nicht eingetragen und darf es auch nicht werden.

   **Nicht gegen 04:05 ausrollen**: in diesem Fenster sind alle Container gestoppt.
   Die zeitgesteuerten Abrufe des `scheduler` (02:10, 02:40, montags 02:50, 03:10)
   liegen alle davor; ein Termin, der in einen Stopp fiele, wird nicht nachgeholt
   (`docs/features/feature-routine-abrufe.md`).

**Besitz des `uploads`-Volumes.** Das Backend läuft als `appuser` (UID 1000) und braucht
Schreibrecht auf `/app/uploads`. Ein Volume, das angelegt wurde, bevor das Image das
Verzeichnis mitbrachte, gehört `root` — so war es auf vmd92747 bis zum 11.10.2026, und
weder Textanhänge noch (ab v0.0.15) PDF-Importe hätten funktioniert. Seitdem bringt das
Image `/app/uploads` mit `appuser` als Besitzer mit; ein bestehendes Volume behält aber
seinen Besitz. Korrektur von Hand (als `deploy`, ohne sudo):

```bash
docker run --rm --user 0 --entrypoint chown -v raildashboard_uploads:/app/uploads \
    ghcr.io/jonasprade/raildashboard-backend:<sha> 1000:1000 /app/uploads
```

**Restore** (als `deploy`, nach jeder Änderung am Backup-Mechanismus erneut testen):

```bash
cd /srv/raildashboard
docker compose stop frontend worker backend
docker compose exec -T db pg_restore -U raildashboard -d raildashboard \
    --clean --if-exists --single-transaction < backups/pre-migrate_<zeit>_<sha12>.dump
./prod.sh <sha>          # Code-Stand passend zur DB
```

Ein **Image-Rollback rollt nur den Code zurück, nicht die Datenbank.** Nach einem
automatischen Rollback wegen fehlgeschlagener Migration prüfen, ob die Migration
Teiländerungen hinterlassen hat — dann zusätzlich den Dump von direkt davor einspielen.

Damit ein Rollback **nach** einer gelaufenen Migration überhaupt hochkommt, prüft der
Backend-Entrypoint vor `alembic upgrade head`, ob die Datenbank auf einer Revision
steht, die der Code nicht kennt (`apps/backend/scripts/db_ahead.py`). Dann ist sie
weiter als der Code, und die Migration wird übersprungen; ohne diese Weiche bräche das
ältere Image an der unbekannten Revision ab. Das greift erst für Images, die diese
Prüfung enthalten. Und es trägt nur, solange Migrationen rückwärtskompatibel sind
(Expand/Contract): eine Migration, die eine Spalte löscht, die der ältere Code noch
mappt, macht dessen `/healthz` rot (`schema`) — dann hilft nur der Restore.

## Rollback

Actions → deploy → Run workflow, frühere SHA eintragen. Jeder Commit auf `master` liegt
unveränderlich in GHCR. Deshalb nie über `latest` ausrollen — der SHA ist der Rückweg.

Der älteste SHA, der so erreichbar ist, ist
`76345cd182d430eae235769b75cb6eb520b74c9f` (Merge der Umstellung, erster Deploy über den
Knopf am 11.10.2026, [Lauf 38138141196](https://github.com/JonasPrade/raildashboard/actions/runs/38138141196)). Für ältere Stände gibt es in GHCR nur
Version-Tags (`v0.0.14` …), und `deploy.yml` lässt nur SHAs durch.

**Rückweg auf eine SHA ohne Scheduler** (vor #340): `prod.sh` tauscht nur `IMAGE_TAG`,
die `compose.yaml` auf dem Server bleibt. Der `scheduler`-Container startet dann mit dem
älteren Backend-Image, das keinen Zeitplan kennt, und tut nichts — harmlos; der nächste
Vorwärts-Deploy bringt den Zeitplan zurück. Die Migration `20261101001` ist reines
Expand, der ältere Code läuft auf ihr weiter. Auf dem Server ist
v0.0.14 zusätzlich lokal auf seine Commit-SHA `2e85d736181b5559d7a0f2b87581b2bf98d04fce`
getaggt; erreichbar ist das nur von Hand mit `./prod.sh 2e85d73…`, nicht über den Knopf.

**Rückweg hinter #364 (Routing über geplante Gleise):** Das GraphHopper-Image ab #364
baut seinen Graph-Cache selbst neu, wenn die Routing-Konfiguration nicht passt
(Fingerabdruck in `/data/graph-cache.fingerprint`, `docker/graphhopper/docker-entrypoint.sh`).
Ältere Images kennen das nicht: Mit dem Cache des neuen Images startet ihr GraphHopper
nicht (unbekanntes Merkmal `railway_status`, unbekanntes Profil `rail_flex`). Nach einem
Rückweg auf eine SHA vor #364 deshalb den Cache von Hand löschen, die PBF bleibt:
`docker compose run --rm --entrypoint rm graphhopper -rf /data/graph-cache /data/graph-cache.fingerprint`,
dann `docker compose up -d graphhopper`. Backend und `/healthz` sind davon nicht betroffen,
nur das Routing. Der nächste Vorwärts-Deploy baut den Cache wieder von selbst.

**GraphHopper ohne apt (seit #374):** Das Image lädt die PBF mit `curl` statt `wget` und
installiert nichts mehr per apt; `wget` für den Healthcheck in `compose.yaml` bleibt im Image
(aus dem Basis-Image, sonst BusyBox). Ältere Images haben wget aus apt. `compose.yaml` bleibt
unverändert, Vor- und Rückweg brauchen keinen Handschritt.

**Rückweg auf eine SHA vor dem `PYTHONPATH`-Fix:** Die Skript-Befehle brauchen dort
`-e PYTHONPATH=/app` (Abschnitt „Wartungsskripte im Container“); Backend, Worker und
`/healthz` sind nicht betroffen.

**Achtung beim Rückweg auf v0.0.14:** Der erste Deploy fährt die Migration
`20260928001`, die `project.centroid` löscht. v0.0.14 mappt die Spalte noch, und sein
Entrypoint kennt `db_ahead.py` nicht. Ein Rückweg auf v0.0.14 nach dem ersten Deploy
braucht deshalb den Restore des Dumps von direkt davor (`backups/pre-migrate_…`).

## Konventionen für Änderungen (Definition of Done)

- [ ] `make test` ist grün (fährt auch die Image-Builds, also: Build gelingt allein aus dem Repo).
- [ ] `compose.yaml` referenziert GHCR-Images über `${IMAGE_TAG}`, kein `build:`.
- [ ] Neue Konfiguration in `.env.prod.example`; neue Pflicht-Felder in `Settings`
      zusätzlich mit Default in `apps/backend/tests/conftest.py`.
- [ ] `/healthz` deckt neue Pflicht-Abhängigkeiten mit ab.
- [ ] Neue Skripte unter `apps/backend/scripts/` starten im Runtime-Image ohne Zusatz
      (Stufe `scripts-check`, `apps/backend/check_scripts.py`): `if __name__ == "__main__":`-Schutz
      und Importe über `dashboard_backend`, kein eigener `sys.path`-Eingriff nötig.
- [ ] Migrationen: Alembic, rückwärtskompatibel (Expand/Contract). Spalten erst im
      Release **nach** dem löschen, ab dem der Code sie nicht mehr mappt.
- [ ] Kein Zustand im Containerlayer (Uploads/DB/Backups → Volumes bzw. `backups/`).
- [ ] `CHANGELOG.md` ergänzt.
- [ ] `apps/backend/requirements.txt` bleibt exakt (`==`) gepinnt.
- [ ] Bei Änderungen am Deploy-Ablauf: diese Datei und `docs/production_setup.md`
      aktualisieren.
