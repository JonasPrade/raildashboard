# Feature: MCP App „Geometrie-Prüfung“

**Status: Stufe 1 umgesetzt (2026-12-06, Branch `claude/mcp-app-geometrie-review`), Handtest offen.**
Teil von `feature-mcp-server.md`. Grundlage ist der Entwurf „Geometrie-Prüfung im
Schienendashboard“ (Vault-Notiz „MCP 2.0 Neue Ansichten“, 2026-12-02).

## Ziel

Fehler in Projektgeometrien (Sehnen, Lücken, Dubletten, falsche Endpunkte) sieht man auf
einer Karte, nicht in Zahlen. `check_geometry` liefert heute nur Text. Mit der
MCP-Erweiterung **Apps** (SEP-1865, `io.modelcontextprotocol/ui`) zeigt der Chat in Claude
Web und Claude Desktop eine Ansicht mit Karte und Befundliste. Eine vorgeschlagene
Korrektur erscheint dort als alt (grau) gegen neu (farbig); geschrieben wird erst, wenn
der Mensch auf „Übernehmen“ klickt.

Apps laufen in Claude Web und Desktop, **nicht in Claude Code**. Dort bekommen dieselben
Tools eine Textantwort.

## Abhängigkeit: OAuth

claude.ai Web und Desktop binden eigene Connectors nur über OAuth an. `/mcp` nimmt heute
nur API-Keys (`feature-mcp-server.md` → „Abgrenzung zu Authentik/OAuth“). Bis die
Authentik-Anbindung steht, lässt sich die App also nur mit einem Client testen, der den
Bearer-Header selbst setzt (z. B. der MCP-Inspector oder ein Entwickler-Connector).
Dieses Feature löst das nicht.

## Scope Stufe 1

**Drin:**

1. Lesende Ansicht: Befunde aus `check_geometry` und Karte der Projektgeometrie
   (eigener SVG-Renderer, keine Hintergrundkarte).
2. Gruppenansicht: Tabelle der Projekte einer Gruppe mit Befundzahl; Klick lädt das Projekt.
3. Vorschlag → Übernehmen / Verwerfen mit serverseitigem Vorschlagsspeicher.
4. Nach dem Übernehmen eine eigene Schaltfläche „Länge übernehmen“
   (`compute_project_length(apply=true)`), nicht automatisch.
5. Tests: pytest (Speicher, Ablauf, Konflikt, Rechte, Größe), Vertragstest (Protokoll),
   Vitest der HTML-App mit nachgebildeter Host-Brücke.

**Nicht drin (spätere Stufen):** Hintergrundkarte (Kacheln, MapLibre), Zeichnen in der
Karte, Vorschläge aus der App heraus (die App zeigt nur, was das Modell vorschlägt),
Tasks, OAuth.

## Tools

| Tool | Sichtbar für | Recht | Wirkung |
|---|---|---|---|
| `show_geometry_review(project_id \| project_group)` | Modell, App | `mcp.access` | lesend; öffnet die Ansicht |
| `geometry_review_get(project_id)` | nur App | `mcp.access` | lesend; Projektwechsel in der App |
| `geometry_propose(project_id, …)` | Modell, App | `project.edit` | legt einen Vorschlag an, schreibt **nicht** in die Geometrie |
| `geometry_apply(proposal_id)` | nur App | `project.edit` | schreibt den Vorschlag (Änderungsprotokoll) |
| `geometry_discard(proposal_id)` | nur App | `project.edit` | löscht den Vorschlag |

Alle tragen `_meta.ui.resourceUri = ui://raildashboard/geometry-review.html`. Die
Ressource wird mit MIME `text/html;profile=mcp-app` ausgeliefert, alles inline (HTML, CSS,
JS), keine Fremddomains.

**`show_geometry_review`** liefert `structuredContent`:

- Projekt: Kopf (id, Name, bearbeitbar, aus Unterprojekten zusammengesetzt, gespeicherte
  und berechnete Länge, km je Herkunft und Gleisart), `findings` und
  `unresolved_places` aus der Prüfung von `check_geometry`, `geojson` (vereinfacht, siehe
  „Größe“) und `bbox`.
- Gruppe: Kopf der Gruppe, `counts` je Befund, Liste der Projekte mit Befundzahl und
  Befundarten (ohne Geometrie).

Dazu immer ein Textergebnis mit den Befunden für das Modell und für Clients ohne Apps.

**`geometry_propose`** nimmt entweder die Parameter von `route_project_geometry`
(`waypoints`, `mode`, `add_stations`, `use_construction`, `use_proposed`,
`track_classes`, `bridge_gaps`) oder die von `edit_project_geometry` (`add_features`,
`add_operational_points`, `remove_feature_indices`, `replace`) und rechnet das Ergebnis
mit derselben Logik aus. Rückgabe: `proposal_id`, `expires_at`, Vorschlags-GeoJSON
(vereinfacht), bisherige Geometrie (vereinfacht), `deviation` (wie bei
`route_project_geometry`), Länge vorher/nachher, Warnungen.

## Vorschlagsspeicher

- Tabelle `mcp_geometry_proposals`: `id` (zufällig, 32 Hex-Zeichen), `project_id`,
  `user_id`, `api_key_id`, `base_hash`, `features` (vollständige Vorschlagsgeometrie),
  `route_feature` (bei Routing: die Route für `confirm_and_store`), `summary`,
  `created_at`, `expires_at`.
- **Ablauf 15 Minuten.** Abgelaufene Vorschläge werden beim nächsten Anlegen gelöscht
  und sind für `geometry_apply` wirkungslos.
- **`base_hash`** = SHA-256 der kanonischen JSON-Form der Features zum Zeitpunkt des
  Vorschlags. `geometry_apply` rechnet ihn neu; weicht er ab (jemand hat die Geometrie
  inzwischen geändert), bricht es mit Hinweis ab und löscht den Vorschlag.
- **Gebunden an den Nutzer.** Nur derselbe Nutzer kann übernehmen oder verwerfen; ein
  fremder, unbekannter oder abgelaufener Vorschlag gibt dieselbe Meldung („nicht
  gefunden oder abgelaufen“), damit sich IDs nicht erraten lassen.
- **Einmalig.** Übernehmen löscht den Vorschlag in derselben Transaktion; ein zweiter
  Klick schreibt nichts.
- Die `proposal_id` steht nur im `structuredContent`, nicht im Text: Das Modell soll den
  Vorschlag nicht selbst übernehmen.
- Übernehmen sperrt die Projektzeile (`SELECT … FOR UPDATE`), bevor der Hash verglichen
  wird; zwei Vorschläge auf derselben Grundlage können so nicht beide schreiben.
- Das Recht `project.edit` wird beim Übernehmen erneut geprüft (der Key kann inzwischen
  eingeschränkt sein). Nur-Lese-Keys können weder vorschlagen noch übernehmen.
- Geschrieben wird über `_write_geometry` (`mcp/tools/geometry.py`) mit
  Änderungsprotokoll; rücknehmbar mit `revert_project_change` bzw. im UI.

## Größe

- Koordinaten auf 5 Nachkommastellen (≈ 1 m) gerundet.
- Obergrenze **4 000 Stützpunkte** je Geometrie in der Antwort. Liegt sie darüber, wird
  mit wachsender Toleranz vereinfacht (Douglas-Peucker, Shapely) bis die Grenze hält;
  die Antwort meldet `simplified`, `vertices` und `vertices_original`. Gespeichert und
  geschrieben wird immer die volle Geometrie.

## Sicherheit

- Schreiben nur nach Klick: `geometry_apply` ist nur für die App sichtbar **und**
  serverseitig an einen vorher erzeugten, eigenen, nicht abgelaufenen Vorschlag
  gebunden. Ob Claude die Sichtbarkeit durchsetzt, ist nicht geprüft — die serverseitige
  Bindung trägt allein.
- Kein neuer Auth-Weg: Der Key des Connectors bleibt maßgeblich (`mcp.access`,
  `project.edit`, Scopes).
- CSP: `connectDomains` und `resourceDomains` leer. Alle Daten kommen über die Brücke.
  Die App nimmt Nachrichten nur von `window.parent` an.
- Die App rendert Texte aus den Daten (Projektnamen, Befunde) nur als Text, nie als HTML.

## Rückfall ohne Apps

Der Server ist zustandslos. Im Legacy-Pfad (Protokoll vor 2026-07-28) kennt er die
Fähigkeiten des Clients beim `tools/call` nicht, `client_supports_apps` meldet dann
`false`, auch wenn der Client Apps kann. Deshalb liefern die Tools **immer**
`structuredContent` und einen Text. `client_supports_apps` entscheidet nur über den
Text: ohne Apps die volle Befundliste mit Hinweis, wie man korrigiert; mit Apps eine
kurze Zusammenfassung.

## App (HTML)

- Datei `apps/backend/dashboard_backend/mcp/apps/geometry_review.html`, eine Datei,
  kein Build-Schritt, kein Framework.
- Brücke per `postMessage` (JSON-RPC 2.0): `ui/initialize` → `ui/notifications/initialized`;
  empfängt `ui/notifications/tool-input` und `ui/notifications/tool-result`; ruft
  `tools/call` für `geometry_review_get`, `geometry_apply`, `geometry_discard`,
  `compute_project_length`; meldet die Höhe mit `ui/notifications/size-changed` und nach
  Übernehmen/Verwerfen den neuen Stand mit `ui/update-model-context`.
- Karte: Web-Mercator, auf die bbox eingepasst, Linien nach Herkunft gefärbt
  (geroutet bestehend / im Bau / geplant, von Hand, hochgeladen, unbekannt), Punkte als
  Kreise. Befunde mit Koordinaten (Lücken) als Marker. Vorschlag: bisherige Geometrie
  grau, neue farbig.
- Befundliste rechts (auf schmalen Fenstern darunter), Klick hebt den Befund in der Karte
  hervor.
- Hell/dunkel nach `hostContext.theme`. Farben stehen als kleine Kopie der Tokens im
  `<style>` der App (siehe W4 unten); ein Vitest vergleicht sie mit `tokens.css`.
- Texte auf Deutsch.

## Entscheidungen (Widerspruchs-Check 2026-12-06)

Vom Agenten nach der Empfehlung umgesetzt, **Bestätigung durch den Nutzer steht aus**
(Entscheidungskarten EK-2026-528 bis EK-2026-532 im Vault, je W-Punkt eine in dieser Reihenfolge):

| # | Widerspruch | Umsetzung (Empfehlung) |
|---|---|---|
| W1 | `feature-mcp-server.md` schließt MCP-Resources aus (Out of scope; Skills-Entscheidung W2 „Ausschluss bleibt“) | Ausnahme nur für `ui://`-Ressourcen von Apps; Daten-Resources bleiben ausgeschlossen |
| W2 | Server zustandslos mit 2 Uvicorn-Workern; ein Vorschlag im Speicher eines Prozesses wäre im anderen unbekannt | Vorschläge in der Datenbank (neue Tabelle, Migration nur additiv) statt im Prozess oder in Redis |
| W3 | `client_supports_apps` meldet im zustandslosen Legacy-Pfad immer `false` | Immer `structuredContent` + Text; die Fähigkeit steuert nur den Text |
| W4 | Grundsatz „Farben nur aus `tokens.css`/`semanticColors.ts`“; die App läuft im Sandbox-iframe ohne Zugriff auf das Frontend | Kopie der nötigen Tokenwerte in der App, ein Vitest prüft Gleichheit mit `tokens.css` |
| W5 | Der Vitest der HTML-App braucht eine Datei aus `apps/backend` im Frontend-Prüfbild | Zusätzlicher Named Build-Context `mcp_apps` für `frontend-check` (wie `skills` beim Backend) |

## Tests

- pytest `tests/api/test_mcp_geometry_review.py`: Ansicht Projekt/Gruppe, Größenobergrenze,
  Vorschlag (Routing und Bearbeitung) schreibt nichts, Übernehmen schreibt mit
  Änderungsprotokoll und löscht den Vorschlag, zweites Übernehmen wirkungslos, Ablauf,
  Hash-Konflikt, unbekannte/fremde ID, fehlendes Recht, Nur-Lese-Key, Verwerfen.
- Vertragstest: `tools/list` mit `_meta.ui.resourceUri` und `visibility`;
  `resources/list`/`resources/read` auf die `ui://`-URI mit MIME
  `text/html;profile=mcp-app` und CSP; Text ohne Apps-Fähigkeit, kurzer Text mit.
- Vitest `apps/frontend/src/mcpApps/geometryReview.test.ts`: Host-Brücke nachgebildet;
  Initialisierung, leere Geometrie, Mehrfachlinie, Gruppenansicht, Übernehmen mit
  Konflikt, Verwerfen.

## Akzeptanzkriterien

- [x] `show_geometry_review` öffnet in einem Apps-Client die Ansicht und liefert
      ohne Apps eine brauchbare Textantwort.
- [x] Ohne Klick auf „Übernehmen“ ändert sich keine Geometrie.
- [x] Übernehmen schlägt bei geänderter Geometrie, abgelaufenem, fremdem oder
      unbekanntem Vorschlag fehl, ohne zu schreiben.
- [x] Nur-Lese-Keys und Nutzer ohne `project.edit` können nicht vorschlagen oder übernehmen.
- [ ] Handtest in Claude Desktop oder Web (nach OAuth) bestätigt Brücke, Karte und
      Übernehmen.
