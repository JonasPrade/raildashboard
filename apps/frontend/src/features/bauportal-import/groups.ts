import type { BauportalEntry } from "../../shared/api/queries";

/** Work queue an entry belongs to on the review page. */
export type Group = "ready" | "check" | "none" | "done";

export function groupOf(entry: BauportalEntry): Group {
    if (entry.confirmed || entry.no_project) return "done";
    if (entry.project_id != null || entry.match_kind === "sicher") return "ready";
    return entry.match_kind === "pruefen" ? "check" : "none";
}

/** Project the row would be confirmed with: the assigned one, else the clear match. */
export function effectiveProjectId(entry: BauportalEntry): number | null {
    if (entry.project_id != null) return entry.project_id;
    return entry.match_kind === "sicher" ? (entry.suggested_project_id ?? null) : null;
}
