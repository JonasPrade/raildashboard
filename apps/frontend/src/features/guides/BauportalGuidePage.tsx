import GuideRenderer from "./GuideRenderer";
import type { GuideDef } from "./guideContent";

const DEF: GuideDef = {
    slug: "bauportal",
    title: "Anleitung: DB-Bauportal abrufen",
    chip: "Schritt für Schritt",
    intro: `Wie du den aktuellen Bau- und Planungsstand aus der offenen Bauportal-API der Deutschen Bahn abrufst, prüfst und den Projekten zuordnest.`,
    prerequisites: `- Du bist als **Editor** oder **Admin** eingeloggt (Recht „Planungsstand bearbeiten").
- Die Bauportal-API ist vom Server aus erreichbar.`,
    steps: [
        {
            key: "abrufen",
            title: "Aktuellen Stand abrufen",
            body: `Das Dashboard holt die Einträge **jede Nacht um 02:40 Uhr von selbst** aus der offenen Bauportal-API der Deutschen Bahn. Wechselt dabei der Status eines bestätigten Eintrags, wird der Planungsstand des Projekts sofort neu berechnet. Ob der letzte Lauf geklappt hat, steht unter [Systemstatus](/admin/system) → „Zeitgesteuerte Abrufe".

Für einen Abruf zwischendurch gehe zu [DB-Bauportal](/admin/bauportal-import) und klicke auf **„Bauportal abrufen"**. Der Abruf läuft im Hintergrund; die Meldung danach zeigt, wie viele Einträge insgesamt geholt, neu angelegt und aktualisiert wurden und wie viele den Status gewechselt haben. Ein erneuter Abruf aktualisiert bestehende Einträge (Status/Zeitangaben), ohne deine bestätigten Zuordnungen zu verlieren.`,
        },
        {
            key: "pruefen",
            title: "Vorschläge prüfen und Projekte zuordnen",
            body: `Die Tabelle zeigt pro Bauportal-Eintrag: den Kurztitel (mit Link zum Bauportal), die abgeleitete **Phase**, den Bauzeitraum und ein Feld zur Projektzuordnung.

- Die Phase wird aus dem Bauportal-Status gemappt (z. B. \`Bau\`, \`In Betrieb\`). Steht dort **„kein Beitrag"**, liefert der Status keine verwertbare Phase — solche Einträge müssen nicht übernommen werden.
- Die Liste ist in vier Stapel geteilt: **Sicher** (ein Projekt passt eindeutig, \`✦\`), **Prüfen** (mögliche Projekte stehen als Knöpfe unter dem Auswahlfeld), **Ohne Projekt** (kein passendes Projekt gefunden, z. B. eine einzelne Brücke oder ein Stellwerk) und **Erledigt**.
- Passt keines, klicke **„Kein Projekt"**. Der Eintrag verschwindet aus den offenen Stapeln; das Badge \`kein Projekt\` nimmt das zurück.
- Gibt es das Projekt noch nicht, kannst du über **„Projekt fehlt?"** direkt einen **Projekt-Entwurf** anlegen; er wird dem Eintrag zugeordnet und bleibt zunächst unbestätigt (fertigstellen: [Anleitung: Projekt anlegen](/admin/anleitungen/projekt-anlegen)).`,
            exampleKey: "bauportal-table",
        },
        {
            key: "uebernehmen",
            title: "Übernehmen",
            body: `In der Spalte **Übernehmen** bestätigst du genau diese Zeile. Ohne Zuordnung steht dort das graue Badge \`offen\`, nach dem Bestätigen das grüne Badge \`aktiv\` (Klick darauf nimmt die Übernahme wieder zurück).

Im Stapel **Sicher** bestätigt **„Alle übernehmen (N)"** alle Zeilen auf einen Schlag, im Stapel **Ohne Projekt** legt **„Alle ohne Projekt ablegen (N)"** sie gesammelt ab. Überfliege die Liste vorher: Beides sind Vorschläge und lassen sich je Zeile zurücknehmen.

> [!blue] Was dabei entsteht
> Jede bestätigte Zuordnung erzeugt eine abgeleitete **Beobachtung** mit der Quelle \`Bauportal\`. Wie stark sie den angezeigten Stand beeinflusst, entscheidet die [Ableitung](/admin/anleitungen/projektfortschritt) (der neueste Bericht gewinnt, innerhalb eines Jahres das Vertrauen; mit 0.8 darf das Bauportal VIB und FinVe auch zurückstufen, gemeldet als Konflikt).`,
        },
    ],
    troubleshooting: [
        {
            key: "ts-laeuft-bereits",
            title: '„Läuft bereits seit …"',
            body: `Ein Abruf läuft schon — der nächtliche oder einer, den jemand anderes gestartet hat. Ein paar Minuten warten und die Seite neu laden; die neuen Einträge erscheinen dann von selbst.`,
        },
        {
            key: "ts-api-down",
            title: '„Abruf fehlgeschlagen — API nicht erreichbar"',
            body: `Die Bauportal-API antwortet nicht (temporär offline oder vom Server aus nicht erreichbar). Bei Netzfehlern versucht das Dashboard es bis zu dreimal (nach 1, 4 und 16 Minuten), bevor der Lauf als Fehler gilt. Später erneut versuchen; besteht das Problem fort, einen Administrator hinzuziehen.`,
        },
        {
            key: "ts-kein-beitrag",
            title: 'Ein Eintrag zeigt „kein Beitrag"',
            body: `Der Bauportal-Status lässt sich nicht auf eine Leistungsphase abbilden (z. B. rein informative Einträge). Solche Zeilen liefern keine sinnvolle Beobachtung und können offen bleiben.`,
        },
    ],
};

export default function BauportalGuidePage() {
    return <GuideRenderer def={DEF} />;
}
