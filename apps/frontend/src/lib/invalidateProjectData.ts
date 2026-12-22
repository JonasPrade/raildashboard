import type { QueryClient } from "@tanstack/react-query";

import { queryKeys } from "../shared/api/queries";

/**
 * Every view that is derived from project data. The backend recomputes much of
 * it as a side effect (parent geometry and planning state, FinVe and import
 * links), so no single mutation can reliably name what it changed. All of them
 * are marked stale after every successful write instead; only the ones on
 * screen are fetched again. Edit drafts (parse results) are left alone so a
 * refetch cannot overwrite what is being typed.
 *
 * A new query that shows project data belongs in this list.
 */
export const PROJECT_DATA_KEYS: ReadonlyArray<readonly unknown[]> = [
    queryKeys.projects, // lists, options, subprojects
    ["project"],
    queryKeys.projectGroups, // list, map, timeline
    queryKeys.progress, // planning state, conflicts, subproject timeline
    queryKeys.projectDrafts,
    queryKeys.projectArchive,
    ["projectReplacement"],
    queryKeys.sammelFinveProgress,
    ["project-finves"],
    queryKeys.finves,
    ["project-bvwp"],
    queryKeys.projectVib,
    queryKeys.vibEntriesConfirmed,
    queryKeys.vibReports,
    ["project-changelog"],
    queryKeys.gvfgPrograms,
    ["project-gvfg"],
    ["project-bauportal"],
    queryKeys.infraplanPublic,
    ["project-constituencies"],
    queryKeys.haushaltUnmatched,
    queryKeys.adminUnassignedFinves,
    queryKeys.adminUnassignedVibEntries,
    queryKeys.adminUnassignedGvfgEntries,
    queryKeys.adminUnassignedInfraplanEntries,
    queryKeys.adminDismissedAssignments,
];

export function invalidateProjectData(client: QueryClient) {
    for (const queryKey of PROJECT_DATA_KEYS) {
        client.invalidateQueries({ queryKey });
    }
}
