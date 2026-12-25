export type FeatureHighlight = {
    title: string;
    description: string;
    details?: string[];
};

export type WorkflowStep = {
    title: string;
    steps: string[];
};

export const featureHighlights: FeatureHighlight[] = [
    {
        title: "Smartphone-taugliche Oberfläche",
        description:
            "Alle Ansichten sind für Bildschirme ab 360 px ausgelegt: Die Seite selbst lässt sich nie seitwärts schieben," +
            " Tabellen erscheinen auf dem Telefon als Karten, Dialoge und Seitenleisten nutzen die volle Breite.",
        details: [
            "Breakpoints: < 768 px = Telefon (einspaltig, Bottom-Sheets), < 992 px = Telefon/kleines Tablet (Burger-Navigation, gestapelte Filter)",
            "Karte füllt auf dem Telefon den sichtbaren Bereich; Suche liegt als schmaler Streifen darüber, alle weiteren Einstellungen im Bottom-Sheet („Karte einstellen“)",
            "Wahlkreis-Panel erscheint auf dem Telefon als Bottom-Sheet statt als fixe Seitenleiste",
            "Projektdetail: Aktionen im ⋮-Menü, Detailzeilen als Label/Wert untereinander, Karte in kompakter Höhe",
            "Eingabefelder rendern auf dem Telefon mit 16 px, damit iOS Safari beim Fokus nicht in die Seite zoomt",
            "Plan und Testfälle: docs/features/feature-mobile-usability.md"
        ]
    },
    {
        title: "Dunkelfassung",
        description:
            "Die Oberfläche gibt es in einer hellen und einer dunklen Fassung. Beim ersten Besuch gilt die Einstellung des Geräts; mit dem Knopf in der Kopfzeile schaltest du ausdrücklich um.",
        details: [
            "Knopf (Mond bzw. Sonne) rechts in der Kopfzeile, auf dem Telefon im Burger-Menü: „Dunkelfassung einschalten“ / „Hellfassung einschalten“",
            "Ohne eigene Wahl folgt die Seite der Systemeinstellung (hell/dunkel) deines Geräts, auch wenn sie sich später ändert",
            "Deine Wahl bleibt im Browser gespeichert und gilt beim nächsten Besuch sofort, ohne kurzes Aufblitzen der anderen Fassung",
            "Diagramme, Karten-Farben und Status-Markierungen passen sich an; die Kartenkacheln wechseln nur, wenn für die Dunkelfassung eine eigene Kachelquelle eingerichtet ist (sonst bleibt die Karte hell)"
        ]
    },
    {
        title: "Register der Projektseite",
        description:
            "Die Projektseite ist in Abschnitte gegliedert (Stammdaten, Planungsstand, Finanzierung, Texte …). Das Register zeigt alle vorhandenen Abschnitte und springt per Klick dorthin.",
        details: [
            "Am Computer: Spalte am linken Rand, die beim Scrollen mitläuft und den aktuellen Abschnitt hervorhebt; über den Pfeil lässt sie sich zu einem schmalen Reiter einklappen (die Wahl bleibt im Browser gespeichert)",
            "Auf dem Telefon und kleinen Tablets: Knopf „Abschnitte“ am unteren Bildrand, er öffnet das Register als Fenster von unten",
            "Abschnitte ohne Inhalt (z. B. ohne BVWP-Daten) erscheinen im Register nicht",
            "Mit Berechtigung führt das Register am Ende zu „Aufgabe erstellen“; auch /infraplan nutzt das Register für die Kennzahlen"
        ]
    },
    {
        title: "Tabellen als Karten auf dem Handy",
        description:
            "Auf schmalen Bildschirmen (unter 768 px) werden Tabellen zu Karten: Jede Zeile ist eine Karte, die Spaltenüberschriften stehen als Beschriftung vor den Werten.",
        details: [
            "Die erste Spalte ist die Überschrift der Karte, alle weiteren Werte stehen als Beschriftung/Wert-Paare darunter",
            "Die Sortierung bleibt erhalten; die Reihenfolge der Karten entspricht der Tabelle",
            "Gilt für alle Tabellen der Anwendung, auch für breite (Haushalt, Admin, Importe) – seitliches Scrollen ist nicht nötig",
            "Ab 768 px erscheint wieder die gewohnte Tabelle"
        ]
    },
    {
        title: "Interactive map view",
        description:
            "MapLibre-based map with Mantine overlays for controls such as filters." +
            " The base map uses a configurable raster tile source so additional layers or data sources can be integrated later on.",
        details: [
            "Filter drawer for project groups including URL synchronisation",
            "Mantine components for buttons, panels, and layout",
            "Project list renders immediately from the slim group list; simplified route geometries are loaded per selected group afterwards (`/project_groups/{id}/geometries`)",
            "Hover interactions that highlight every project under the pointer, not only the topmost one",
            "Route click popover with project title and direct navigation action",
            "Mehrere Projekte an einer Stelle (gleiche Strecke, gleicher Bahnhof): Der Klick öffnet eine Liste „N Projekte an dieser Stelle“ mit Gruppenfarbe, Name und Projektnummer; Hover auf einen Eintrag hebt dessen Linie hervor, Klick öffnet die Kurzansicht mit „← Alle N Projekte“ als Rückweg",
            "Projekte auf derselben Strecke liegen beim Hineinzoomen nebeneinander (Spur 0 auf dem Gleis, weitere abwechselnd rechts und links); herausgezoomt liegen sie aufeinander. Der Abstand wächst mit der Linienbreite. Ist ein Partner ausgefiltert, bleibt das Projekt auf dem Gleis. Welche Projekte sich überlappen, berechnet der Server beim Speichern (≥ 500 m oder die Hälfte des kürzeren Projekts gemeinsam, 25 m Toleranz)",
            "Bahnhöfe mit mehreren Projekten: Punkte verschiedener Projekte an derselben Stelle werden zu einem größeren Kreis mit Ink-Rand und der Anzahl zusammengefasst (Farbe der Gruppe, die dort die meisten Projekte hat). Klick öffnet die Liste der Projekte, Hover hebt alle beteiligten Projekte samt ihrer Linien hervor",
            "Raster tiles configured via the REACT_APP_TILE_LAYER_URL environment variable (optional REACT_APP_TILE_LAYER_URL_DARK for the dark colour scheme)"
        ]
    },
    {
        title: "Zeitstrahl",
        description:
            "Dritte Ansicht neben Karte und Liste: Die Projekte der gewählten Projektgruppen mit belastbaren Terminen" +
            " erscheinen als Zeilen auf einer gemeinsamen Jahresachse.",
        details: [
            "Termine aus VIB-PFA (Baubeginn, Inbetriebnahme, Planfeststellungsbeschluss), Fulda-Runde, erwarteten manuellen Einträgen sowie den Daten von Planfeststellung und parlamentarischer Befassung",
            "Keine BVWP-Schätzungen; Projekte ohne konkrete Termine werden gezählt, aber nicht gezeichnet",
            "Phasenbalken in den Phasenfarben, der Teil nach heute schraffiert (geplant); hohle Punkte markieren „spätestens seit“-Belege aus glaubwürdigen Beobachtungen",
            "Übergeordnete Projekte bündeln die Termine ihrer Unterprojekte (frühester Beginn, späteste Inbetriebnahme)",
            "Die Inbetriebnahme schließt alle Teilabschnitte ein: Ein Unterprojekt, das noch nicht in Betrieb ist und keinen Termin hat (auch mit unbekanntem Stand, nicht abgebrochen), oder ein PFA-Abschnitt der neuesten VIB-Tabelle ohne Inbetriebnahme hält den Termin offen („IB nach 2026 – Termin offen“). Der Bau endet dann an der letzten Teil-Inbetriebnahme (hohler grüner Punkt), danach folgt „weitere Abschnitte – Termin offen“; der Tooltip nennt die offenen Teile. Ein manueller Termin oder ein Gesamttermin aus Fulda-Runde, Infraplan oder GVFG am Oberprojekt ersetzt die Untergrenze. Prognose und Liste rechnen genauso",
            "Bauen die Unterprojekte in getrennten Etappen, zeigt der Balken nur die Bauzeiten der Etappen; die Pause dazwischen erscheint als gestrichelte Linie „zwischen Bauetappen“",
            "Unsichere Termine: nur das Jahr bekannt → Balken mit weicher Kante und Beschriftung „2028“; nur eine Untergrenze → offener, blass schraffierter Bereich bis zum rechten Rand mit Pfeil und „nach 2031 – Termin offen“; Annahme (z. B. 6 Monate Bauzeit) → gestrichelter Rahmen, die Herleitung steht im Tooltip. Die Legende erklärt alle drei",
            "Sortierung nach Inbetriebnahme, Baubeginn oder Name; Gruppen (Mehrfachauswahl wie auf der Karte), Suche, Sortierung und „Nur Hauptprojekte“ stehen in der URL",
            "Auf der Projektseite eines übergeordneten Projekts klappt unter der Phasenleiste des Planungsstands „Zeitstrahl der Unterprojekte“ auf: eine Zeile je direktem Unterprojekt (mit dessen eigenen Unterprojekten gebündelt) auf gemeinsamer Jahresachse, sortiert nach Inbetriebnahme; Unterprojekte ohne belastbare Termine werden darunter verlinkt genannt",
            "Details: docs/features/feature-project-timeline.md"
        ]
    },
    {
        title: "Project search",
        description:
            "Client-side full-text search across all loaded projects in both the map and the list view." +
            " The search term is stored in the `?search=` URL parameter so it persists across view switches and page reloads.",
        details: [
            "Searches project name, project number, and description (case-insensitive substring match)",
            "Map view: non-matching projects disappear from the map; result count shown in the controls panel",
            "List view: project cards filtered in-place with matching count and empty-state message",
            "Clear button (×) resets the search; term survives map ↔ list tab switches via URL param",
            "Debounced URL writes (~200 ms) to avoid flooding the browser history stack"
        ]
    },
    {
        title: "Project group filter",
        description:
            "The `GroupFilterDrawer` lets users select which project groups are shown on the map, in the list and in the timeline." +
            " The selection is mirrored in the URL via the `group` query parameter.",
        details: [
            "Clickable button list — one button per group with colour dot and project count",
            "Groups hidden by an admin (is_visible = false) are excluded automatically",
            "Selection persists across map ↔ list ↔ timeline switches via URL param",
            "Multiple groups in list and timeline: projects are merged, a project in several groups appears once; without a selection the default groups (else all groups) are shown",
            "In list and timeline the filter bar shows a „Projektgruppen“ button (current selection as label) that opens the same drawer — replaces the former single-group dropdown, which was hard to use on phones"
        ]
    },
    {
        title: "Projekteigenschaften bearbeiten",
        description:
            "Editors und Admins können alle Felder eines Projekts über die Seitenleiste 'Projekt bearbeiten' ändern. " +
            "Dazu gehört die Zuordnung zu Projektgruppen und das übergeordnete Projekt.",
        details: [
            "MultiSelect-Feld mit allen verfügbaren Projektgruppen (gefüllt via useProjectGroups())",
            "Aktuelle Gruppen-Zuordnung wird als Initialwert aus project.project_groups geladen",
            "Änderungen werden als project_group_ids-Array per PATCH /api/v1/projects/{id} gespeichert",
            "Nur für editor/admin sichtbar"
        ]
    },
    {
        title: "Über-/Unterprojekt zuordnen",
        description:
            "Im Bearbeiten-Drawer lässt sich über die Suche „Übergeordnetes Projekt“ ein Dachprojekt wählen — " +
            "das bearbeitete Projekt wird damit dessen Unterprojekt und taucht auf der Detailseite des " +
            "Dachprojekts unter „Unterprojekte“ auf.",
        details: [
            "Suche über Projektname und Projektnummer, unabhängig von Wortreihenfolge, Umlauten und Bindestrichen",
            "Treffer nach Relevanz sortiert; das aktuell gewählte Projekt bleibt sichtbar, ✕ entfernt die Zuordnung",
            "Das Projekt selbst und alle seine Unterprojekte sind ausgeblendet — das Backend lehnt Zyklen zusätzlich mit HTTP 400 ab",
            "Die Geometrie des alten und des neuen Dachprojekts wird nach dem Umhängen automatisch neu aggregiert",
            "Nur für editor/admin sichtbar (Recht project.edit)"
        ]
    },
    {
        title: "Stammbaum eines Projekts",
        description:
            "Weit unten auf der Projektseite zeigt der aufklappbare Abschnitt „Stammbaum“, wo ein Projekt in der " +
            "Hierarchie steht: die übergeordneten Projekte darüber, die Projekte mit demselben Dachprojekt daneben " +
            "und alle Unterprojekte (auch deren Unterprojekte) darunter.",
        details: [
            "Ein eingerückter Baum: jede Ebene eine Stufe tiefer, das aktuelle Projekt fett mit „dieses Projekt“, alle anderen als Link",
            "Die Kopfzeile zählt „… darüber · … daneben · … darunter“",
            "Entwürfe gehören nicht zur Hierarchie und erscheinen nicht",
            "Nur für editor/admin sichtbar (Recht project.edit)"
        ]
    },
    {
        title: "Projekt löschen",
        description:
            "Auf der Projekt-Detailseite können Nutzer mit dem Recht project.delete ein Projekt entfernen. " +
            "Der Vorgang ist doppelt abgesichert, weil er nicht rückgängig gemacht werden kann.",
        details: [
            "Zwei aufeinanderfolgende Bestätigungsdialoge („Löschen“ → „Endgültig löschen“)",
            "Der erste Dialog nennt die Anzahl der Unterprojekte, die mitgelöscht werden (FK ON DELETE CASCADE)",
            "Nach dem Löschen führt die App zurück zur Projektübersicht",
            "Nur für editor/admin sichtbar (Recht project.delete)"
        ]
    },
    {
        title: "GVFG-Import",
        description:
            "Unter Einstellungen → GVFG-Import lesen Nutzer mit dem Recht gvfg.import das GVFG-Bundesprogramm " +
            "(ÖPNV-Förderung nach § 6 GVFG) als PDF ein, prüfen die Projektzuordnung und übernehmen die Ausgabe.",
        details: [
            "Hauptteil und – wo getrennt geliefert – Anhang (nachrichtlicher Teil) werden derselben Ausgabe zugeordnet",
            "Die Zahlen werden direkt aus dem PDF gelesen; Summenzeilen werden gegengeprüft und Abweichungen angezeigt",
            "Vorschläge: Projekte der Vorausgabe, dann Projektnummer = GVFG-Schlüssel, dann Name",
            "Fehlt ein Projekt, legt der Button „Projekt nicht gefunden – als Entwurf anlegen“ unter jedem Vorhaben einen Projektentwurf an und ordnet ihn zu; alternativ lassen sich alle Vorhaben ohne Projekt beim Übernehmen anlegen – auch diese Projekte entstehen als Entwurf und sind bis zur Fertigstellung aus Listen und Karte ausgeblendet. Zugeordnete Projekte kommen in die Gruppe GVFG (Land 08 zusätzlich GVFG BW)",
            "Vorhaben der neuesten Ausgabe ohne Projekt erscheinen unter Einstellungen → Offene Zuordnungen"
        ]
    },
    {
        title: "GVFG-Bundesprogramm (/finanzen/gvfg)",
        description:
            "Im Menü Finanzen → GVFG stehen alle Vorhaben einer Ausgabe des GVFG-Bundesprogramms, öffentlich sichtbar. " +
            "Auf der Projektseite zeigt der Abschnitt GVFG die Förderung des Projekts.",
        details: [
            "Ausgabe wählbar; Filter nach Land, Fördertatbestand, kommunal/DB, Teil (finanzrelevant/nachrichtlich) und „ohne Projekt“",
            "Kennzahlen und Summen je Land beziehen sich auf die ∑-Zeile jedes Vorhabens (Mio. €)",
            "Projektseite: neueste Ausgabe mit ∑/A/B/C-Zeilen, Finanzhilfen je Jahr als Diagramm und Entwicklung über die Ausgaben",
            "Elternprojekte verlinken die GVFG-Vorhaben ihrer Unterprojekte, ohne Summe"
        ]
    },
    {
        title: "Netzzustand (/netzzustand)",
        description:
            "Die Seite Netzzustand zeigt die Kennzahlen des InfraGO-Zustandsberichts der DB InfraGO: Zustandsnoten von 1 (neuwertig) " +
            "bis 6 (einschränkend), gewichtet nach Wiederbeschaffungswert, für Fahrweg und Personenbahnhöfe, öffentlich sichtbar.",
        details: [
            "Umschalter Fahrweg / Personenbahnhöfe und Jahrgang; Kennzahlband mit Vorjahreswert, Verlauf seit 2021, Notenverteilung je Netz",
            "Anlagenklassen je Netz (Gesamtnetz, Hochleistungsnetz, Flächennetz, Serviceeinrichtungen) mit Note, Verteilung, Wiederbeschaffungswert und Erneuerungs- bzw. Nachholbedarf; Klick auf eine Klasse zeigt die Mengen je Note",
            "Bundesländer als Kachelkarte (Abstand zum Bundesschnitt) und Rangliste",
            "Eingelesen wird der Bericht von Claude über MCP (Skill zustandsbericht-import); der Server prüft jede Tabelle auf ihre Summen",
            "Einstellungen → Zustandsbericht (Recht condition.import): Jahrgang anlegen, PDF hochladen, Werte neben der Seite des Berichts prüfen und korrigieren, Jahrgang freigeben — erst dann erscheint er öffentlich",
            "Konzept: docs/features/feature-zustandsbericht.md"
        ]
    },
    {
        title: "DB-Bauportal auf der Projektseite",
        description:
            "Ist ein Projekt einem Eintrag des DB-Bauportals (bauprojekte.deutschebahn.com) zugeordnet und ist diese Zuordnung bestätigt, " +
            "zeigt die Projektseite die Karte „DB-Bauportal“ mit Link auf die Bauportal-Seite.",
        details: [
            "Je Eintrag: Titel als Link (öffnet in neuem Tab), Status, Bauzeit und „Stand“ (letzter nächtlicher Abruf, der den Eintrag lieferte)",
            "Das Bauportal wird jede Nacht um 02:40 Uhr abgerufen. Als Beobachtung im Planungsstand zählt nur ein Statuswechsel, datiert auf den Tag des Wechsels – ein erneutes Sehen desselben Status macht das Bauportal nicht zur „neuesten“ Quelle",
            "Die Karte und ihr Eintrag im Inhaltsverzeichnis erscheinen nur, wenn mindestens ein bestätigter Eintrag einen Link hat – sonst fehlt sie ganz",
            "Unbestätigte Vorschläge aus dem Bauportal-Import werden nicht angezeigt",
            "Die Prüfseite (Admin → DB-Bauportal) sortiert offene Einträge in „Sicher“, „Prüfen“ und „Ohne Projekt“; sichere Treffer und Einträge ohne Projekt lassen sich gesammelt abschließen"
        ]
    },
    {
        title: "EBA-Verfahren (Planfeststellung)",
        description:
            "Die Planfeststellungsverfahren des Eisenbahn-Bundesamts werden jede Nacht von beteiligung.bund.de gelesen; " +
            "das Dashboard hält fest, was sich geändert hat.",
        details: [
            "Admin → EBA-Verfahren (Recht progress.edit): laufende Öffentlichkeitsbeteiligungen nach Einwendungsfrist, darunter die letzten Änderungen (neues Verfahren, Status, Frist, Entscheidung, Dokument neu oder nicht mehr abrufbar)",
            "„Jetzt abrufen“ holt den nächtlichen Lauf vor; er kann bis zu einer halben Stunde dauern. Der erste Lauf legt nur den Bestand an",
            "Zuordnung zu Projekten: Claude schlägt vor (Skill eba-zuordnung), ein Mensch bestätigt; eine von Hand gewählte Zuordnung gilt sofort",
            "Bestätigte Verfahren erscheinen auf der Projektseite (Karte „Planfeststellung (EBA)“), bei Oberprojekten auch die der Teilprojekte. Ohne Wirkung auf den Planungsstand",
            "Konzept: docs/features/feature-eba-verfahren.md"
        ]
    },
    {
        title: "Infraplan-Import",
        description:
            "Unter Einstellungen → Infraplan-Import lesen Nutzer mit dem Recht infraplan.import den Infraplan des Bundes " +
            "(Fünfjahresplan Schiene) als PDF ein, ordnen die Maßnahmen Projekten zu und übernehmen den Jahrgang. " +
            "Zuordnen und Kennzahlen gehen von Hand oder per KI-Agent über den MCP-Server (Skill infraplan-import).",
        details: [
            "Prüfansicht je Abschnitt (Bedarfsplan Teil A–D, GVFG Kat. A/C, InvKG) mit Filter „nur ohne Zuordnung“ und Parser-Warnungen oben",
            "„Vorschläge übernehmen (≥ 85 %)“ ordnet Treffer über Projektnummer, GVFG-Schlüssel oder sehr ähnlichen Namen zu; jede Zuordnung zeigt ihre Herkunft (Projektnummer, Name, manuell, KI-Agent)",
            "„Teilprojekt anlegen unter …“ legt ein fehlendes Teilprojekt als Entwurf an und ordnet es zu",
            "Vorjahresabgleich: Projekte mit Eintrag im Vorjahr, aber ohne Zeile im neuen Jahrgang",
            "Übernehmen nur ohne Parser-Warnungen oder ausdrücklich mit „Trotzdem übernehmen“; ein Jahrgang lässt sich löschen und neu übernehmen",
            "Kennzahlen je Jahrgang (/admin/infraplan/kpis/:jahr): manuelles Formular (gilt als geprüft) und Freigabe der KI-gelesenen Werte neben dem Seitenbild",
            "Einstellungen → Infraplan → Allgemeines: Name, Einheit, Kategorie, Beschreibung (Tooltip hinter dem Info-Symbol) und Darstellung jeder Kennzahl auf /infraplan (Diagrammart, Teilreihe für die Übersicht, Begleitkennzahl auf rechter Skala, Skala ab Werten)",
            "Zeilen ohne Projekt erscheinen unter Einstellungen → Offene Zuordnungen",
            "Plan: docs/features/feature-infraplan-import.md"
        ]
    },
    {
        title: "Infraplan (/infraplan) und Projektseite",
        description:
            "Die öffentliche Seite Infraplan zeigt die Kennzahlen als Diagramme (bei Kennzahlen mit Kategorien wie den KMM die Summe bzw. das Gesamtnetz, " +
            "ETCS mit dem Ausrüstungsgrad als zweitem Balken auf eigener Skala, " +
            "über „Details“ ein Diagramm je Kategorie; barrierefreie Bahnsteige je Merkmal, Mittelherkunft und -einsatz " +
            "als Ranglisten, gestapelte Balken mit Summe im Tooltip) und je Jahrgang die Liste der Maßnahmen " +
            "mit Link aufs Projekt. Auf der Projektseite stehen die Infraplan-Einträge aller Jahrgänge und die Gesamtkostenprognose.",
        details: [
            "Je Kennzahl ein Diagramm: Ist-Werte des neuesten Jahrgangs als (gestapelte) Balken, Zielwerte jedes Jahrgangs als eigene Linie („Ziel IP 2026“); nur geprüfte Werte",
            "Elektrifizierungsgrad als zwei Karten nebeneinander: neu elektrifizierte Strecken-km je Jahr und der Anteil am Gesamtnetz (kumuliert)",
            "Info-Symbol neben dem Namen: Tooltip mit der Erklärung der Kennzahl (z. B. Kapazitätsauslastung = Anteil der gefahrenen Trassenkilometer in überausgelasteten Netzabschnitten); die Mittelherkunft-Karte nennt das gezeigte Jahr im Titel",
            "Projektseite, Abschnitt Infraplan: Abschnitt, Realisierungsstand, geplante Inbetriebnahme, Kosten und Befassung je Jahrgang, ab dem zweiten Jahrgang Veränderungen („GWU +12 %“, „IBN 2028 → 2030“)",
            "Hinweis „Nicht mehr im Infraplan …“, wenn das Projekt im neuesten Jahrgang fehlt",
            "Kostenblock auf der Projektseite direkt unter Projektdetails und Karte: Gesamtkostenprognose laut Infraplan mit Kostenart (GWU oder Länderangabe; bei Elternprojekten ohne eigene Zeile die Summe der Teilprojekte – fehlen einzelne Teilprojekte, steht „mind.“ davor und „Summe aus n von m Teilprojekten“ daneben; Fußnoten hinter dem „?“) neben den vom Bund zugesicherten FinVe-Mitteln (FinVe-Bundesanteil) (bei Elternprojekten inklusive aller FinVe der Teilprojekte, jede einmal); bei GVFG-Projekten steht daneben die Bundesförderung laut GVFG-Bundesprogramm (ohne FinVe an deren Stelle) — bewusst ohne Deckungsgrad",
            "Reihenfolge der Projektseite: Projektdetails und Karte, Kosten, Planungsstand, Unterprojekte, Infraplan, GVFG, FinVe, Texte, BVWP, Verkehrsinvestitionsberichte, übergeordnetes Projekt, dann Wahlkreise und Abgeordnete, Aufgaben, Stammbaum (nur Bearbeiter) und Versionshistorie",
            "Abschnitt FinVe: bei Elternprojekten auch die FinVe aller Teilprojekte, jeweils mit dem Hinweis „Aus Teilprojekt …“ und Link darauf",
            "Sammel-FinVe auf der Projektseite: „Gelistet: Haushalt 2026–2027“ nennt die Haushaltsjahrgänge, in denen das Projekt in der Sammelvereinbarung steht; „Jahresvergleich“ führt zur FinVe-Übersicht. Dort zeigt „Jahresvergleich der Projekte“ je Haushaltsjahrgang drei Spalten: neu aufgenommen, weiterhin enthalten, nicht mehr enthalten (gegenüber dem Vorjahr)",
            "FinVe-Zuordnung bearbeiten (Recht „Finanzierungsvereinbarungen einarbeiten“): „Zuordnung bearbeiten“ im Abschnitt FinVe zeigt „Zuordnung entfernen“ an den eigenen festen Zuordnungen und „FinVe hinzufügen“ (Suche nach Nummer oder Name); geerbte FinVe der Teilprojekte und Jahres-Zuordnungen von Sammel-FinVe sind hier nicht entfernbar. Jede Änderung steht im Änderungsprotokoll und berechnet den Planungsstand neu"
        ]
    },
    {
        title: "Projekte zusammenführen (Dubletten)",
        description:
            "Doppelt angelegte Projekte lassen sich zu einem Projekt zusammenführen — per MCP-Tool merge_projects " +
            "oder POST /api/v1/projects/merge. Das bleibende Projekt übernimmt alle Verknüpfungen der Dublette, " +
            "die Dublette wird gelöscht.",
        details: [
            "Ohne apply nur eine Vorschau: Feldänderungen, umgehängte Verknüpfungen je Tabelle, Warnungen",
            "Leere Felder werden aus der Dublette gefüllt, Eigenschafts-Flags verknüpft; die Geometrie kommt von einer Seite",
            "Alte Links funktionieren weiter: /projects/<alte id> springt auf das bleibende Projekt",
            "Die Historie der Dublette wandert mit, dazu ein Eintrag „MERGE“",
            "Nur mit dem Recht project.merge (keiner Standardrolle zugeordnet, also Admins)"
        ]
    },
    {
        title: "Projekte archivieren (ersetzt oder überholt)",
        description:
            "Ein Projekt, das durch andere Projekte ersetzt wurde oder überholt ist, wird archiviert statt gelöscht " +
            "oder als Entwurf geparkt. Es behält seine Historie (VIB, Infraplan, Geometrie, Versionshistorie), zählt " +
            "aber nirgends mehr. Für Dubletten ist „Zusammenführen“ da; ein abgebrochenes Projekt bleibt sichtbar.",
        details: [
            "Detailseite: „Archivieren“ (Begründung Pflicht) neben „Löschen“; archivierte Projekte zeigen oben einen Hinweis mit Begründung und Datum und sind per Link weiter erreichbar",
            "Archivierte Projekte fehlen in Liste, Karte, Projektgruppen, Auswahllisten, Unterprojekten, Zeitstrahl, Abgeordneten-Listen, Entwürfen und als Vorschlag in den Importen",
            "Beim übergeordneten Projekt zählen sie nicht mit: weder in der Geometrie noch in der Spanne des Planungsstands noch in Summen über Teilprojekte",
            "Abgelehnt, solange feste FinVe-Zuordnungen, GVFG-Zuordnungen oder nicht archivierte Unterprojekte am Projekt hängen (die Meldung nennt sie) oder der Lebenszyklus „Abgebrochen“ ist",
            "Jahreszuordnungen zu Sammel-FinVes aus dem Haushaltsimport blockieren nicht: Sie bleiben als Historie am archivierten Projekt, zählen in der Sammel-FinVe aber nicht mehr mit; die FinVe-Übersicht zeigt das Projekt als „archiviert“. Der nächste Haushaltsimport schlägt statt des archivierten Projekts den Nachfolger vor oder lässt die Zeile offen, jeweils mit Prüfhinweis",
            "Admin-Seite /admin/archive: alle archivierten Projekte mit Begründung, Datum und übergeordnetem Projekt, „Wiederherstellen“",
            "Archivieren und Wiederherstellen stehen in der Versionshistorie; MCP: archive_project, unarchive_project",
            "Ersetzt durch: Ersetzt genau ein Projekt das archivierte, wählt man es beim Archivieren als Nachfolger. Das archivierte Projekt zeigt „Ersetzt durch …“ mit Link, der Nachfolger „Ersetzt …“. Hatte ein Import im Vorjahr das archivierte Projekt zugeordnet, schlägt er jetzt den Nachfolger vor (mit Hinweis). Wiederherstellen löst die Verbindung",
            "Nur mit dem Recht project.delete (wie Löschen)"
        ]
    },
    {
        title: "Projektgeometrie erstellen & bearbeiten",
        description:
            "Editors und Admins legen die Geometrie eines Projekts über den geteilten Geometrie-Editor an — " +
            "im Anlege-Wizard (Schritt 2) und im Bearbeiten-Modal. Die Geometrie entsteht auf vier Wegen und " +
            "wird in project.geojson_representation gespeichert.",
        details: [
            "Route zwischen Betriebsstellen via GraphHopper berechnen — gespeichert wird nur die Linie; Start, Ziel und Zwischenhalte werden nur auf ausdrücklichen Wunsch (Schalter) als Punkte übernommen",
            "Wahlweise auch über Gleise routen, die OpenStreetMap als im Bau oder geplant erfasst (zwei getrennte Haken, Voreinstellung aus); die Vorschau färbt die Abschnitte je Gleisstatus und vergleicht die Route mit der bisherigen Geometrie",
            "Jede Linie trägt ihre Herkunft (geroutet auf Bestands-, Bau- oder geplanten Gleisen, von Hand, Upload); der Editor zeigt die Kilometer je Herkunft",
            "Einzelne Betriebsstellen als Punkte hinzufügen",
            "Fertige GeoJSON-Datei hochladen",
            "Linien und Punkte direkt auf der Karte zeichnen (terra-draw): Klicks setzen Stützpunkte, Doppelklick beendet eine Linie; im Bearbeiten-Modus Stützpunkte verschieben, einfügen und löschen",
            "Bestehende Geometrie bearbeiten: gespeicherte Linien/Punkte verschieben, Zwischenpunkte einfügen und Stützpunkte löschen; Properties (z. B. Betriebsstellen-Name) bleiben erhalten",
            "Gezeichnete Geometrie wird mit der bestehenden gemischt oder ersetzt sie („Bestehende Geometrie löschen“)",
            "Zeichnen und „Einzelne Features auswählen & löschen“ schließen sich gegenseitig aus",
            "Nur für editor/admin sichtbar"
        ]
    },
    {
        title: "Geometrie von Überprojekten",
        description:
            "Ein Projekt mit Unterprojekten wählt im Geometrie-Editor über einen Kippschalter, woher " +
            "seine Kartengeometrie stammt: automatisch aus den Unterprojekten zusammengesetzt " +
            "(Voreinstellung) oder selbst gepflegt.",
        details: [
            "Schalter „Geometrie automatisch aus Unterprojekten zusammensetzen“ — nur sichtbar, wenn das Projekt Unterprojekte hat",
            "Automatik an: Jede Geometrie-Änderung in einem Unterprojekt berechnet die Geometrie des Überprojekts (und seiner Überprojekte) neu; die Bearbeitung ist gesperrt",
            "Automatik aus: Das Projekt behält die zuletzt zusammengesetzte Geometrie als Startpunkt und pflegt sie ab dann selbst — Änderungen an Unterprojekten lassen sie unangetastet",
            "Wieder einschalten ersetzt die eigene Geometrie durch die der Unterprojekte (Rückfrage vor dem Umschalten)",
            "Die Kartendarstellung der Unterprojekte in der Detailansicht bleibt davon unberührt"
        ]
    },
    {
        title: "Planungsstand (Projektfortschritt)",
        description:
            "Die ProjectDetail-Seite zeigt einen abgeleiteten Planungsstand: einen horizontalen " +
            "Phasen-Stepper (Nicht gestartet → Vorplanung → Genehmigungsplanung → Bau → In Betrieb), " +
            "bedingte Parallelspuren für Planfeststellung und parlamentarische Befassung, ein " +
            "Lebenszyklus-Overlay (Pausiert/Abgebrochen) und einen Aufklappbereich mit der " +
            "Quellen-Aufschlüsselung. Die Anzeige ist öffentlich; Bearbeiten erfordert progress.edit.",
        details: [
            "Headline-Phase: der neueste glaubwürdige Statusbericht (VIB, Infraplan, GVFG, Bauportal, Fulda-Runde, Medien, manuell) gewinnt; nur innerhalb eines Jahres vor dem neuesten Bericht entscheidet das Vertrauen der Quelle, bei Gleichstand die höhere Phase. FinVes sind Untergrenzen („mindestens Bau“): Sie heben die Phase nur an und veralten nicht",
            "Meldet ein neuerer Bericht eine niedrigere Phase als ältere Angaben, stuft er nur zurück, wenn er mindestens so vertrauenswürdig ist (oder manuell erfasst wurde); sonst bleibt die höhere Phase. Beides erscheint als Hinweis im Projekt. Unter Admin → „Planungsstand-Konflikte“ stehen nur die zurückgehaltenen Fälle, die eine Entscheidung brauchen: „Neuere gilt“ oder „Ältere gilt“ setzt die Phase als Override fest; automatisch übernommene Rückstufungen erscheinen dort nur als Zahl",
            "Manueller Phasen-Override gewinnt immer über den berechneten Wert (Badge 'übersteuert')",
            "Parl. Befassung ist bei BSWAG-Projektgruppen vorbelegt; nullable Override pro Projekt",
            "Pausiert/Abgebrochen überblendet die gesamte Darstellung (Banner + abgeblendeter Stepper); Begründung und „seit“-Datum lassen sich im Bearbeiten-Drawer erfassen und stehen im Banner. Ein durch ein anderes Projekt ersetztes Projekt wird archiviert (mit Nachfolger), nicht über den Lebenszyklus",
            "Übergeordnete Projekte zeigen eine Phasen-Spanne (min..max) + eine durchsuchbare Unterprojekt-Tabelle mit Status-Verteilung (z. B. „3× Bau · 1× Vorplanung · 2× Unbekannt“); die Spanne wird rekursiv über beliebig tiefe Unterprojekt-Ebenen gebildet — ein Unterprojekt mit eigenen Unterprojekten zeigt seine eigene Sub-Spanne (Marker „Gruppe“)",
            "Hover über einen Phasen-Kreis im Stepper listet die Unterprojekte dieser Phase auf",
            "Projekte ohne Datengrundlage werden klar als „Unbekannt“ markiert (nicht als „Nicht gestartet“)",
            "Planfeststellung: Zustand, Datum, Notiz und mehrere kommentierte URL-Links; parl. Befassung: Zustand, Datum, Notiz und der DIP-Link zur Bundestagsdrucksache",
            "Planfeststellung (PFB, zwischen Genehmigungsplanung und Bau) und parl. Befassung (zwischen Vorplanung und Genehmigungsplanung) erscheinen als Meilenstein-Rauten auf der Hauptzeitleiste — grün + Datum wenn abgeschlossen, blau wenn laufend, Umriss wenn offen",
            "„Hat Planfeststellung\" wird automatisch aktiviert, sobald eine PF-Beobachtung oder ein PF-Detail erfasst wird — kein separates Anhaken nötig",
            "API: GET (public) / PATCH / POST+DELETE observations / tracks/{track}/documents / recompute unter /api/v1/projects/{id}/progress",
            "VIB/FinVe-Beobachtungen werden materialisiert (is_derived): VIB-Status → Leistungsphasen, PFA → Planfeststellung; reguläre FinVe → Bau; nicht manuell löschbar",
            "Sammel-FinVe: Phase aus der Leistungsphase im Namen (Lph 1/2 → Vorplanung, Lph 3/4 → Genehmigungsplanung); ohne erkennbare Lph (z. B. EKrG) manuell zuordenbar unter Einstellungen → „Sammel-FinVe Phasen“",
            "Sammel-FinVe-Beobachtungen tragen das Jahr des ersten Haushalts, der das Projekt listet (z. B. „Haushalt 2026–2027“), nicht das Abschlussjahr der Vereinbarung — deren Projektliste wird jedes Jahr fortgeschrieben. Steht das Projekt schon im ersten eingelesenen Jahrgang, sagt der Hinweis „Aufnahme ggf. früher“",
            "Lazy-Resync der abgeleiteten Beobachtungen bei stalem Cache (24h); „Neu berechnen\" erzwingt den Sync",
            "Prognose: Restdauer der aktuellen Phase; die nächsten Schritte aus BVWP-Dauern, VIB-PFA-Terminen, Fulda-Runde- und manuellen Erwartet-Beobachtungen stehen als Zeile „Prognose“ unter der Phasenleiste – je Phase nur, wenn ein Termin bekannt ist (Monat/Jahr + Quelle)",
            "GVFG-Bundesprogramm als Quelle (Quelle „GVFG“, Vertrauen 0,75, Stand der neuesten Ausgabe): Inbetriebnahme tats. vor dem Standjahr oder Lph 9 → In Betrieb, Lph 5 und höher oder ein Baubeginn bis zum Standjahr → Bau, Lph 3–4 → Genehmigungsplanung, Lph 1–2 → Vorplanung; ein künftiges Inbetriebnahmejahr (tats., sonst gepl.) erscheint in der Prognose. Ist der Infraplan-Eintrag desselben Vorhabens jünger, gilt der Infraplan",
            "GVFG-Abgleich: Sieht die neueste GVFG-Ausgabe nach dem bekannten Inbetriebnahmejahr (GVFG oder Infraplan, der jüngere Stand gilt) noch mindestens 1 Mio. € und 15 % der Finanzhilfen vor, zeigt die Prognose „Inbetriebnahme JJJJ fraglich\" mit den Beträgen je Jahr; das Datum selbst bleibt unverändert",
            "Übersprungene Planungsphasen: Projektgruppen können Vorplanung und/oder Genehmigungsplanung überspringen (z. B. Korridorsanierungen ohne Planfeststellung, Einstellungen → Projektgruppe bearbeiten). Die Phasen verschwinden dann aus Phasenleiste und Prognose – aber nur, wenn alle Gruppen eines Projekts sie überspringen und keine Daten das Projekt in diese Phase setzen",
            "Manuelle Beobachtungen erfassen nur Leistungsphasen (Quellentyp MANUELL/BAUPORTAL/MEDIEN + optionaler Vertrauens-Override; die Fulda-Runde kommt nur über ihren Import); Planfeststellung & parl. Befassung werden separat im Schaltmenü „Verfahren\" gepflegt",
            "Datumsqualifikation: Jeder Termin trägt seine Genauigkeit — Tag (06.02.2026), Monat (02/2027), Jahr (2028), Untergrenze („nach 2031“, kein Termin) oder Annahme („ca. 07/2028 (Annahme)“) — und wird nie ohne sie angezeigt. Beim Erfassen einer Beobachtung wählt man die Genauigkeit und optional einen Terminzusatz („Priorisierung 2027 offen“); bei bestehenden manuellen Beobachtungen lässt sie sich im Bearbeiten-Drawer nachtragen. Eine Inbetriebnahme, von der nur das Jahr bekannt ist (Infraplan, GVFG, VIB), gilt als Fahrplanwechsel und erscheint als 12/JJJJ",
            "Bauzeit-Annahme: Projektgruppen können eine angenommene Bauzeit haben (Hochleistungskorridore: 6 Monate). Nennt keine Quelle eine Inbetriebnahme, rechnet die Prognose Baubeginn + Bauzeit als Annahme; bei einem Baubeginn „nach 2031“ bleibt auch die Inbetriebnahme eine Untergrenze",
            "Erwartete Termine: eine manuelle Beobachtung kann als „erwarteter Termin\" markiert werden (Schalter im Beobachtungsformular). Sie speist nur die Prognose (z. B. erwartete Inbetriebnahme), zieht die aktuelle Phase nicht hoch und übersteuert dort alle automatischen Quellen (VIB-PFA/BVWP/Fulda). Zwischen VIB-PFA- und Fulda-Terminen entscheidet Glaubwürdigkeit × Aktualität des Berichts",
            "Kurzansicht (Karten-Popup, Unter-/Übergeordnet-Abschnitte): kompakte Leistungsphasen-Leiste mit aktuellem Stand; erreichte Phasen grün, „In Betrieb\" grün (= abgeschlossen), Spanne bei übergeordneten Projekten (bei gleicher Phase nur diese eine, „? n“ für unbekannte Unterprojekte)",
            "Kurzansicht beim Überfahren: Wo ein Projekt verlinkt ist (Wahlkreise und Abgeordnete, FinVe, Infraplan, GVFG, Unterprojekt-Tabelle, Zeitstrahl, Aufgaben), zeigt das Überfahren des Links mit der Maus die Kurzansicht des Projekts; auf Touch-Geräten bleibt es ein normaler Link",
            "Tabelle „Quellen & Beobachtungen\": Spalte „Bereich\" (Planungsphasen/Planfeststellung/parl. Befassung); Spalte „Alter“ für alle; Vertrauen (ohne Altersabschlag) und die Marken „entscheidend“, „Untergrenze“ und „Konflikt“ sind nur für Admins sichtbar, ebenso die Vertrauensangabe in der Kopfzeile",
            "Beim Anlegen eines neuen Projekts (Wizard, Schritt „Eigenschaften\") lässt sich die aktuelle Planungsphase direkt setzen (manueller Override, optional)",
            "Filter „Planungsphase\" auf der Startseite (Karte und Liste, Mehrfachauswahl): zeigt nur Projekte in den gewählten Phasen; „Unbekannt\" wählt Projekte ohne bekannten Planungsstand. Die Auswahl steht in der URL (?phase=BAU,VORPLANUNG), kombiniert sich mit Projektgruppe und Suche und bleibt beim Wechsel Karte ↔ Liste erhalten. Auf dem Telefon liegt der Filter im Bottom-Sheet „Karte einstellen\"",
            "Pausierte und abgebrochene Projekte werden nach ihrer zuletzt bekannten Phase gefiltert (der Lebenszyklus ändert die Phase nicht); die Projektkarte zeigt zusätzlich „Pausiert\"/„Abgebrochen\"",
            "Termine in Liste und Filter: Die Liste zeigt je Projekt „Bau: …“ und „IB: …“ mit Genauigkeit (sortierbar). Im Filter wählt man Baubeginn und Inbetriebnahme nach Jahren (von–bis) und „Termin offen“; ein Termin „nach 2031“ zählt in keinem Zeitraum, nur unter „Termin offen“. Die Filter stehen in der URL und wirken in Liste, Zeitstrahl und Karte",
            "Listenansicht: jede Projektkarte trägt einen Phasen-Badge (gleiche Farben wie die Unterprojekt-Tabelle). Grundlage ist der zuletzt berechnete Planungsstand; übergeordnete Projekte zeigen wie auf der Projektseite die Spanne ihrer Unterprojekte („Vorplanung – Bau“, bei gleicher Phase nur diese eine) und „? n“ für n Unterprojekte ohne bekannten Stand; der Phasenfilter findet sie bei jeder Phase innerhalb der Spanne"
        ]
    },
    {
        title: "Projekt-Entwürfe (Zwischenspeichern)",
        description:
            "Im Anlege-Wizard begonnene Projekte werden als Entwurf zwischengespeichert (is_draft). " +
            "Entwürfe sind nicht öffentlich sichtbar (Liste/Karte blenden sie aus) und werden unter /admin/drafts verwaltet.",
        details: [
            "Schritt 1 des Wizards legt das Projekt als Entwurf an (is_draft=true)",
            "'Projekt fertigstellen' setzt is_draft=false (öffentlich sichtbar); 'Als Entwurf speichern' verlässt den Wizard ohne Finalisierung",
            "Admin-Seite /admin/drafts: Weiter bearbeiten, Fertigstellen, Verwerfen (archivierte Projekte erscheinen hier nicht)",
            "GET /projects/ liefert nur finalisierte Projekte; GET /projects/drafts die Entwürfe (project.create)",
            "Nur für editor/admin sichtbar"
        ]
    },
    {
        title: "Textkategorien & interne Texte",
        description:
            "Jeder Projekttext hat neben dem Typ eine Kategorie (z. B. Info, Warnung), die seine Darstellung bestimmt. " +
            "Texte können als intern markiert werden und sind dann nur für eingeloggte Nutzer sichtbar.",
        details: [
            "Kategorie im Textformular wählen (Standard: Info); „+“ legt eine neue Kategorie mit einem festen Darstellungsstil an (Neutral, Info, Warnung, Kritisch)",
            "Warnung und Kritisch werden mit farbigem linken Rand hervorgehoben; alle Kategorien zeigen Icon und Namen",
            "Die Kategorie gehört zum Text und gilt bei allen Projekten, mit denen er verknüpft ist",
            "Schalter „Nur für Eingeloggte sichtbar“: interne Texte und ihre Anhänge erscheinen für Besucher ohne Anmeldung nicht und sind mit „Intern“ markiert",
            "Kategorie- und Sichtbarkeitsänderungen stehen in der Versionshistorie",
            "Details: docs/features/feature-text-categories.md"
        ]
    },
    {
        title: "Projekttexte & Dateianhänge",
        description:
            "Editors können jedem Projekttext Dateien anhängen (PDF, Word, Excel, JPEG, PNG, max. 50 MB). " +
            "Anhänge werden in einem persistenten Docker-Volume gespeichert und über einen gesicherten Download-Endpunkt ausgeliefert.",
        details: [
            "Datei-Upload per Klick (Mehrfachauswahl möglich) — beim Erstellen eines Texts oder nachträglich in der Textkarte",
            "Unterstützte Formate: PDF, Word (.doc/.docx), Excel (.xls/.xlsx), JPEG, PNG",
            "Download-Link pro Anhang; Dateiname, Typ-Icon und Dateigröße werden angezeigt",
            "Löschen mit Bestätigungsdialog (nur editor/admin)",
            "Sicherheit: MIME-Typ wird serverseitig via python-magic geprüft (nicht nur HTTP-Header); Content-Disposition: attachment verhindert XSS",
            "Nur für editor/admin sichtbar im Bearbeitungsmodus"
        ]
    },
    {
        title: "Change tracking & version history",
        description:
            "Every field edit on a project is recorded in the `change_log` / `change_log_entry` tables." +
            " Logged-in users can view a timeline of all changes; editors and admins can revert individual fields.",
        details: [
            "Timeline in ProjectDetail — date, user, old → new value per field (login-gated)",
            "\"Zurücksetzen\" button per entry reverts the field to its previous value (editor/admin only)",
            "Project group changes are logged too (shown with short names) and can be reverted",
            "FinVe assignment changes appear as \"FinVe-Zuordnung\" (FinVe numbers before → after) and can be reverted; the revert needs the FinVe edit permission and recomputes the planning state",
            "Planning-state changes (flags, overrides, PF/parliament details, observations added or deleted, linked documents) appear as \"Planungsstand\" entries — from the UI and from MCP alike; they are history only, without revert",
            "Implemented in `features/changelog/ProjectHistorySection.tsx` + `useRevertProjectField` hook"
        ]
    },
    {
        title: "In-app documentation",
        description:
            "This page summarises features, workflows, and quality requirements and complements the README for developers.",
        details: [
            "Mandatory updates whenever features change",
            "Links to relevant scripts and entry points",
            "Structured overview for project stakeholders"
        ]
    },
    {
        title: "FinVe-Übersicht (Finanzen → Bedarfsplan Schiene)",
        description:
            "Zeigt alle Finanzierungsvereinbarungen als ausklappbare Karten. " +
            "Für eingeloggte Nutzer (alle Rollen) zugänglich.",
        details: [
            "Suche nach Bezeichnung oder FinVe-Nr. (client-seitig, ohne Reload)",
            "Filter: Alle / Regulär / Sammel-FinVes",
            "Jede Karte zeigt FinVe-Nr., Name, Typ-Badge, Startjahr, Kosten",
            "Verknüpfte Projekte als anklickbare Mini-Cards (Link zur Projektdetailseite)",
            "Ausklappbare Budget-Diagramme: Budgetverteilung (BarChart), Kostenentwicklung (LineChart), Haushaltstiteln-Detailtabelle",
            "Sammel-FinVes erhalten violettes Badge; vorläufige FinVe-Nummern werden markiert",
            "„Projekte bearbeiten“ (Recht „Finanzierungsvereinbarungen einarbeiten“): Drawer mit den zugeordneten Projekten — feste Zuordnungen entfernen, Projekte über die Projektsuche hinzufügen; Jahres-Zuordnungen von Sammel-FinVe aus dem Haushaltsimport sind als „Haushaltsjahr“ markiert und bleiben"
        ]
    },
    {
        title: "Offene Zuordnungen (Einstellungen → Offene Zuordnungen)",
        description:
            "Sammelt importierte FinVes, VIB-Einträge, GVFG-Vorhaben und Infraplan-Zeilen ohne Projekt und ordnet sie " +
            "direkt in der Tabellenzeile zu (Recht „Offene Zuordnungen verwalten“).",
        details: [
            "Projekt suchen und „Zuweisen“, oder „Projekt fehlt?“ legt einen Entwurf an und ordnet ihn zu",
            "„Dauerhaft ignorieren“ blendet einen Eintrag aus, der nie ein Projekt bekommen soll (z. B. kein Schienenprojekt) — optional mit Grund; er zählt dann auch nicht mehr im Zähler der Kopfzeile",
            "Der Eintrag selbst bleibt unverändert; unter „Ignorierte Einträge“ am Seitenende steht er mit Grund, Person und Datum und lässt sich mit „Wieder aufnehmen“ zurückholen",
            "Ignoriert wird genau dieser Datensatz: ein GVFG-Vorhaben oder eine Infraplan-Zeile einer neuen Ausgabe erscheint wieder"
        ]
    },
    {
        title: "VIB-Import (Verkehrsinvestitionsbericht)",
        description:
            "Editors and administrators can upload the annual Verkehrsinvestitionsbericht as PDF and import all Section B rail projects. " +
            "The PDF is parsed asynchronously via a Celery background task. " +
            "A card-based review step lets users inspect each Vorhaben individually before confirming. " +
            "Preferred since 2026-10: Claude reads the report itself over the MCP server (skill vib-import) and records Vorhaben, PFA tables and project assignments with a reason; the upload stays as a second way.",
        details: [
            "MCP-Weg (empfohlen): Claude liest den VIB mit dem Skill vib-import ein oder prüft einen vorhandenen Jahrgang; jede Zuordnung trägt eine Begründung, ein Vorhaben kann mehreren Projekten zugeordnet sein",
            "Über MCP geschriebene Einträge sind „unbestätigt“ und fließen erst nach dem Bestätigen (MCP oder Knopf „Bestätigen“ auf der Projektseite) in den Planungsstand ein; Zuordnen in der Oberfläche bestätigt ebenfalls",
            "Upload PDF + Berichtsjahr → background task starts, frontend polls every 2 s",
            "Review: one card per Vorhaben, navigate with ← / → arrows",
            "Each card shows: Kenndaten, Planungsstand, Bauaktivitäten, Teilinbetriebnahmen, PFA-Tabelle, editable Volltext",
            "Project mapping via searchable Select + confidence badge (auto-matched by VDE-number / fuzzy name)",
            "Projektstatus select: Planung or Bau per entry",
            "Route /admin/vib-import — visible for editor and admin roles only",
            "VIB entries shown in ProjectDetail under 'Verkehrsinvestitionsberichte' (tab per year, login-gated)"
        ]
    },
    {
        title: "Haushalts-Import (Anlage VWIB Teil B)",
        description:
            "Editors and administrators can upload the annual federal budget annex as PDF and import FinVe and Budget data into the database. " +
            "The PDF is parsed asynchronously via a Celery background task (pdfplumber). " +
            "A review step lets users inspect the column mapping and every row before confirming the import.",
        details: [
            "Upload PDF + Haushaltsjahr → background task starts, frontend polls every 2 s",
            "Teil B enthält fünf Tabellen (Bedarfsplanmaßnahmen, Lärmsanierung, ERTMS, Kleine und Mittlere Maßnahmen, InvKG) — alle werden eingelesen und im Review als eigene Blöcke angezeigt",
            "Nur die Bedarfsplan-Tabelle druckt FinVe-Nummern; die übrigen Maßnahmen werden über die Kennung des Berichts (z. B. SV 52/2017, F 03 E 0793, B0094) wiedererkannt und bekommen eine vorläufige FinVe-Nummer",
            "Review page: Panel \"Spaltenzuordnung\" zeigt, welche Tabellen mit wie vielen Zeilen eingelesen wurden und aus welcher PDF-Spalte jedes Zielfeld stammt — mit Warnung, wenn die Kopfzeile nicht gelesen werden konnte",
            "Die Spaltenzuordnung entsteht aus der Kopfzeile des PDFs (KI nur als Rückfallebene für die Überschriften); alle Zahlenwerte werden deterministisch übernommen",
            "Review page: rows classified as Neu (green) / Änderung (yellow) / Unbekannt (red)",
            "New FinVes: project assignment via multi-select before confirming",
            "Confirming applies only the reviewer's changes to the permanent project links — a link edited by hand after the parse stays as it is",
            "Confirm button is disabled once a parse result is already imported (double-import guard)",
            "Unbekannte Zeilen page: assign a FinVe-ID to unresolved rows",
            "Route /admin/haushalt-import — visible for editor and admin roles only",
            "Route /admin/haushalt-import/review/:parseResultId — review a specific run",
            "Route /admin/haushalt-unmatched — manage open unmatched rows"
        ]
    },
    {
        title: "Systemstatus der Hintergrund-Aufträge",
        description:
            "Importe (Haushalt, VIB, Bauportal) laufen als Hintergrund-Auftrag, den ein Celery-Worker abarbeitet. " +
            "Läuft kein Worker, wird der Upload zwar angenommen, aber nie ausgeführt — die Seite wartet dann endlos. " +
            "Der Systemstatus macht diesen Fall sichtbar und die Import-Seiten benennen ihn von selbst.",
        details: [
            "Route /admin/system (Recht settings.manage): Broker-Erreichbarkeit, alle laufenden Worker mit ihren aktuellen Aufträgen, Länge der Warteschlange, Schaltfläche „Erneut prüfen“",
            "Routing-Dienst (GraphHopper): Erreichbarkeit, Antwortzeit und bei Störung der nächste Schritt",
            "Administrations-Übersicht: Kachel „Systemstatus“ mit rotem Hinweis, sobald kein Worker online ist oder ein zeitgesteuerter Abruf Aufmerksamkeit braucht",
            "Block „Zeitgesteuerte Abrufe“: Der Dienst scheduler liest die EBA-Verfahren täglich um 02:10 Uhr, holt das DB-Bauportal täglich um 02:40 Uhr, den Abgeordnetenstand montags um 02:50 Uhr und berechnet den Planungsstand täglich um 03:10 Uhr neu. Je Job: Zeitplan, nächster Termin, letzter Lauf (Zeit, Auslöser „Zeitplan“ oder Nutzer, Dauer), Status und Fehlermeldung, dazu der Link zur Fachseite mit dem Knopf",
            "Roter Hinweis, wenn der letzte Lauf eines Jobs fehlschlug, er länger als das doppelte Intervall nicht erfolgreich lief oder der Zeitplan abgeschaltet ist (ROUTINE_JOBS_ENABLED=false)",
            "Läuft ein Job gerade, lehnt sein Knopf mit „Läuft bereits seit …“ ab; ein Zeitplan-Lauf, der auf einen laufenden Job trifft, wird übersprungen und protokolliert. Netzfehler werden bis zu dreimal wiederholt",
            "Import-Seiten: Bleibt ein Auftrag ~15 s ohne Start, erscheint unter dem Fortschrittsbalken der Grund samt Link auf den Systemstatus",
            "Fortschrittsanzeige benennt die laufende Stufe („Seite 12 / 42 gelesen — 318 Tabellenzeilen“, „Tabellen zuordnen…“, „141 Maßnahmen — Ergebnis wird gespeichert…“)",
            "Fehlgeschlagene Aufträge melden Fehlerklasse, Meldung und die Stelle im Code sowie den Befehl für das vollständige Worker-Log"
        ]
    },
    {
        title: "Impressum und Datenschutz pflegen",
        description:
            "Impressum und Datenschutzerklärung werden in den Einstellungen gepflegt und sind über die Fußzeile jeder Seite erreichbar. " +
            "Je Seite gibt es eine Adresse (URL) und einen Text (Markdown): Ist die URL gesetzt, führt der Link nach außen, sonst zeigt die eigene Seite den Text.",
        details: [
            "Pflege unter Einstellungen → Betrieb & Website → „Impressum & Datenschutz“ (/admin/rechtliches, Recht settings.manage): je Seite URL und Markdown-Text, „Speichern“ übernimmt nur geänderte Felder; ein geleertes Feld wird entfernt",
            "URL gesetzt → /impressum bzw. /datenschutz leitet auf die Adresse weiter (nur http:// oder https://)",
            "Nur Text gesetzt → /impressum bzw. /datenschutz zeigt ihn als Seite (Markdown mit Überschriften, Listen, Tabellen, Links)",
            "Beides leer → die Seite meldet „Noch kein Impressum hinterlegt“ bzw. „Noch keine Datenschutzerklärung hinterlegt“; wer settings.manage hat, kommt von dort direkt zur Pflegeseite"
        ]
    },
    {
        title: "Aufgaben (To-Dos)",
        description:
            "Angemeldete Nutzer können Aufgaben festhalten, um die wiederkehrende Überarbeitung von Projekten zu koordinieren. " +
            "Aufgaben sind ausschließlich für angemeldete Nutzer sichtbar; Erstellen, Bearbeiten und Löschen sind über die Rechte todo.create / todo.edit / todo.delete gesteuert (editor + admin per Default).",
        details: [
            "Zentrale Seite /tasks: Spalten Offen / In Arbeit / Erledigt, Schnell-Erfassung, Filter nach Nutzer, Projekt und „nur meine Aufgaben“",
            "Aufgabe optional mit einem Projekt verknüpft oder als freie Notiz; Verknüpfung als Link zur Projektdetailseite",
            "Mehrfachzuweisung an Nutzer (m:n); Zugewiesene als Avatar-Initialen auf der Karte",
            "Status Offen / In Arbeit / Erledigt (Erledigt setzt completed_at), Priorität Niedrig / Mittel / Hoch, optionales Fälligkeitsdatum (überfällig rot hervorgehoben)",
            "Projektdetailseite zeigt für angemeldete Nutzer den Abschnitt „Aufgaben“ mit den Aufgaben des Projekts und „+ Aufgabe“ (Projekt vorbelegt)",
            "Schnell-Einstieg: „Aufgabe erstellen“ am Ende des Registers der Projektseite öffnet direkt das Formular für eine neue Aufgabe (Projekt vorbelegt)",
            "Beim Löschen eines Projekts bleibt die Aufgabe erhalten (project_id wird auf NULL gesetzt)",
            "Tags: beliebig viele je Aufgabe, im Formular wählen oder neu eingeben; Filter nach Tag und Textsuche über Titel und Beschreibung auf /tasks",
            "Tag „@LLM“: Die Aufgabe ist ganz oder teilweise vom LLM über den MCP-Server zu erledigen (list_todos mit tag=\"@LLM\")",
            "Tag „@Jonas“: Teil für Jonas, der zuerst kommt. Mit „@LLM“ zusammen beginnt das LLM erst, wenn „@Jonas“ entfernt ist",
            "„Tags verwalten“ (Recht todo.edit, Löschen todo.delete): Tags umbenennen, beschreiben und löschen; die Änderung steht im Verlauf jeder betroffenen Aufgabe",
            "Verlauf: Jede Änderung einer Aufgabe (auch an Tags und Zuweisungen) wird mit Nutzer und Zeitpunkt protokolliert und im Formular angezeigt"
        ]
    },
    {
        title: "Konfigurierbare Rollen & Berechtigungen",
        description:
            "Administrators can define custom roles and assign granular capabilities to each one. " +
            "Backend gates and frontend visibility are driven by these capabilities instead of fixed role names. " +
            "viewer/editor/admin ship as system roles that reproduce the previous behaviour; admin is an implicit super-admin.",
        details: [
            "Route /admin/roles — manage roles and their permissions (capability role.manage)",
            "Capabilities are grouped (Projekte, Projektgruppen, Finanzierung, Inhalte, Administration) and toggled via checkboxes",
            "System roles cannot be renamed or deleted, but their permissions stay editable",
            "Each user is assigned exactly one role; the last admin is protected from demotion/deletion",
            "The frontend can(key) helper reads the effective permissions returned by /users/me"
        ]
    },
    {
        title: "Wahlkreise und Abgeordnete",
        description:
            "Project geometries are intersected with the 299 Bundestag constituencies, and the members of parliament " +
            "responsible for those constituencies are attached to the result — the answer to \"what connects this " +
            "member of parliament with this project?\". Reading requires a login (any role) — anonymous visitors see neither the " +
            "block, the /abgeordnete page nor the constituency layer; importing requires the parliament.import capability.",
        details: [
            "Project detail: block \"Wahlkreise und Abgeordnete\", constituencies in descending order of kilometres",
            "Direct mandates are shown separately from \"über Liste, hier angetreten\" (the candidacy, not a maintained Betreuungswahlkreis)",
            "\"Kein Direktmandat besetzt\" is written out — since the electoral reform it applies to 27 of the 299 constituencies",
            "Route /abgeordnete — name search plus transport-/budget-committee and faction filters, projects per person by kilometres",
            "Map: switchable constituency layer (?wahlkreise=1); selecting one shows its projects and MPs",
            "Station projects have no kilometres — they are weighted by their share of the project's points and labelled \"Lage im Wahlkreis\"",
            "Sources: Die Bundeswahlleiterin (© GeoBasis-DE / BKG) for the outlines, abgeordnetenwatch API v2 (CC0) for the people",
            "The Abrufstand of the last people import is visible in the UI (trigger „Zeitplan“ or the user) and flagged as stale after 60 days",
            "The people are refreshed automatically every Monday at 02:50 (scheduler service); the button stays for an extra run",
            "Admin page /admin/abgeordnete (parliament.import): refresh the people from abgeordnetenwatch, upload the constituency outlines as GeoJSON (once per election) and rebuild the project-constituency links"
        ]
    },
    {
        title: "API-Keys & MCP-Zugriff für KI-Assistenten",
        description:
            "AI assistants such as Claude Code connect to the dashboard through the Model Context Protocol (MCP) at /mcp, " +
            "authenticated with a personal API key. A key never has more rights than its owner; access is admin-only for now " +
            "(capability mcp.access).",
        details: [
            "Route /admin/api-keys — create, list and revoke your own keys; with user.manage also every user's keys",
            "The token (rdb_…) is shown exactly once, together with a ready-made .mcp.json snippet; only its hash is stored",
            "Presets: \"Nur lesen\" (default) or \"Wie mein Nutzer\" (adds write tools); every key expires after 90 days",
            "Read tools: project groups, projects (search/filter by text, group, phase), project detail incl. BVWP, planning state, FinVes with budgets, texts, tasks",
            "Write tools: create (sub)projects, compute the length from the geometry, update project fields and group assignment, add/remove projects of a FinVe (update_finve_projects), add/delete planning-state observations, set/clear the phase override, create/update texts and tasks — all in the changelog",
            "Since 2026-10-31 also: read constituencies and members of parliament (whom a project concerns, which projects a member has), read the changelog and revert a single field like the revert button, record press reports read by the assistant (skill medien-import), maintain project groups, track documents and Sammel-FinVe phases, list set-back conflicts and archived projects, delete a project text, read the content of text attachments (PDF, Word, images)",
            "Keys also work against the REST API (Authorization: Bearer …), narrowed to their scopes without the admin bypass",
            "Details: docs/features/feature-mcp-server.md"
        ]
    }
];

export const workflows: WorkflowStep[] = [
    {
        title: "Local development",
        steps: [
            "Clone the repository and install dependencies (`npm install`).",
            "Start the development server via `npm run dev`.",
            "Verify routes in the browser (`/` for the map, `/documentation` for docs).",
            "Always run `npm run build` before committing and fix any errors."
        ]
    },
    {
        title: "Maintain documentation",
        steps: [
            "Identify feature or UI changes.",
            "Update both README.md and the documentation page (adjust the 'Feature highlights' section).",
            "Extend the 'Workflows & quality' area when new scripts or processes appear.",
            "Create a pull request with a short summary and a list of executed checks."
        ]
    }
];

export const qualityGates: string[] = [
    "`npm run build` must finish without errors.",
    "Provide screenshots when UI changes are visible.",
    "Test query parameters and routing scenarios (especially `/` and `/documentation`)."
];

export const techStack: string[] = [
    "Vite 7 as build and dev server",
    "React 19 with React Router 7",
    "TypeScript 5 in strict mode",
    "React Query for server state management",
    "Mantine 8 as UI library",
    "MapLibre GL for map rendering"
];
