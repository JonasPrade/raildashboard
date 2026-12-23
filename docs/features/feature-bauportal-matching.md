# Bauportal-Zuordnung: Vorschläge und Prüfstapel

Status: umgesetzt (2026-12-22). Ergänzt `feature-project-progress.md` → „DB-Bauportal“.

## Problem
Stand 22.12.2026: 306 Einträge, 285 unbestätigt und damit wirkungslos. Der alte Abgleich (reine
Zeichenähnlichkeit) machte 80 Vorschläge, davon nur rund 35 richtige („Görlitz Bahnhof“ →
„Bahnhof Haste“), und füllte sie in die Zuordnung vor. Die meisten Einträge (einzelne Brücken,
Stellwerke, Bahnübergänge) haben gar kein Projekt, was sich nicht festhalten ließ.

## Verhalten
- `services/bauportal_matching` unterscheidet drei Titelformen: einzelne Anlage (gleicher Ort
  **und** gleiche Anlagenart), Strecke (beide Endpunkte) und Eigenname (vollständig enthalten).
  Namen und Aliasse zählen, archivierte Projekte nicht.
- Urteil je offenem Eintrag: `sicher` (ein eindeutiges Projekt), `pruefen` (bis zu drei Kandidaten),
  `keins`. Es wird beim Lesen berechnet, neue oder umbenannte Projekte wirken also sofort.
- `project_id` trägt nur, was ein Mensch oder Agent zugeordnet hat. Nichts wird automatisch
  bestätigt.
- `no_project` hält fest, dass es kein Projekt gibt. Eine Zuordnung hebt die Markierung auf.
- Sammelschritte wirken nur auf die mitgegebenen Einträge: „Alle übernehmen“ (zugeordnet oder
  `sicher`), „Alle ohne Projekt ablegen“.

## Messung (22.12.2026, 285 offene Einträge)
Vergleichsmaßstab ist eine Handzuordnung durch Claude (nicht von einem Menschen geprüft):
207 ohne Projekt, 47 mit Projekt, 31 unklar. Die Regeln wurden an der Hälfte mit gerader
Eintrags-Id abgestimmt.

| Urteil | Einträge | Ergebnis |
|---|---|---|
| sicher | 28 | 23 richtig, 0 falsch, 5 im Maßstab unklar |
| keins | 208 | 188 richtig, 9 übersehene Projekte, 11 unklar |
| pruefen | 49 | 13 richtiges Projekt unter den Kandidaten |

## Offen
Die Linienführung des Bauportals (`raw_json.polyline`) wird noch nicht mit der Projektgeometrie
verglichen. Das wäre der nächste Hebel für die übersehenen und unklaren Fälle.
