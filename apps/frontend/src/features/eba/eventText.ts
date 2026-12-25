import type { EbaEvent } from "../../shared/api/queries";

const OUTCOME: Record<string, string> = {
    BESCHLUSS: "Planfeststellungsbeschluss",
    PLANGENEHMIGUNG: "Plangenehmigung",
    PLANVERZICHT: "Planverzicht",
    ABGELEHNT: "Antrag abgelehnt",
};

/** "2027-01-11" → "11.01.2027" */
export function germanDate(iso: string | null | undefined): string {
    if (!iso) return "–";
    const [year, month, day] = iso.slice(0, 10).split("-");
    return `${day}.${month}.${year}`;
}

export function outcomeLabel(outcome: string): string {
    return OUTCOME[outcome] ?? outcome;
}

/** One line of the change log in German. */
export function eventText(event: Pick<EbaEvent, "kind" | "old_value" | "new_value">): string {
    const from = event.old_value ?? "";
    const to = event.new_value ?? "";
    switch (event.kind) {
        case "NEW_PROCEDURE":
            return `Neues Verfahren (${to})`;
        case "STATUS_CHANGED":
            return `Status: ${from} → ${to}`;
        case "PARTICIPATION_OPENED":
            return "Öffentlichkeitsbeteiligung eröffnet";
        case "DEADLINE_CHANGED":
            return `Einwendungsfrist: ${germanDate(from)} → ${germanDate(to)}`;
        case "DOCUMENT_ADDED":
            return `Dokument neu: ${to}`;
        case "DOCUMENT_REMOVED":
            return `Dokument nicht mehr abrufbar: ${from}`;
        case "DECISION":
            return `Entscheidung erkannt: ${outcomeLabel(to)}`;
        case "PROCEDURE_REMOVED":
            return "Verfahren nicht mehr in der Liste des Portals";
        case "PROCEDURE_RETURNED":
            return "Verfahren wieder in der Liste des Portals";
        default:
            return event.kind;
    }
}
