# Feature: EBA-Planfeststellungsverfahren (nächtlicher Abruf, Änderungen, Archiv)

**Status:** Stufe 1 (Abruf und Änderungsprotokoll) und Stufe 2 (Zuordnung) umgesetzt,
Stufe 4 (Archiv als Mischform) umgesetzt, aber bis zur Klärung von H1 und H2
abgeschaltet, Stufe 3 offen. Von Jonas am
2026-12-25 beauftragt: Verknüpfung der Verfahren mit Projekten, nächtliches Verfolgen der
Änderungen und Prüfung, ob die Unterlagen gesichert werden sollen. Den Umfang des Archivs (A1) hat
Jonas am selben Tag entschieden.

## Ziel

Das Dashboard kennt zu jedem Projekt die laufenden und abgeschlossenen Verfahren des
Eisenbahn-Bundesamts (EBA), zeigt Einwendungsfristen, bevor sie ablaufen, und hält fest, was sich
wann geändert hat. Wichtige Unterlagen gehen nicht verloren, wenn das EBA sie offline nimmt.

Beispiel: Beim Ausbau Lübeck–Schwerin (Projekt 1462) stand die Planfeststellung am 2026-12-25 auf
`OFFEN` ohne Link, obwohl für den PFA 3 (V-E100837) bis 11.01.2027 Einwendungen möglich sind.

## Scope

**In scope**

1. Nächtlicher Abruf der EBA-Verfahren aus dem Antrags- und Beteiligungsportal des Bundes.
2. Zuordnung Verfahren ↔ Projekt: vorgeschlagen, von einem Menschen bestätigt.
3. Änderungsprotokoll je Verfahren (Status, Frist, Dokumente neu oder verschwunden).
4. Quelle `EBA` für die PF-Spur des Planungsstands, erst nach Bestätigung.
5. Archiv ausgewählter Unterlagen, nur für angemeldete Nutzer (Umfang: A1).

**Nicht in scope**

- Verfahren der Länder (z. B. nichtbundeseigene Bahnen, Straßen- und Stadtbahnen).
- Benachrichtigung per Mail. Die Änderungsliste ist über Admin-Seite und MCP abrufbar.
- Texterkennung bei Scans und Volltextsuche über Planunterlagen.
- Projektwebsites der DB. Mögliche zweite Stufe: changedetection.io meldet Änderungen per
  Webhook in dieselbe Hinweisliste.

## Quelle

`https://beteiligung.bund.de`, Vorhabensuche mit `art=EBA`. Geprüft am 2026-12-25:

| Seite | Inhalt | Anmerkung |
|---|---|---|
| Liste (ein Abruf) | alle 674 Verfahren: ID `V-E…`, Titel, Ort, Status, veröffentlicht, aktualisiert | Die drei Status einzeln angeben (`laufend`, `oeffentlichkeitsbeteiligung_moeglich`, `abgeschlossen`); `status=alle` liefert nichts. |
| `Details/Vorhaben.html?id=V-E…` | Strecke mit km, Vorhabenträgerin, Behörde, Dokumente nach Art mit Größe | Art steht im Pfad: `/download/p/<id>/<dokumentart>/<datei>` |
| `Details/Beteiligung.html?id=V-E…&idb=B-E…-01` | letzter Tag für Einwendungen, Planunterlagen | nur während der Beteiligung |

- Serverseitiges HTML, kein Browser nötig. Weder API noch RSS gefunden, der Parser hängt also am
  Seitenaufbau.
- `robots.txt` erlaubt die Pfade und nennt 30 s Abstand. `/DE/Service/` ist gesperrt und wurde nicht
  gelesen: Die Nutzungshinweise des Portals muss ein Mensch prüfen (H2).
- Im Dezember 2026 wurden 43 Verfahren aktualisiert, also rund zwei am Tag.
- `www.eba.bund.de` sperrt automatische Abrufe (Captcha) und wird nicht verwendet.

### Der Status allein sagt zu wenig

In 21 geprüften Verfahren (gezielte und zufällige Auswahl):

- „Abgeschlossen“ umfasst Planfeststellungsbeschluss (V-E101886), Plangenehmigung (V-E100980),
  Planverzicht (V-E101482) und Ablehnung (V-E100969, Wallauer Spange, danach neu als V-E101434).
- „Laufend“ kann schon einen Beschluss haben (V-E100004 Neuwied, V-E100609 Kiel–Lübeck).
- Viele Verfahren sind Planänderungen nach einem Beschluss.

Maßgeblich ist deshalb die **Dokumentart**, nicht der Status.

## Datenmodell

| Tabelle | Inhalt |
|---|---|
| `eba_procedure` | `vorhaben_id` (unique), Titel, Ort, Beschreibung, Strecke/km, Behörde, URL, `status_raw`, `published_date`, `portal_updated_date`, `objection_deadline`, `outcome` (siehe unten), `is_plan_change`, `no_project`, `first_seen_at`, `last_seen_at`, `missing_since` |
| `eba_procedure_project` | n:m Verfahren ↔ Projekt: `suggested_by`, `confirmed`, `is_partial` (Verfahren deckt nur einen Teil des Projekts ab) |
| `eba_procedure_event` | Änderungsprotokoll: `kind`, `old_value`, `new_value`, `detected_at` |
| `eba_document` | Art, Dateiname, URL, Größe, `first_seen_at`, `last_seen_at`, `missing_since`; bei Archivierung `stored_path`, `sha256`, `stored_at` |

`outcome`: `BESCHLUSS`, `PLANGENEHMIGUNG`, `PLANVERZICHT`, `ABGELEHNT` oder leer. Erkennt der Parser die
Dokumentart nicht, bleibt das Feld leer und das Verfahren erscheint im Prüfstapel.

Neue Tabellen und ein neuer Wert in `SourceType` sind reine Erweiterungen (expand), ein Rollback
bleibt möglich. Die Tabellen gehören in `auto_recompute` (Quelle der Ableitung) und in das
Zusammenführen von Projekten (`feature-project-merge.md`).

## Nächtlicher Abruf

- Neuer Eintrag in `ROUTINE_JOBS`: Job `eba`, täglich **02:10**, Laufnachweis in `routine_job_run`,
  Sperre, Wiederholungen und `ROUTINE_JOBS_ENABLED` wie in `feature-routine-abrufe.md`.
- Ein Abruf der Liste. Einzelseiten nur für neue oder geänderte Verfahren, die einem Projekt
  zugeordnet oder vorgeschlagen sind, und für Verfahren mit laufender Beteiligung.
- 30 s Abstand, höchstens 50 Seiten je Nacht (rund 25 min). Der Rest folgt in der nächsten Nacht.
  Der erste Aufbau verteilt sich so über einige Nächte.
- Einzelseiten zugeordneter, nicht abgeschlossener Verfahren werden zusätzlich wöchentlich gelesen.
  Ob das Portal „aktualisiert“ auch setzt, wenn Unterlagen entfernt werden, ist nicht geprüft.
- **Schutz vor Fehlalarm:** Liefert die Liste über 20 % weniger Verfahren als beim letzten Lauf oder
  fehlen Pflichtfelder, endet der Lauf mit `error`, und nichts wird als verschwunden markiert.

### Erfasste Änderungen

Neues Verfahren, Statuswechsel, Beteiligung eröffnet, Frist geändert, Dokument neu, Dokument
verschwunden, Entscheidung erkannt, Verfahren verschwunden. Der erste Lauf erzeugt keine Ereignisse.

## Zuordnung zu Projekten

Der Bauportal-Matcher reicht hier nicht. Test mit 674 Titeln gegen 1.600 Projekte: 4 `sicher`,
8 `pruefen`, 662 `keins`. 109 Titel nennen dagegen Begriffe wie ABS, NBS, PFA oder S-Bahn. Die übrigen
sind meist einzelne Anlagen (Bahnübergang, Brücke) ohne eigenes Projekt.

1. **Erstzuordnung per MCP:** Ein Skill nach dem Muster `gvfg-nacharbeit` schlägt Projekte vor.
2. **Mensch bestätigt** im Prüfstapel. Ohne Bestätigung keine Wirkung auf den Planungsstand.
3. Danach hält die `vorhaben_id` die Zuordnung. Neue Verfahren landen im Prüfstapel.

Zugeordnet wird dem passenden PFA-Unterprojekt. Gibt es keines, dem Projekt selbst mit `is_partial`.

### Stand Stufe 1

Zuordnungen gibt es noch nicht. Deshalb werden die Einzelseiten so gelesen:

- jede Nacht die Verfahren mit offener Beteiligung (Frist, Planunterlagen),
- dazu alle, die in der Liste neu oder geändert sind.
- Der erste Lauf liest nur die offenen Beteiligungen. Ein abgeschlossenes Verfahren bekommt seine
  Dokumente und sein Ergebnis erst, wenn das Portal es als geändert meldet. Die Stufe 2 liest
  zugeordnete Verfahren nach.
- Unterlagen, die ohne Änderungsdatum verschwinden, fallen erst mit dem wöchentlichen Lesen
  zugeordneter Verfahren auf (Stufe 2).
- Eine Ablehnung ist nur am Dateinamen der Bekanntmachung erkennbar.
- Code: `services/eba_portal.py` (Parser), `services/eba_sync.py` (Änderungen), `tasks/eba.py`.

### Stand Stufe 2

- Vorschläge kommen nur über MCP (`propose_eba_assignment`, Skill `eba-zuordnung`); der Server
  rechnet keine eigenen.
- MCP schlägt vor, bestätigt aber nicht und ändert keine bestätigte Zuordnung. Eine auf der
  Admin-Seite von Hand gewählte Zuordnung ist sofort bestätigt.
- Zugeordnete, nicht abgeschlossene Verfahren werden wöchentlich nachgelesen; noch nie gelesene
  zugeordnete Verfahren in der nächsten Nacht.
- Code: `crud/eba.py`, `mcp/tools/eba.py`, Karte `EbaSection.tsx`.

## Wirkung auf den Planungsstand

Nur bestätigte Zuordnungen, nur die PF-Spur, Quelle `EBA`:

| Befund | Beitrag |
|---|---|
| Beschluss oder Plangenehmigung, Verfahren deckt das Projekt ab | `ABGESCHLOSSEN` |
| Beschluss oder Plangenehmigung mit `is_partial` | `LAEUFT` |
| Verfahren läuft ohne Entscheidung | `LAEUFT` |
| Ablehnung, Planverzicht | kein Beitrag, nur Ereignis |
| Planänderung (`is_plan_change`) | kein Beitrag, nur Ereignis |

- `pf_text`, `pf_date`, `pf_links` und der Override bleiben redaktionell. Der Abruf schreibt sie nie.
- Ein Beschlussdatum liefert das Portal nicht als Feld, nur das Veröffentlichungsdatum. Es wird nicht
  als PFB-Datum in den Zeitstrahl übernommen (vgl. #313).
- Vorschlag für die Glaubwürdigkeit: 0,85, weil die Angabe von der zuständigen Behörde stammt.

## Oberfläche und Zugriff

- **`/admin/eba-verfahren`:** Prüfstapel wie beim Bauportal und Liste der letzten Änderungen.
- **Projektseite, Abschnitt Planungsstand:** Verfahren mit Status, Frist und Link zum Portal; bei
  Oberprojekten auch die der Unterprojekte. Öffentlich sichtbar.
- **MCP:** Verfahren lesen, zuordnen, „Änderungen seit Datum“ (auch für den Newsletter). Kein Abruf
  der Verfahren über MCP, wie bei den anderen Routinejobs. Das Archivieren eines einzelnen Verfahrens
  darf dagegen über MCP angestoßen werden (Stufe 4).
- Schreiben mit dem Recht `progress.edit`.

## Archiv der Unterlagen

### Befund: Unterlagen verschwinden

- **NBS Frankfurt–Mannheim, PFA 1 (V-E100025):** im Juni 2026 veröffentlicht, Verfahren läuft noch. Auf
  der Vorhabenseite steht nur noch eine PDF-Datei zum Protokoll (84,5 KB), die Beteiligungsseite meldet
  „nicht verfügbar“. Zwei Dateien zum Erörterungstermin, die Suchmaschinen noch kennen, antworten mit 404.
  Auch alte Direktlinks helfen also nicht.
- Drei von 18 Verfahren, deren Dokumente einzeln geprüft wurden, haben kein Dokument mehr oder hatten nie eines (V-E100191,
  V-E100395, V-E100506). Welches von beidem, lässt sich im Nachhinein nicht feststellen.
- Andere bleiben länger stehen, etwa V-E100009 aus dem November 2025 mit 365 MB. Verlass ist darauf nicht.
- Rechtlich ist die dauerhafte Bereitstellung nicht vorgesehen: ein Monat Auslegung (§ 73 VwVfG), der
  Beschluss zwei Wochen und im Internet in der Regel bis zum Ende der Rechtsbehelfsfrist
  (§§ 27b, 74 VwVfG).

### Größen

| Art | Größe in der Stichprobe |
|---|---|
| Bekanntmachung | 25 bis 230 KB |
| Beschluss | 0,2 bis 1,7 MB |
| Planunterlagen (ZIP) | 51 MB (Horb) bis rund 4,1 GB (Karlsruhe–Basel PFA 7.3) |

Bekanntmachung und Beschluss von 100 Verfahren brauchen damit höchstens etwa 200 MB. Planunterlagen
aller zugeordneten Verfahren könnten dagegen einen zweistelligen GB-Bereich oder mehr erreichen.

### A1: Umfang (entschieden von Jonas am 2026-12-25: Option a)

Bekanntmachung und Beschluss werden für jedes bestätigt zugeordnete Verfahren automatisch gesichert,
Planunterlagen nur für Projekte, für die ein Mensch das auswählt.

| Option | Folge |
|---|---|
| **a) Kleine Dokumente immer, Planunterlagen je Projekt auf Knopfdruck (gewählt)** | Beschlüsse sind sicher, der Speicher bleibt beherrschbar. Wer den Knopf vergisst, verliert die Unterlagen; ein Hinweis 14 Tage vor Fristende mildert das. |
| b) Alles für zugeordnete Projekte | Nichts geht verloren, aber großer und schwer planbarer Speicher, auch im Backup. |
| c) Nur Bekanntmachung und Beschluss | Kaum Aufwand, Planunterlagen sind nach der Auslegung weg. |
| d) Kein Archiv | Nur Links, die ins Leere laufen können. |

### A2: Speicherform (entschieden von Jonas am 2026-12-27)

Große Planunterlagen werden als **Mischform** gespeichert: ein Skript auf dem Server zerlegt sie, ein
LLM sieht sich über MCP die auffälligen Seiten an und korrigiert. Getestet an den Verfahren Horb,
Neuwied und Lübeck–Schwerin: Der Erläuterungsbericht Neuwied braucht so 0,8 MB statt 2,0 MB
(verkleinertes PDF: 1,0 MB); 514 von 7.132 Seiten hätten Ansehen gebraucht.

| Teil | Form |
|---|---|
| Text und Tabellen | Markdown je Seite |
| Abbildungen und Fotos | JPG (150 dpi, Qualität 75) mit kurzer Beschreibung |
| Pläne (Großformat) | einzelne PDF-Seite, Rasterbilder auf 150 dpi verkleinert, Zeichnung bleibt Vektor |
| Bekanntmachung und Beschluss | unverändert als Original |

- **Auffällig** ist eine Seite mit Abbildung, ein Plan, eine Seite mit weniger als 200 Zeichen oder eine
  Tabelle mit lückenhaftem Kopf.
- Die Ausgangsdatei einer zerlegten Unterlage bleibt nur, bis alle auffälligen Seiten geprüft sind, und
  wird dann gelöscht. Ohne Original ist eine zerlegte Unterlage kein Beweisstück mehr.
- Ohne die Angabe, welche Dateien gewünscht sind, wird aus einer Planunterlage nur der
  Erläuterungsbericht zerlegt. Welche Angaben das Dashboard aus den Unterlagen braucht, ist offen (O2);
  weitere Dateien lassen sich je Verfahren wählen.
- ZIP-Dateien werden nur zum Zerlegen gelesen und nicht aufbewahrt. Dateinamen aus dem ZIP werden nie
  als Pfad verwendet, je Datei gilt eine Obergrenze für die entpackte Größe.

### Ablage

- Unterordner `eba/` im Upload-Volume (`EBA_ARCHIVE_DIR`). `sha256` belegt bei Originalen, dass eine
  Datei unverändert ist.
- Obergrenze `EBA_ARCHIVE_MAX_GB`, **Voreinstellung 0 = Archiv aus**. Eingeschaltet wird es erst, wenn
  H1 und H2 geklärt sind. Ist die Grenze erreicht, wird nichts gelöscht, sondern der Auftrag meldet es.
- Das Upload-Volume liegt in der nächtlichen Borg-Sicherung und in den lokalen Sicherungen.
- Große Dateien lädt ein eigener Task, gestreamt auf die Platte und nicht innerhalb des Nachtlaufs.

### Ablauf

- Der Nachtlauf stößt für bestätigt zugeordnete Verfahren das Sichern von Bekanntmachung und Beschluss an.
- Planunterlagen: MCP `archive_eba_documents` (oder später ein Knopf) für ein bestätigt zugeordnetes
  Verfahren.
- Prüfen: `get_eba_archive`, `get_eba_archive_page`, `correct_eba_archive_page`, Skill `eba-archiv`.
- Lesen: nur angemeldet mit `progress.edit`, über MCP oder als ZIP über
  `GET /api/v1/eba/procedures/{vorhaben_id}/archive`. Eine Oberfläche dafür fehlt noch.
- Löschen: `DELETE /api/v1/eba/archive/{file_id}` entfernt eine Datei; sie wird nicht erneut geholt.

### Recht (eigene Einschätzung, keine Rechtsberatung)

- **Öffentlich zeigen: nur Metadaten und den Link zum Portal.** Planunterlagen und Gutachten sind
  regelmäßig keine amtlichen Werke. Der BGH hat das für eine in der Bauleitplanung veröffentlichte
  private Stellungnahme entschieden (I ZR 59/19, 21.01.2021). Beschluss und Bekanntmachung dürften
  dagegen unter § 5 UrhG fallen.
- **Interne Kopie: vertretbar, aber nicht gesichert.** § 53 Abs. 2 UrhG (eigenes Archiv) verlangt ein
  eigenes Werkstück als Vorlage, § 44b (Text und Data Mining) erlaubt die Kopie nur, solange sie dafür
  nötig ist. Das ist vor dem Archivieren von Planunterlagen zu klären (H2).
- **Personenbezogene Daten** können enthalten sein, etwa Eigentümer im Grunderwerbsverzeichnis. Daher
  Zugriff nur angemeldet mit eigenem Recht, keine Volltextsuche, Löschen je Datei möglich.

## Prüfung auf Widersprüche (2026-12-25)

Geprüft: Grundsätze in `docs/architecture.md`, `feature-routine-abrufe.md`,
`feature-bauportal-matching.md`, `feature-project-progress.md`, `feature-project-timeline.md`,
`feature-mcp-server.md`, `feature-vib-import.md`, `feature-project-merge.md`, die Ableitung im Code und die
Titel der offenen Issues.

- **W1:** `feature-routine-abrufe.md` schloss weitere Quellen aus. Mit dem Auftrag vom 2026-12-25 für
  diese Quelle ersetzt, dort datiert vermerkt.
- Sonst kein Konflikt. Der VIB nennt das PFB-Datum, das Portal den Verfahrensstand. Auf der PF-Spur gilt
  der am weitesten fortgeschrittene glaubwürdige Stand, beide Quellen ergänzen sich also.

## Prüfung auf Widersprüche zu Stufe 4 (2026-12-27)

Mit A2 überholt und hier angepasst: „Auswertung der Planunterlagen nicht in scope“ (jetzt Text je Seite,
weiter keine Volltextsuche), „ZIP-Dateien werden nicht entpackt“ und „Kein Abruf über MCP“ (gilt weiter
für den Verfahrensabruf). Die Zugriffsregel (nur angemeldet, keine Volltextsuche wegen
personenbezogener Daten) bleibt.

## Offene Punkte

| # | Punkt | Empfehlung |
|---|---|---|
| O2 | Welche Angaben braucht das Dashboard aus den Unterlagen, und welche Dateien sollen je Verfahren ins Archiv? | Erläuterungsbericht, Bekanntmachung, Beschluss; Pläne auf Wunsch. |
| O1 | Soll ein laufendes Verfahren auch die Hauptphase auf Genehmigungsplanung heben? | Zunächst nein, erst Datenqualität der PF-Spur ansehen. |
| H1 | Freier Speicher auf dem Server und Größe des Borg-Ziels (`df -h`) | vor der Archiv-Stufe, durch Jonas |
| H2 | Nutzungshinweise des Portals und Urheberrecht der internen Kopie | vor der Archiv-Stufe, durch Jonas |

## Umsetzung in Stufen

1. **Abruf und Änderungsprotokoll:** Tabellen, Parser mit gespeicherten Testseiten, Nachtjob, Admin-Liste.
2. **Zuordnung:** Prüfstapel, MCP-Tools, Skill, Anzeige auf der Projektseite.
3. **Planungsstand:** Quelle `EBA` auf der PF-Spur.
4. **Archiv** im Umfang von A1 in der Form von A2; eingeschaltet erst nach Klärung von H1 und H2.

Stufe 1 bis 3 hängen nicht am Archiv.

## Akzeptanzkriterien

- [ ] Zwei Läufe ohne Änderung im Portal erzeugen keine Ereignisse.
- [ ] Neues Verfahren, Statuswechsel, geänderte Frist und verschwundenes Dokument erzeugen je genau ein Ereignis.
- [ ] Eine stark gekürzte oder leere Liste führt zu `error` und markiert nichts als verschwunden.
- [ ] Zwischen zwei Anfragen liegen mindestens 30 s, je Nacht höchstens 50 Seiten.
- [ ] Unbestätigte Zuordnungen, Ablehnung, Planverzicht und Planänderung ändern den Planungsstand nicht.
- [ ] Ein „laufendes“ Verfahren mit Beschlussdokument zählt als entschieden.
- [ ] `pf_text`, `pf_date`, `pf_links` und Overrides bleiben unverändert.
- [ ] Bekanntmachung und Beschluss bestätigter Verfahren liegen nach dem nächsten Lauf im Archiv, Planunterlagen nur nach Auswahl.
- [ ] Archivierte Dateien sind ohne Anmeldung nicht abrufbar.
- [ ] Zeitplan-Tabellen in `feature-routine-abrufe.md` und `docs/production_setup.md` sind nachgezogen.
