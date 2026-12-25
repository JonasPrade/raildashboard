import { useCallback } from "react";
import { type QueryClient, queryOptions, useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";

import { api } from "./client";
import type { components } from "./types.gen";

function mergeDefined<T extends object>(entry: T, patch: object): T {
    const next = { ...entry } as Record<string, unknown>;
    for (const [key, value] of Object.entries(patch)) {
        if (value !== undefined) next[key] = value;
    }
    return next as T;
}

/**
 * Single source of truth for react-query cache keys. A typo'd string literal
 * silently breaks invalidation, so keys live only here: bare arrays are also
 * the prefix that matches every parameterised variant (e.g. queryKeys.progress
 * invalidates all per-project progress queries).
 */
export const queryKeys = {
    textTypes: ["textTypes"],
    textCategories: ["textCategories"],
    projects: ["projects"],
    // Nested under `projects` on purpose: every existing
    // invalidateQueries(queryKeys.projects) then refreshes the picker list too.
    projectOptions: ["projects", "options"],
    subprojects: (parentId: number) => ["projects", "subprojects", parentId] as const,
    project: (id: number) => ["project", id] as const,
    // Prefix of every per-project text list (refetched on login: internal texts).
    allProjectTexts: ["projectTexts"],
    projectTexts: (projectId: number) => ["projectTexts", projectId] as const,
    projectDrafts: ["projectDrafts"],
    projectArchive: ["projectArchive"],
    projectReplacement: (id: number) => ["projectReplacement", id] as const,
    projectGroups: ["projectGroups"],
    // Nested under `projectGroups`: invalidating the group list refreshes the
    // map geometries as well.
    projectGroupGeometries: (groupId: number, onlySuperior: boolean) =>
        ["projectGroups", "geometries", groupId, onlySuperior] as const,
    projectGroupTimeline: (groupId: number, onlySuperior: boolean) =>
        ["projectGroups", "timeline", groupId, onlySuperior] as const,
    appSettings: ["appSettings"],
    projectRoutes: (projectId: number) => ["projectRoutes", projectId] as const,
    progress: ["project-progress"],
    progressFor: (projectId: number) => ["project-progress", projectId] as const,
    // Nested under `progress`: any progress mutation refreshes the subproject timeline.
    subprojectsTimeline: (projectId: number) =>
        ["project-progress", "subprojects-timeline", projectId] as const,
    // Nested under `progress`: any progress mutation refreshes the conflict list.
    progressConflicts: ["project-progress", "conflicts"],
    sammelFinveProgress: ["sammel-finve-progress"],
    projectFinves: (projectId: number) => ["project-finves", projectId] as const,
    // Prefix-matches projectFinves, so invalidating that also refreshes this.
    projectFinvesWithSubprojects: (projectId: number) => ["project-finves", projectId, "with-subprojects"] as const,
    projectBvwp: (projectId: number) => ["project-bvwp", projectId] as const,
    projectVib: ["project-vib"],
    projectVibFor: (projectId: number) => ["project-vib", projectId] as const,
    projectChangelog: (projectId: number) => ["project-changelog", projectId] as const,
    projectTextChangelog: (projectId: number) => ["project-text-changelog", projectId] as const,
    finves: ["finves"],
    // Nested under `finves`: a FinVe change refreshes the year comparison too.
    sammelFinveYears: (finveId: number) => ["finves", finveId, "sammel-years"] as const,
    users: ["users"],
    userOptions: ["user-options"],
    roles: ["roles"],
    permissions: ["permissions"],
    // Nested under `apiKeys`: invalidating the own list refreshes the admin overview too.
    apiKeys: ["api-keys"],
    allApiKeys: ["api-keys", "all"],
    gvfgParseResults: ["gvfg-parse-results"],
    gvfgParseResult: (id: number) => ["gvfg-parse-result", id] as const,
    gvfgPrograms: ["gvfg-programs"],
    gvfgProgramEntries: (programId: number) => ["gvfg-programs", programId, "entries"] as const,
    projectGvfg: (projectId: number, withSubprojects: boolean) =>
        ["project-gvfg", projectId, withSubprojects] as const,
    haushaltParseResults: ["haushalt-parse-results"],
    haushaltParseResult: (id: number) => ["haushalt-parse-result", id] as const,
    haushaltUnmatched: ["haushalt-unmatched"],
    haushaltUnmatchedFor: (resolved?: boolean) => ["haushalt-unmatched", resolved] as const,
    taskStatus: (taskId: string | null) => ["task-status", taskId] as const,
    workerHealth: ["worker-health"],
    routingHealth: ["routing-health"],
    routineJobs: ["routine-jobs"],
    vibParseResult: (taskId: string | null) => ["vib-parse-result", taskId] as const,
    vibReports: ["vib-reports"],
    vibDrafts: ["vib-drafts"],
    vibEntry: (entryId: number | null) => ["vib-entry", entryId] as const,
    vibEntriesConfirmed: ["vib-entries-confirmed"],
    vibAiAvailable: ["vib-ai-available"],
    vibOcrAvailable: ["vib-ocr-available"],
    adminUnassignedFinves: ["admin-unassigned-finves"],
    adminUnassignedVibEntries: ["admin-unassigned-vib-entries"],
    adminUnassignedGvfgEntries: ["admin-unassigned-gvfg-entries"],
    adminUnassignedInfraplanEntries: ["admin-unassigned-infraplan-entries"],
    adminDismissedAssignments: ["admin-dismissed-assignments"],
    infraplanParseResults: ["infraplan-parse-results"],
    infraplanParseResult: (id: number) => ["infraplan-parse-result", id] as const,
    infraplanReports: ["infraplan-reports"],
    infraplanKpis: ["infraplan-kpis"],
    infraplanKpiValues: (year: number) => ["infraplan-kpi-values", year] as const,
    // Public views: nested under one prefix so a confirm/delete refreshes all.
    infraplanPublic: ["infraplan-public"],
    infraplanPublicReports: ["infraplan-public", "reports"],
    infraplanPublicEntries: (year: number) => ["infraplan-public", "entries", year] as const,
    infraplanPublicKpis: ["infraplan-public", "kpis"],
    projectInfraplan: (projectId: number) => ["infraplan-public", "project", projectId] as const,
    // InfraGO-Zustandsbericht: public views under one prefix, the import views under another.
    conditionPublic: ["condition-public"],
    conditionPublicReports: ["condition-public", "reports"],
    conditionPublicYear: (year: number) => ["condition-public", "year", year] as const,
    conditionPublicSeries: ["condition-public", "series"],
    conditionImport: ["condition-import"],
    conditionImportReports: ["condition-import", "reports"],
    conditionImportValues: (year: number) => ["condition-import", "values", year] as const,
    conditionImportCheck: (year: number) => ["condition-import", "check", year] as const,
    conditionImportClasses: ["condition-import", "classes"],
    projectBauportal: (projectId: number) => ["project-bauportal", projectId] as const,
    ebaChanges: ["eba", "changes"],
    ebaProcedures: ["eba", "procedures"],
    ebaProceduresFor: (view: string, search: string, offset: number) =>
        ["eba", "procedures", view, search, offset] as const,
    projectEbaAll: ["project-eba"],
    projectEba: (projectId: number) => ["project-eba", projectId] as const,
    ebaParticipations: ["eba", "participations"],
    bauportalEntries: ["bauportal-entries"],
    bauportalEntriesFor: (onlyUnconfirmed: boolean) => ["bauportal-entries", onlyUnconfirmed] as const,
    mediaEntries: ["media-entries"],
    mediaEntriesFor: (onlyUnconfirmed: boolean) => ["media-entries", onlyUnconfirmed] as const,
    fuldaEntries: ["fulda-entries"],
    fuldaEntriesFor: (onlyUnconfirmed: boolean, year: number | null) =>
        ["fulda-entries", onlyUnconfirmed, year] as const,
    fuldaYears: ["fulda-years"],
    fuldaYearSummaries: ["fulda-year-summaries"],
    fuldaCategories: ["fulda-categories"],
    operationalPoints: (q: string) => ["operational-points", q] as const,
    todos: ["todos"],
    // Under the "todos" prefix so every task mutation refreshes them too.
    todoTags: ["todos", "tags"],
    todoHistory: (todoId: number) => ["todos", "history", todoId] as const,
    todoComments: (todoId: number) => ["todos", "comments", todoId] as const,
    guideOverrides: (guideSlug: string) => ["guide-overrides", guideSlug] as const,
    parliamentStatus: ["parliament-status"],
    projectConstituencies: (projectId: number) => ["project-constituencies", projectId] as const,
    politicians: ["politicians"],
    politiciansFiltered: (query: string, committee: string | null, fraction: string | null) =>
        ["politicians", query, committee, fraction] as const,
    politician: (mandateId: number) => ["politician", mandateId] as const,
    constituencies: ["constituencies"],
    constituency: (constituencyId: number) => ["constituency", constituencyId] as const,
    constituencyGeojson: ["constituency-geojson"],
} as const;

type InvalidateKeys<TData, TVariables> =
    | ReadonlyArray<readonly unknown[]>
    | ((data: TData, variables: TVariables) => ReadonlyArray<readonly unknown[]>);

/**
 * The standard mutation shape: run ``mutationFn``, then invalidate a fixed
 * (or variables-derived) set of query keys. Covers every mutation without
 * extra cache writes; hooks with setQueryData/optimistic logic stay explicit.
 */
export function useInvalidatingMutation<TData, TVariables = void>(
    mutationFn: (variables: TVariables) => Promise<TData>,
    keys: InvalidateKeys<TData, TVariables>,
) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn,
        onSuccess: (data, variables) => {
            const resolved = typeof keys === "function" ? keys(data, variables) : keys;
            for (const key of resolved) {
                queryClient.invalidateQueries({ queryKey: key });
            }
        },
    });
}

/**
 * PATCH one entry of a cached list optimistically: cancel in-flight fetches,
 * snapshot every matching list, merge the patch into the entry (defined keys
 * only), roll back on error and refetch on settle. Shared by the Bauportal and
 * Fulda review tables.
 */
function useOptimisticEntryPatch<TEntry extends { id: number }, TData, TPatch extends object>(config: {
    listKey: readonly unknown[];
    settledKeys: ReadonlyArray<readonly unknown[]>;
    mutationFn: (variables: { entryId: number; data: TPatch }) => Promise<TData>;
}) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: config.mutationFn,
        onMutate: async ({ entryId, data }) => {
            await queryClient.cancelQueries({ queryKey: config.listKey });
            const snapshots = queryClient.getQueriesData<TEntry[]>({ queryKey: config.listKey });
            queryClient.setQueriesData<TEntry[]>({ queryKey: config.listKey }, (old) =>
                old ? old.map((e) => (e.id === entryId ? mergeDefined(e, data) : e)) : old,
            );
            return { snapshots };
        },
        onError: (_err, _vars, context) => {
            context?.snapshots?.forEach(([key, value]) => queryClient.setQueryData(key, value));
        },
        onSettled: () => {
            for (const key of config.settledKeys) {
                queryClient.invalidateQueries({ queryKey: key });
            }
        },
    });
}

export type Project = components["schemas"]["ProjectSchema"];
export type ProjectOption = components["schemas"]["ProjectOptionSchema"];
export type ProjectGroup = components["schemas"]["ProjectGroupSchema"];
/** A project as the group list delivers it: metadata only, no geometry. */
export type ProjectListItem = components["schemas"]["ProjectListItem"];
export type ProjectGroupGeometries = components["schemas"]["ProjectGroupGeometriesSchema"];
/** Stored lane and overlap partners of a project (feature-map-overlapping-geometries.md → B1). */
export type MapLane = components["schemas"]["MapLaneSchema"];
/**
 * What overview cards (list card, map popup) render: any subset of a project's
 * fields. Full `Project`s fit, and so do list items expanded with
 * `withActiveFeatures` (which also carry the stored headline phase).
 */
export type ProjectOverview = Partial<Omit<Project, "id" | "name">> &
    Partial<
        Pick<
            ProjectListItem,
            | "headline_phase"
            | "headline_phase_min"
            | "unknown_subprojects"
            | "lifecycle_status"
            | "construction_start_date"
            | "construction_start_precision"
            | "commissioning_date"
            | "commissioning_precision"
        >
    > & { id?: number | null; name: string };
export type ProjectRoute = components["schemas"]["RouteOut"];
export type User = components["schemas"]["UserRead"];
export type Role = components["schemas"]["RoleRead"];
export type Permission = components["schemas"]["PermissionSchema"];
export type ApiKey = components["schemas"]["ApiKeyRead"];
export type ApiKeyCreated = components["schemas"]["ApiKeyCreated"];

export type ProjectUpdatePayload = components["schemas"]["ProjectUpdate"];

// ---------------------------------------------------------------------------
// Project texts
// ---------------------------------------------------------------------------

export type ProjectTextType = components["schemas"]["ProjectTextTypeSchema"];

export type ProjectTextCategory = components["schemas"]["ProjectTextCategorySchema"];

export type ProjectTextCategoryCreate = components["schemas"]["ProjectTextCategoryCreate"];

export type TextAttachment = components["schemas"]["TextAttachmentSchema"];

export type ProjectText = components["schemas"]["ProjectTextSchema"];

export type ProjectTextCreate = components["schemas"]["ProjectTextCreate"];

export type ProjectTextUpdate = components["schemas"]["ProjectTextUpdate"];

export function useTextTypes() {
    return useQuery({
        queryKey: queryKeys.textTypes,
        queryFn: () => api<ProjectTextType[]>("/api/v1/text_types"),
    });
}

export function useCreateTextType() {
    return useInvalidatingMutation(
        (name: string) =>
            api<ProjectTextType>("/api/v1/text_types", {
                method: "POST",
                json: { name },
            }),
        [queryKeys.textTypes],
    );
}

export function useTextCategories() {
    return useQuery({
        queryKey: queryKeys.textCategories,
        queryFn: () => api<ProjectTextCategory[]>("/api/v1/text_categories"),
    });
}

export function useCreateTextCategory() {
    return useInvalidatingMutation(
        (payload: ProjectTextCategoryCreate) =>
            api<ProjectTextCategory>("/api/v1/text_categories", {
                method: "POST",
                json: payload,
            }),
        [queryKeys.textCategories],
    );
}

export function useProjectTexts(projectId: number) {
    return useQuery({
        queryKey: queryKeys.projectTexts(projectId),
        enabled: Number.isFinite(projectId),
        queryFn: () =>
            api<ProjectText[]>(`/api/v1/projects/${projectId}/texts`),
    });
}

export function useCreateProjectText(projectId: number) {
    return useInvalidatingMutation(
        (payload: ProjectTextCreate) =>
            api<ProjectText>(`/api/v1/projects/${projectId}/texts`, {
                method: "POST",
                json: payload,
            }),
        [queryKeys.projectTexts(projectId)],
    );
}

export function useUpdateProjectText(projectId: number) {
    return useInvalidatingMutation(
        ({ textId, payload }: { textId: number; payload: ProjectTextUpdate }) =>
            api<ProjectText>(`/api/v1/projects/texts/${textId}`, {
                method: "PATCH",
                json: payload,
            }),
        [queryKeys.projectTexts(projectId)],
    );
}

export function useDeleteProjectText(projectId: number) {
    return useInvalidatingMutation(
        (textId: number) =>
            api<void>(`/api/v1/projects/texts/${textId}`, { method: "DELETE" }),
        [queryKeys.projectTexts(projectId)],
    );
}

export function useUploadTextAttachment(projectId: number) {
    return useInvalidatingMutation(
        ({ textId, file }: { textId: number; file: File }) => {
            const formData = new FormData();
            formData.append("file", file);
            // No Content-Type header — browser sets multipart/form-data with boundary
            return api<TextAttachment>(`/api/v1/projects/texts/${textId}/attachments`, {
                method: "POST",
                body: formData,
            });
        },
        [queryKeys.projectTexts(projectId)],
    );
}

export function useDeleteTextAttachment(projectId: number) {
    return useInvalidatingMutation(
        ({ textId, attachmentId }: { textId: number; attachmentId: number }) =>
            api<void>(`/api/v1/projects/texts/${textId}/attachments/${attachmentId}`, {
                method: "DELETE",
            }),
        [queryKeys.projectTexts(projectId)],
    );
}

export function useProjects() {
    return useQuery({
        queryKey: queryKeys.projects,
        queryFn: () => api<Project[]>("/api/v1/projects/"),
    });
}

/**
 * Direct subprojects of a project, in full (the detail page renders them on the
 * map and as summary cards). Scoped to one parent instead of fetching every
 * project and filtering client-side.
 */
export function useSubprojects(projectId: number) {
    return useQuery({
        queryKey: queryKeys.subprojects(projectId),
        enabled: Number.isFinite(projectId),
        queryFn: () => api<Project[]>(`/api/v1/projects/${projectId}/subprojects`),
    });
}

/**
 * Minimal project list (id, name, number, parent) for pickers and dropdowns.
 *
 * Prefer this over {@link useProjects} wherever the full project record is not
 * rendered: `ProjectSchema` carries `geojson_representation`, which dominates
 * the payload and is pure waste for a select box.
 */
export function useProjectOptions({ enabled = true }: { enabled?: boolean } = {}) {
    return useQuery({
        queryKey: queryKeys.projectOptions,
        enabled,
        queryFn: () => api<ProjectOption[]>("/api/v1/projects/options"),
    });
}

// ---------------------------------------------------------------------------
// Project progress / planning state (Planungsstand)
// ---------------------------------------------------------------------------

export type ProjectProgress = components["schemas"]["ProjectProgressSchema"];
export type ProgressObservation = components["schemas"]["ProgressObservationSchema"];
export type ProgressObservationCreate = components["schemas"]["ProgressObservationCreate"];
export type ProjectProgressUpdate = components["schemas"]["ProjectProgressUpdate"];
export type TrackDocument = components["schemas"]["TrackDocumentSchema"];
export type SourceContribution = components["schemas"]["SourceContributionSchema"];
export type PhaseConflict = components["schemas"]["PhaseConflictSchema"];
export type ProgressConflictRow = components["schemas"]["ProgressConflictRowSchema"];
export type ProgressChild = components["schemas"]["ProgressChildSchema"];
export type ProgressForecast = components["schemas"]["ProgressForecastSchema"];
export type ForecastStep = components["schemas"]["ForecastStepSchema"];

export function useProjectProgress(projectId: number) {
    return useQuery({
        queryKey: queryKeys.progressFor(projectId),
        enabled: Number.isFinite(projectId),
        queryFn: () => api<ProjectProgress>(`/api/v1/projects/${projectId}/progress`),
    });
}

export function useUpdateProjectProgress(projectId: number) {
    return useInvalidatingMutation(
        (payload: ProjectProgressUpdate) =>
            api<ProjectProgress>(`/api/v1/projects/${projectId}/progress`, {
                method: "PATCH",
                json: payload,
            }),
        [queryKeys.progressFor(projectId), queryKeys.projectChangelog(projectId)],
    );
}

export function useAddProgressObservation(projectId: number) {
    return useInvalidatingMutation(
        (payload: ProgressObservationCreate) =>
            api<ProjectProgress>(`/api/v1/projects/${projectId}/progress/observations`, {
                method: "POST",
                json: payload,
            }),
        [queryKeys.progressFor(projectId), queryKeys.projectChangelog(projectId)],
    );
}

export type ProgressObservationUpdate = components["schemas"]["ProgressObservationUpdate"];

export function useUpdateProgressObservation(projectId: number) {
    return useInvalidatingMutation(
        ({ observationId, payload }: { observationId: number; payload: ProgressObservationUpdate }) =>
            api<ProjectProgress>(`/api/v1/projects/${projectId}/progress/observations/${observationId}`, {
                method: "PATCH",
                json: payload,
            }),
        [queryKeys.progressFor(projectId), queryKeys.projectChangelog(projectId)],
    );
}

export function useDeleteProgressObservation(projectId: number) {
    return useInvalidatingMutation(
        (observationId: number) =>
            api<ProjectProgress>(
                `/api/v1/projects/${projectId}/progress/observations/${observationId}`,
                { method: "DELETE" },
            ),
        [queryKeys.progressFor(projectId), queryKeys.projectChangelog(projectId)],
    );
}

export type SammelFinveProgress = components["schemas"]["SammelFinveProgressSchema"];

export function useSammelFinveProgress() {
    return useQuery({
        queryKey: queryKeys.sammelFinveProgress,
        queryFn: () => api<SammelFinveProgress[]>("/api/v1/finves/sammel-progress"),
    });
}

export function useSetFinveProgressPhase() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({ finveId, phase }: { finveId: number; phase: string | null }) =>
            api<SammelFinveProgress[]>(`/api/v1/finves/${finveId}/progress-phase`, {
                method: "PATCH",
                json: { progress_phase: phase },
            }),
        onSuccess: (data) => {
            queryClient.setQueryData(queryKeys.sammelFinveProgress, data);
            // A changed mapping affects derived progress on linked projects.
            queryClient.invalidateQueries({ queryKey: queryKeys.progress });
        },
    });
}

export function useProgressConflicts(enabled = true) {
    return useQuery({
        queryKey: queryKeys.progressConflicts,
        queryFn: () => api<ProgressConflictRow[]>("/api/v1/admin/progress-conflicts"),
        enabled,
    });
}

/** Recompute the planning state of every project (Celery) — after a deploy
 *  that changes the derivation; returns the task id to poll. */
export function useStartProgressRecomputeAll() {
    return useMutation({
        mutationFn: () => api<TaskLaunchResponse>("/api/v1/admin/progress-recompute", { method: "POST" }),
    });
}

export function useRecomputeProgress(projectId: number) {
    return useInvalidatingMutation(
        () =>
            api<ProjectProgress>(`/api/v1/projects/${projectId}/progress/recompute`, {
                method: "POST",
            }),
        [queryKeys.progressFor(projectId)],
    );
}

function projectQueryOptions(id: number) {
    return queryOptions({
        queryKey: queryKeys.project(id),
        enabled: Number.isFinite(id),
        queryFn: () =>
            api<Project>("/api/v1/projects/:project_id", {
                params: { path: { project_id: id } },
            }),
    });
}

export function useProject(id: number, { enabled = true }: { enabled?: boolean } = {}) {
    const options = projectQueryOptions(id);
    return useQuery({ ...options, enabled: enabled && Number.isFinite(id) });
}

/**
 * Returns a callback that warms the cache for a project detail page — wire it
 * to hover/focus of links so the page opens without a loading spinner.
 * prefetchQuery is a no-op while the cached entry is still fresh.
 */
export function usePrefetchProject() {
    const queryClient = useQueryClient();
    return useCallback(
        (id: number) => {
            if (!Number.isFinite(id)) return;
            void queryClient.prefetchQuery(projectQueryOptions(id));
        },
        [queryClient],
    );
}

export function useProjectGroups() {
    return useQuery({
        queryKey: queryKeys.projectGroups,
        queryFn: () => api<ProjectGroup[]>("/api/v1/project_groups/"),
    });
}

type GeometriesQueryResult = { data?: ProjectGroupGeometries; isPending: boolean; isError: boolean };

// Module-level so react-query can memoise the combined result: an inline
// function would build a new Map on every render and re-trigger the map update.
function combineGeometries(results: GeometriesQueryResult[]) {
    const geometries = new Map<number, unknown>();
    const lanes = new Map<number, MapLane>();
    for (const result of results) {
        for (const [id, geometry] of Object.entries(result.data?.geometries ?? {})) {
            geometries.set(Number(id), geometry);
        }
        for (const [id, lane] of Object.entries(result.data?.lanes ?? {})) {
            lanes.set(Number(id), lane);
        }
    }
    return {
        geometries,
        lanes,
        isLoading: results.some((result) => result.isPending),
        isError: results.some((result) => result.isError),
    };
}

/**
 * Simplified map geometries for the given groups, one request (and cache
 * entry) per group so toggling a group only loads that group. Returns a
 * merged `projectId → GeoJSON` map, the projects' lanes for parallel drawing
 * and whether any group is still loading.
 */
export function useProjectGroupGeometries(groupIds: number[], onlySuperior: boolean) {
    return useQueries({
        queries: groupIds.map((groupId) => ({
            queryKey: queryKeys.projectGroupGeometries(groupId, onlySuperior),
            queryFn: () =>
                api<ProjectGroupGeometries>(
                    `/api/v1/project_groups/${groupId}/geometries?only_superior=${onlySuperior}`,
                ),
        })),
        combine: combineGeometries,
    });
}

export type ProjectGroupTimeline = components["schemas"]["ProjectGroupTimelineSchema"];
export type ProjectTimeline = components["schemas"]["ProjectTimelineSchema"];
export type TimelineMilestone = components["schemas"]["TimelineMilestoneSchema"];
export type TimelinePeriod = components["schemas"]["TimelinePeriodSchema"];
export type TimelinePendingPart = components["schemas"]["TimelinePendingPartSchema"];

/**
 * Timeline over several groups: one request (and cache entry) per group, the
 * rows merged so a project in two groups appears once. ``without_dates_count``
 * is left to the caller, which knows the merged project set.
 */
export function useProjectGroupsTimeline(groupIds: number[], onlySuperior: boolean) {
    return useQueries({
        queries: groupIds.map((groupId) => ({
            queryKey: queryKeys.projectGroupTimeline(groupId, onlySuperior),
            queryFn: () =>
                api<ProjectGroupTimeline>(
                    `/api/v1/project_groups/${groupId}/timeline?only_superior=${onlySuperior}`,
                ),
        })),
        combine: combineTimelines,
    });
}

export type SubprojectsTimeline = components["schemas"]["SubprojectsTimelineSchema"];

/** Timeline rows of a project's direct subprojects; loads only while ``enabled``. */
export function useSubprojectsTimeline(projectId: number, enabled: boolean) {
    return useQuery({
        queryKey: queryKeys.subprojectsTimeline(projectId),
        enabled: enabled && Number.isFinite(projectId),
        queryFn: () => api<SubprojectsTimeline>(`/api/v1/projects/${projectId}/subprojects/timeline`),
    });
}

type TimelineQueryResult = { data?: ProjectGroupTimeline; isPending: boolean; isError: boolean };

function combineTimelines(results: TimelineQueryResult[]) {
    const items = new Map<number, ProjectTimeline>();
    for (const result of results) {
        for (const item of result.data?.items ?? []) items.set(item.project_id, item);
    }
    return {
        items: [...items.values()],
        isLoading: results.some((result) => result.isPending),
        isError: results.some((result) => result.isError),
    };
}

export type ProjectGroupCreatePayload = components["schemas"]["ProjectGroupCreate"];

export type ProjectGroupUpdatePayload = components["schemas"]["ProjectGroupUpdate"];

export function useCreateProjectGroup() {
    return useInvalidatingMutation(
        (payload: ProjectGroupCreatePayload) =>
            api<ProjectGroup>("/api/v1/project_groups/", {
                method: "POST",
                json: payload,
            }),
        [queryKeys.projectGroups],
    );
}

export function useUpdateProjectGroup() {
    return useInvalidatingMutation(
        ({ groupId, ...payload }: { groupId: number } & ProjectGroupUpdatePayload) =>
            api<ProjectGroup>(`/api/v1/project_groups/${groupId}`, {
                method: "PATCH",
                json: payload,
            }),
        [queryKeys.projectGroups],
    );
}

export function useDeleteProjectGroup() {
    return useInvalidatingMutation(
        (groupId: number) =>
            api<void>(`/api/v1/project_groups/${groupId}`, { method: "DELETE" }),
        [queryKeys.projectGroups],
    );
}

export type MapGroupMode = AppSettings["map_group_mode"];
export type AppSettings = components["schemas"]["AppSettingsSchema"];

export function useAppSettings() {
    return useQuery({
        queryKey: queryKeys.appSettings,
        queryFn: () => api<AppSettings>("/api/v1/settings/"),
    });
}

export type AppSettingsUpdatePayload = components["schemas"]["AppSettingsUpdate"];

/** Partial PATCH: only the fields passed change ("" or null clears a legal-page field). */
export function useUpdateAppSettings() {
    return useInvalidatingMutation(
        (payload: AppSettingsUpdatePayload) =>
            api<AppSettings>("/api/v1/settings/", {
                method: "PATCH",
                json: payload,
            }),
        [queryKeys.appSettings],
    );
}

export function updateProject(id: number, payload: ProjectUpdatePayload) {
    return api<Project>("/api/v1/projects/:project_id", {
        method: "PATCH",
        json: payload,
        params: { path: { project_id: id } },
    });
}

// ---------------------------------------------------------------------------
// Project wizard (POST /api/v1/projects + link helpers)
// ---------------------------------------------------------------------------

export type ProjectCreatePayload = components["schemas"]["ProjectCreate"];

export function useCreateProject() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (payload: ProjectCreatePayload) =>
            api<Project>("/api/v1/projects/", {
                method: "POST",
                json: payload,
            }),
        onSuccess: (created) => {
            queryClient.invalidateQueries({ queryKey: queryKeys.projects });
            queryClient.invalidateQueries({ queryKey: queryKeys.projectDrafts });
            if (created.id != null) {
                queryClient.setQueryData(queryKeys.project(created.id), created);
            }
        },
    });
}

// ---------------------------------------------------------------------------
// Project drafts (admin board)
// ---------------------------------------------------------------------------

/** List all draft (not yet finalized) projects. Admin-only (project.create). */
export function useDraftProjects(enabled = true) {
    return useQuery({
        queryKey: queryKeys.projectDrafts,
        enabled,
        queryFn: () => api<Project[]>("/api/v1/projects/drafts"),
    });
}

/** Finalize a draft project (clears its draft state). */
export function useFinalizeProject() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (projectId: number) =>
            api<Project>(`/api/v1/projects/${projectId}/finalize`, { method: "POST" }),
        onSuccess: (project) => {
            queryClient.invalidateQueries({ queryKey: queryKeys.projects });
            queryClient.invalidateQueries({ queryKey: queryKeys.projectDrafts });
            if (project.id != null) {
                queryClient.setQueryData(queryKeys.project(project.id), project);
            }
        },
    });
}

/** Delete a project (used to discard drafts). */
export function useDeleteProject() {
    return useInvalidatingMutation(
        (projectId: number) =>
            api<void>(`/api/v1/projects/${projectId}`, { method: "DELETE" }),
        [
            queryKeys.projects,
            queryKeys.projectDrafts,
        ],
    );
}

export type ArchivedProject = components["schemas"]["ArchivedProjectSchema"];
export type ProjectArchiveResult = components["schemas"]["ProjectArchiveResult"];
export type ProjectReplacement = components["schemas"]["ProjectReplacementSchema"];

/** Successor of an archived, replaced project and the archived projects this one
 * replaces (feature-project-archive.md → „Ersetzt durch“). */
export function useProjectReplacement(projectId: number) {
    return useQuery({
        queryKey: queryKeys.projectReplacement(projectId),
        enabled: Number.isFinite(projectId),
        queryFn: () => api<ProjectReplacement>(`/api/v1/projects/${projectId}/replacement`),
    });
}

/** Archived projects for the admin archive page (feature-project-archive.md). */
export function useArchivedProjects(enabled = true) {
    return useQuery({
        queryKey: queryKeys.projectArchive,
        enabled,
        queryFn: () => api<ArchivedProject[]>("/api/v1/projects/archived"),
    });
}

/**
 * Archiving or restoring takes a project out of (or back into) every list and
 * its parent's aggregation — refresh the lists, the map, the drafts and the
 * parent (its geometry and planning state were recomputed).
 */
function invalidateAfterArchiveChange(queryClient: QueryClient, project: Project) {
    invalidateAfterGeometryChange(queryClient, project);
    queryClient.invalidateQueries({ queryKey: queryKeys.projectDrafts });
    queryClient.invalidateQueries({ queryKey: queryKeys.projectArchive });
    // Both ends of a successor link show it.
    queryClient.invalidateQueries({ queryKey: ["projectReplacement"] });
    queryClient.invalidateQueries({ queryKey: queryKeys.progress });
    if (project.id != null) {
        queryClient.setQueryData(queryKeys.project(project.id), project);
        queryClient.invalidateQueries({ queryKey: queryKeys.projectChangelog(project.id) });
    }
}

/** Archive a replaced/superseded project; the reason is mandatory, the
 * successor optional. */
export function useArchiveProject() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({
            projectId,
            reason,
            replacedByProjectId = null,
        }: {
            projectId: number;
            reason: string;
            replacedByProjectId?: number | null;
        }) =>
            api<ProjectArchiveResult>(`/api/v1/projects/${projectId}/archive`, {
                method: "POST",
                json: { reason, replaced_by_project_id: replacedByProjectId },
            }),
        onSuccess: (result) => invalidateAfterArchiveChange(queryClient, result.project),
    });
}

/** Restore an archived project; the reason is an optional changelog note. */
export function useUnarchiveProject() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({ projectId, reason }: { projectId: number; reason?: string }) =>
            api<Project>(`/api/v1/projects/${projectId}/unarchive`, {
                method: "POST",
                json: { reason: reason || null },
            }),
        onSuccess: (project) => invalidateAfterArchiveChange(queryClient, project),
    });
}

export function useLinkFinvesToProject(projectId: number) {
    return useInvalidatingMutation(
        (finveIds: number[]) =>
            api<void>(`/api/v1/projects/${projectId}/finves`, {
                method: "POST",
                json: { finve_ids: finveIds },
            }),
        [
            queryKeys.projectFinves(projectId),
            queryKeys.finves,
            queryKeys.adminUnassignedFinves,
            queryKeys.progressFor(projectId),
            queryKeys.projectChangelog(projectId),
        ],
    );
}

export type ConfirmedVibEntry = components["schemas"]["VibEntryListItemSchema"];

export function useConfirmedVibEntries(enabled: boolean = true) {
    return useQuery({
        queryKey: queryKeys.vibEntriesConfirmed,
        queryFn: () => api<ConfirmedVibEntry[]>("/api/v1/import/vib/entries"),
        enabled,
    });
}

// ---------------------------------------------------------------------------
// Change tracking
// ---------------------------------------------------------------------------

export type ChangeLogEntry = components["schemas"]["ChangeLogEntryRead"];

export type ChangeLog = components["schemas"]["ChangeLogRead"];

export type TextChangeLogEntry = components["schemas"]["TextChangeLogEntryRead"];

export type TextChangeLog = components["schemas"]["TextChangeLogRead"];

export function useProjectChangelog(projectId: number) {
    return useQuery({
        queryKey: queryKeys.projectChangelog(projectId),
        enabled: Number.isFinite(projectId),
        queryFn: () => api<ChangeLog[]>(`/api/v1/projects/${projectId}/changelog`),
    });
}

export function useProjectTextChangelog(projectId: number) {
    return useQuery({
        queryKey: queryKeys.projectTextChangelog(projectId),
        enabled: Number.isFinite(projectId),
        queryFn: () => api<TextChangeLog[]>(`/api/v1/projects/${projectId}/texts/changelog`),
    });
}

export function useRevertProjectField(projectId: number) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (changelogEntryId: number) =>
            api<Project>(`/api/v1/projects/${projectId}/changelog/revert`, {
                method: "POST",
                json: { changelog_entry_id: changelogEntryId },
            }),
        onSuccess: (updatedProject) => {
            queryClient.setQueryData(queryKeys.project(projectId), updatedProject);
            // The reverted field may be the geometry.
            invalidateAfterGeometryChange(queryClient, updatedProject);
            queryClient.invalidateQueries({ queryKey: queryKeys.projectChangelog(projectId) });
            // A reverted FinVe assignment (``finve_ids``, ``sammel_finve_years``) changes FinVes and planning state.
            queryClient.invalidateQueries({ queryKey: queryKeys.projectFinves(projectId) });
            queryClient.invalidateQueries({ queryKey: queryKeys.progressFor(projectId) });
            queryClient.invalidateQueries({ queryKey: queryKeys.finves });
        },
    });
}

// ---------------------------------------------------------------------------
// User management hooks (admin only)
// ---------------------------------------------------------------------------

export function useUsers() {
    return useQuery({
        queryKey: queryKeys.users,
        queryFn: () => api<User[]>("/api/v1/users/"),
    });
}

export function useCreateUser() {
    return useInvalidatingMutation(
        (payload: { username: string; password: string; role: string }) =>
            api<User>("/api/v1/users/", {
                method: "POST",
                json: payload,
            }),
        [queryKeys.users],
    );
}

export function useUpdateUserRole() {
    return useInvalidatingMutation(
        ({ userId, role }: { userId: number; role: string }) =>
            api<User>(`/api/v1/users/${userId}`, {
                method: "PATCH",
                json: { role },
            }),
        [queryKeys.users],
    );
}

export function useUpdateUser() {
    return useInvalidatingMutation(
        ({ userId, username, role }: { userId: number; username?: string; role?: string }) =>
            api<User>(`/api/v1/users/${userId}`, {
                method: "PATCH",
                json: {
                    ...(username !== undefined ? { username } : {}),
                    ...(role !== undefined ? { role } : {}),
                },
            }),
        [queryKeys.users],
    );
}

export function useDeleteUser() {
    return useInvalidatingMutation(
        (userId: number) =>
            api<void>(`/api/v1/users/${userId}`, { method: "DELETE" }),
        [queryKeys.users],
    );
}

export function useSetUserPassword() {
    return useMutation({
        mutationFn: ({ userId, password }: { userId: number; password: string }) =>
            api<void>(`/api/v1/users/${userId}/password`, {
                method: "PATCH",
                json: { password },
            }),
    });
}

// ---------------------------------------------------------------------------
// Roles & permissions (admin)
// ---------------------------------------------------------------------------

export function useRoles() {
    return useQuery({
        queryKey: queryKeys.roles,
        queryFn: () => api<Role[]>("/api/v1/roles/"),
    });
}

export function usePermissions() {
    return useQuery({
        queryKey: queryKeys.permissions,
        queryFn: () => api<Permission[]>("/api/v1/permissions/"),
    });
}

export function useCreateRole() {
    return useInvalidatingMutation(
        (payload: { name: string; description?: string | null; permissions: string[] }) =>
            api<Role>("/api/v1/roles/", {
                method: "POST",
                json: payload,
            }),
        [queryKeys.roles],
    );
}

export function useUpdateRole() {
    return useInvalidatingMutation(
        ({
            roleId,
            ...payload
        }: {
            roleId: number;
            name?: string;
            description?: string | null;
            permissions?: string[];
        }) =>
            api<Role>(`/api/v1/roles/${roleId}`, {
                method: "PATCH",
                json: payload,
            }),
        [queryKeys.roles],
    );
}

export function useDeleteRole() {
    return useInvalidatingMutation(
        (roleId: number) =>
            api<void>(`/api/v1/roles/${roleId}`, { method: "DELETE" }),
        [queryKeys.roles],
    );
}

// ---------------------------------------------------------------------------
// Personal API keys (Bearer auth for the MCP endpoint)
// ---------------------------------------------------------------------------

export function useApiKeys() {
    return useQuery({
        queryKey: queryKeys.apiKeys,
        queryFn: () => api<ApiKey[]>("/api/v1/api-keys/"),
    });
}

/** Every user's keys — needs `user.manage`; pass `enabled: false` otherwise. */
export function useAllApiKeys(enabled: boolean) {
    return useQuery({
        queryKey: queryKeys.allApiKeys,
        queryFn: () => api<ApiKey[]>("/api/v1/api-keys/all"),
        enabled,
    });
}

/** `scopes: null` = all rights of the user; `["mcp.access"]` = read-only key. */
export function useCreateApiKey() {
    return useInvalidatingMutation(
        (payload: { name: string; scopes: string[] | null }) =>
            api<ApiKeyCreated>("/api/v1/api-keys/", {
                method: "POST",
                json: payload,
            }),
        [queryKeys.apiKeys],
    );
}

export function useRevokeApiKey() {
    return useInvalidatingMutation(
        (keyId: number) => api<void>(`/api/v1/api-keys/${keyId}`, { method: "DELETE" }),
        [queryKeys.apiKeys],
    );
}

// ---------------------------------------------------------------------------
// FinVe + Budget (Projektdetail)
// ---------------------------------------------------------------------------

export type TitelEntry = components["schemas"]["TitelEntrySchema"];

export type BudgetSummary = components["schemas"]["BudgetSummarySchema"];

export type FinveWithBudgets = components["schemas"]["FinveWithBudgetsSchema"];

/** FinVes of the project and all its sub-projects, each once (parent projects aggregate). */
export function useProjectFinvesWithSubprojects(projectId: number) {
    return useQuery({
        queryKey: queryKeys.projectFinvesWithSubprojects(projectId),
        queryFn: () => api<FinveWithBudgets[]>(`/api/v1/projects/${projectId}/finves?include_subprojects=true`),
        enabled: !Number.isNaN(projectId),
    });
}

export type BvwpProjectData = components["schemas"]["BvwpProjectDataSchema"];

export function useProjectBvwp(projectId: number) {
    return useQuery({
        queryKey: queryKeys.projectBvwp(projectId),
        enabled: !Number.isNaN(projectId),
        queryFn: async () => {
            try {
                return await api<BvwpProjectData>(`/api/v1/projects/${projectId}/bvwp`);
            } catch (err) {
                // 404 means no BVWP data for this project — treat as null, not an error
                if (err && typeof err === "object" && "status" in err && (err as { status: number }).status === 404) {
                    return null;
                }
                throw err;
            }
        },
    });
}

export type ProjectRef = components["schemas"]["ProjectRefSchema"];

export type FinveListItem = components["schemas"]["FinveListItemSchema"];

export function useFinves() {
    return useQuery({
        queryKey: queryKeys.finves,
        queryFn: () => api<FinveListItem[]>("/api/v1/finves/"),
    });
}

export type SammelFinveYears = components["schemas"]["SammelFinveYearsSchema"];
export type SammelYear = components["schemas"]["SammelYearSchema"];

/** Per Haushalt edition of a Sammel-FinVe: projects new, kept and dropped. */
export function useSammelFinveYears(finveId: number, enabled = true) {
    return useQuery({
        queryKey: queryKeys.sammelFinveYears(finveId),
        queryFn: () => api<SammelFinveYears>(`/api/v1/finves/${finveId}/sammel-years`),
        enabled,
    });
}

export type FinveProjectsResult = components["schemas"]["FinveProjectsSchema"];

/**
 * Add/remove permanent project links of a FinVe (PATCH /finves/{id}/projects).
 * Every changed project gets a changelog entry and a recomputed planning state,
 * so all FinVe, progress and changelog views are refreshed.
 */
export function useUpdateFinveProjects() {
    return useInvalidatingMutation(
        ({
            finveId,
            addProjectIds = [],
            removeProjectIds = [],
        }: {
            finveId: number;
            addProjectIds?: number[];
            removeProjectIds?: number[];
        }) =>
            api<FinveProjectsResult>(`/api/v1/finves/${finveId}/projects`, {
                method: "PATCH",
                json: { add_project_ids: addProjectIds, remove_project_ids: removeProjectIds },
            }),
        [
            queryKeys.finves,
            ["project-finves"],
            queryKeys.progress,
            ["project-changelog"],
            queryKeys.adminUnassignedFinves,
        ],
    );
}

// ---------------------------------------------------------------------------
// Haushalt-Import
// ---------------------------------------------------------------------------

export type TitelEntryProposed = components["schemas"]["TitelEntryProposed"];

export type ProposedFinve = components["schemas"]["ProposedFinve"];

export type ProposedBudget = components["schemas"]["ProposedBudget"];

export type HaushaltsParseRow = {
    /** Stable identity of the row inside one parse result: the FinVe number
     *  where the report prints one, otherwise the measure's string key. */
    row_key: string;
    finve_number: number | null;
    finve_key: string | null;
    table_number: number | null;
    table_title: string;
    name: string;
    status: "new" | "update" | "unmatched";
    is_sammel_finve: boolean;
    erlaeuterung_projects: string[];
    erlaeuterung_suggestions: (number | null)[];
    proposed_finve: ProposedFinve | null;
    proposed_budget: ProposedBudget | null;
    proposed_titel_entries: TitelEntryProposed[];
    project_ids: number[];
    suggested_project_ids: number[];
    /** Hints the review must look at, e.g. an archived project taken out of the
     *  links carried over from the previous year. Missing in older results. */
    review_notes?: string[];
};

// The parse result is stored as an untyped JSON blob on the wire (result_json),
// so these shapes mirror the backend schemas in schemas/haushalt_import.py.
export type HaushaltsColumnMappingEntry = {
    field: string;
    label: string;
    index: number | null;
    header: string | null;
};

export type HaushaltsColumnMapping = {
    /** How the layout was determined: read off the table header, mapped by the
     *  LLM, or the fixed 2026 fallback. */
    source: "header" | "llm" | "fallback";
    columns: HaushaltsColumnMappingEntry[];
    missing: string[];
};

export type HaushaltsTableSection = {
    number: number | null;
    title: string;
    page_from: number;
    page_to: number;
    imported: boolean;
    row_count: number;
    column_map_source: string | null;
};

export type HaushaltsExtractionDifference = {
    row_key: string;
    field: string;
    pdfplumber: string | null;
    ocr: string | null;
};

/** Result of running the OCR path alongside pdfplumber on the same PDF —
 *  the evidence needed before OCR may supply the imported values. */
export type HaushaltsExtractionComparison = {
    ocr_status: string;
    ocr_model: string;
    rows_pdfplumber: number;
    rows_ocr: number;
    rows_matched: number;
    rows_only_pdfplumber: string[];
    rows_only_ocr: string[];
    value_differences: HaushaltsExtractionDifference[];
    value_differences_total: number;
    identical: boolean;
    error: string | null;
};

export type HaushaltsParseTaskResult = {
    year: number;
    rows: HaushaltsParseRow[];
    unmatched_rows: Record<string, unknown>[];
    column_map?: HaushaltsColumnMapping | null;
    sections?: HaushaltsTableSection[];
    extraction_source?: string;
    extraction_comparison?: HaushaltsExtractionComparison | null;
};

export type ParseResultPublic = components["schemas"]["ParseResultPublicSchema"];

export type UnmatchedBudgetRow = components["schemas"]["UnmatchedBudgetRowSchema"];

export type HaushaltsConfirmRowInput = components["schemas"]["HaushaltsConfirmRowInput"];

export type HaushaltsConfirmRequest = components["schemas"]["HaushaltsConfirmRequest"];

export type HaushaltsConfirmResponse = components["schemas"]["HaushaltsConfirmResponse"];

export type TaskLaunchResponse = components["schemas"]["TaskLaunchResponse"];
export type TaskProgressMeta = {
    // VIB parse steps
    step?: string;
    step_label?: string;
    // legacy page-based progress (haushalt import)
    current_page?: number;
    total_pages?: number;
    rows_found?: number;
};

export type TaskStatusResponse = components["schemas"]["TaskStatusResponse"];
export type WorkerHealth = components["schemas"]["WorkerHealthSchema"];

/**
 * Broker and Celery workers — the check behind „läuft im Hintergrund überhaupt
 * jemand?". Polls slowly on its own so an open admin page stays current, and
 * `refresh` forces a fresh probe past the backend's short-lived cache.
 */
export function useWorkerHealth(enabled = true, refetchMs: number | false = 15000) {
    return useQuery({
        queryKey: queryKeys.workerHealth,
        queryFn: () => api<WorkerHealth>("/api/v1/tasks/workers"),
        enabled,
        refetchInterval: refetchMs,
    });
}

export function useRecheckWorkerHealth() {
    const qc = useQueryClient();
    return useMutation({
        mutationFn: () => api<WorkerHealth>("/api/v1/tasks/workers?refresh=true"),
        onSuccess: (data) => qc.setQueryData(queryKeys.workerHealth, data),
    });
}

export type RoutingHealth = components["schemas"]["RoutingHealthSchema"];

/** Is the routing service (GraphHopper) answering? Same slow poll as the worker check. */
export function useRoutingHealth(enabled = true, refetchMs: number | false = 15000) {
    return useQuery({
        queryKey: queryKeys.routingHealth,
        queryFn: () => api<RoutingHealth>("/api/v1/system/routing"),
        enabled,
        refetchInterval: refetchMs,
    });
}

export type RoutineJobs = components["schemas"]["RoutineJobsSchema"];
export type RoutineJobStatus = components["schemas"]["RoutineJobStatusSchema"];
export type RoutineJobRun = components["schemas"]["RoutineJobRunSchema"];

/** Scheduled routine jobs (Bauportal, Abgeordnete, Neuberechnung) — block
 *  „Zeitgesteuerte Abrufe“ in /admin/system and the badge in the overview. */
export function useRoutineJobs(enabled = true, refetchMs: number | false = 60000) {
    return useQuery({
        queryKey: queryKeys.routineJobs,
        queryFn: () => api<RoutineJobs>("/api/v1/system/routine-jobs"),
        enabled,
        refetchInterval: refetchMs,
    });
}

export function useParseResults() {
    return useQuery({
        queryKey: queryKeys.haushaltParseResults,
        queryFn: () => api<ParseResultPublic[]>("/api/v1/import/haushalt/parse-result"),
    });
}

export function useParseResult(id: number) {
    return useQuery({
        queryKey: queryKeys.haushaltParseResult(id),
        enabled: Number.isFinite(id),
        queryFn: () => api<ParseResultPublic>(`/api/v1/import/haushalt/parse-result/${id}`),
    });
}

export function useTaskStatus(taskId: string | null) {
    return useQuery({
        queryKey: queryKeys.taskStatus(taskId),
        enabled: taskId !== null,
        refetchInterval: (query) => {
            const status = (query.state.data as TaskStatusResponse | undefined)?.status;
            return status === "SUCCESS" || status === "FAILURE" ? false : 1500;
        },
        queryFn: () => api<TaskStatusResponse>(`/api/v1/tasks/${taskId}`),
    });
}

export function useStartHaushaltsImport() {
    return useMutation({
        mutationFn: ({ pdf, year }: { pdf: File; year: number }) => {
            const form = new FormData();
            form.append("pdf", pdf);
            form.append("year", String(year));
            return api<TaskLaunchResponse>("/api/v1/import/haushalt/parse", {
                method: "POST",
                body: form,
            });
        },
    });
}

export function useDeleteParseResult() {
    return useInvalidatingMutation(
        (id: number) =>
            api<void>(`/api/v1/import/haushalt/parse-result/${id}`, { method: "DELETE" }),
        [queryKeys.haushaltParseResults],
    );
}

export function useConfirmHaushaltsImport() {
    return useInvalidatingMutation(
        (payload: HaushaltsConfirmRequest) =>
            api<HaushaltsConfirmResponse>("/api/v1/import/haushalt/confirm", {
                method: "POST",
                json: payload,
            }),
        [
            queryKeys.haushaltParseResults,
            queryKeys.haushaltUnmatched,
        ],
    );
}

export function useUnmatchedRows(resolved?: boolean) {
    return useQuery({
        queryKey: queryKeys.haushaltUnmatchedFor(resolved),
        queryFn: () => {
            const qs = resolved !== undefined ? `?resolved=${resolved}` : "";
            return api<UnmatchedBudgetRow[]>(`/api/v1/import/haushalt/unmatched${qs}`);
        },
    });
}

export function useResolveUnmatchedRow() {
    return useInvalidatingMutation(
        ({ rowId, finveId }: { rowId: number; finveId: number }) =>
            api<UnmatchedBudgetRow>(`/api/v1/import/haushalt/unmatched/${rowId}`, {
                method: "PATCH",
                json: { finve_id: finveId },
            }),
        [queryKeys.haushaltUnmatched],
    );
}

// ---------------------------------------------------------------------------
// VIB (Verkehrsinvestitionsbericht) import
// ---------------------------------------------------------------------------

export type VibPfaEntryProposed = components["schemas"]["VibPfaEntryProposed"];

export type VibEntryProposed = components["schemas"]["VibEntryProposed"];

export type VibParseTaskResult = components["schemas"]["VibParseTaskResult"];

export type VibConfirmEntryInput = components["schemas"]["VibConfirmEntryInput"];

export type VibConfirmRequest = components["schemas"]["VibConfirmRequest"];

export type VibConfirmResponse = components["schemas"]["VibConfirmResponse"];

export type VibReportSchema = components["schemas"]["VibReportSchema"];

export type VibPfaEntrySchema = components["schemas"]["VibPfaEntrySchema"];

export type VibEntrySchema = components["schemas"]["VibEntrySchema"];

export type VibEntryForProject = components["schemas"]["VibEntryForProjectSchema"];

export function useVibParseResult(taskId: string | null) {
    return useQuery({
        queryKey: queryKeys.vibParseResult(taskId),
        enabled: taskId !== null,
        queryFn: () => api<VibParseTaskResult>(`/api/v1/import/vib/parse-result/${taskId}`),
        retry: false,
    });
}

export function useStartVibImport() {
    return useMutation({
        mutationFn: ({
            pdf,
            year,
            startPage,
            endPage,
            stripHeadersFooters = true,
        }: {
            pdf: File;
            year: number;
            startPage?: number;
            endPage?: number;
            stripHeadersFooters?: boolean;
        }) => {
            const form = new FormData();
            form.append("pdf", pdf);
            form.append("year", String(year));
            if (startPage != null) form.append("start_page", String(startPage));
            if (endPage != null) form.append("end_page", String(endPage));
            form.append("strip_headers_footers", String(stripHeadersFooters));
            return api<TaskLaunchResponse>("/api/v1/import/vib/parse", {
                method: "POST",
                body: form,
            });
        },
    });
}

export function useVibReports() {
    return useQuery({
        queryKey: queryKeys.vibReports,
        queryFn: () => api<VibReportSchema[]>("/api/v1/import/vib/reports"),
    });
}

export function useDeleteVibReport() {
    return useInvalidatingMutation(
        (id: number) =>
            api<void>(`/api/v1/import/vib/reports/${id}`, { method: "DELETE" }),
        [queryKeys.vibReports],
    );
}

export function useConfirmVibImport() {
    return useInvalidatingMutation(
        (payload: VibConfirmRequest) =>
            api<VibConfirmResponse>("/api/v1/import/vib/confirm", {
                method: "POST",
                json: payload,
            }),
        [
            queryKeys.vibReports,
            queryKeys.vibDrafts,
        ],
    );
}

export function useProjectVibEntries(projectId: number) {
    return useQuery({
        queryKey: queryKeys.projectVibFor(projectId),
        queryFn: () => api<VibEntryForProject[]>(`/api/v1/projects/${projectId}/vib`),
    });
}

export function useUpdateVibEntry() {
    return useInvalidatingMutation(
        ({ entryId, data }: { entryId: number; data: Partial<VibEntryProposed> & { confirmed?: boolean } }) =>
            api<VibEntrySchema>(`/api/v1/import/vib/entries/${entryId}`, {
                method: "PATCH",
                json: data,
            }),
        [
            queryKeys.projectVib,
            // Confirming or reassigning changes what feeds the planning state.
            queryKeys.progress,
            queryKeys.adminUnassignedVibEntries,
            queryKeys.vibEntriesConfirmed,
        ],
    );
}

export function useVibEntry(entryId: number | null) {
    return useQuery({
        queryKey: queryKeys.vibEntry(entryId),
        queryFn: () => api<VibEntrySchema>(`/api/v1/import/vib/entries/${entryId}`),
        enabled: entryId !== null,
    });
}

// ---------------------------------------------------------------------------
// EBA approval procedures (feature-eba-verfahren.md)
export type EbaEvent = components["schemas"]["EbaEventSchema"];
export type EbaProcedure = components["schemas"]["EbaProcedureSchema"];

export function useEbaChanges() {
    return useQuery({
        queryKey: queryKeys.ebaChanges,
        queryFn: () => api<EbaEvent[]>("/api/v1/eba/changes"),
    });
}

export function useEbaParticipations() {
    return useQuery({
        queryKey: queryKeys.ebaParticipations,
        queryFn: () => api<EbaProcedure[]>("/api/v1/eba/participations"),
    });
}

/** Queues the read of beteiligung.bund.de; 409 while a run is going. */
export function useFetchEba() {
    return useMutation({
        mutationFn: () => api<TaskLaunchResponse>("/api/v1/eba/fetch", { method: "POST" }),
    });
}

export type EbaAssignable = components["schemas"]["EbaAssignableSchema"];
export type EbaProcedureList = components["schemas"]["EbaProcedureListSchema"];
export type ProjectEbaProcedure = components["schemas"]["ProjectEbaProcedureSchema"];
export type EbaView = "all" | "suggested" | "open" | "assigned" | "no_project";

export function useEbaProcedures(view: EbaView, search: string, offset: number, limit: number) {
    return useQuery({
        queryKey: queryKeys.ebaProceduresFor(view, search, offset),
        queryFn: () =>
            api<EbaProcedureList>(
                `/api/v1/eba/procedures?${new URLSearchParams({ view, search, offset: String(offset), limit: String(limit) })}`,
            ),
    });
}

export type EbaAssignmentChange =
    | { vorhaben_id: string; project_id: number; remove?: false; confirmed?: boolean; is_partial?: boolean }
    | { vorhaben_id: string; project_id: number; remove: true }
    | { vorhaben_id: string; no_project: boolean };

/** One step of the assignment queue: assign, confirm, remove or „kein Projekt". */
export function useEbaAssignment() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (change: EbaAssignmentChange) => {
            const base = `/api/v1/eba/procedures/${change.vorhaben_id}`;
            if ("no_project" in change) {
                return api<EbaAssignable>(base, { method: "PATCH", json: { no_project: change.no_project } });
            }
            const url = `${base}/projects/${change.project_id}`;
            if (change.remove) return api<EbaAssignable>(url, { method: "DELETE" });
            return api<EbaAssignable>(url, {
                method: "PUT",
                json: { confirmed: change.confirmed, is_partial: change.is_partial },
            });
        },
        onSettled: () => {
            queryClient.invalidateQueries({ queryKey: queryKeys.ebaProcedures });
            queryClient.invalidateQueries({ queryKey: queryKeys.projectEbaAll });
        },
    });
}

/** Confirmed procedures of a project and its sub-projects (public read). */
export function useProjectEba(projectId: number) {
    return useQuery({
        queryKey: queryKeys.projectEba(projectId),
        queryFn: () => api<ProjectEbaProcedure[]>(`/api/v1/projects/${projectId}/eba`),
    });
}

// DB-Bauportal importer (#47)
// ---------------------------------------------------------------------------

export type BauportalEntry = components["schemas"]["BauportalEntrySchema"];
export type ProjectBauportalEntry = components["schemas"]["ProjectBauportalEntrySchema"];

/** Confirmed DB-Bauportal entries of a project (public read, #287). */
export function useProjectBauportal(projectId: number) {
    return useQuery({
        queryKey: queryKeys.projectBauportal(projectId),
        enabled: Number.isFinite(projectId),
        queryFn: () => api<ProjectBauportalEntry[]>(`/api/v1/projects/${projectId}/bauportal`),
    });
}

export type BauportalUpdatePayload = components["schemas"]["BauportalUpdateInput"];

/** Result of the Celery task `refresh_bauportal` (polled via /tasks/{id}). */
export type BauportalImportSummary = {
    run_id?: number | null;
    fetched: number;
    created: number;
    updated: number;
    skipped: number;
    status_changed?: number;
    recomputed_projects?: number;
};

export function useBauportalEntries(onlyUnconfirmed = false) {
    return useQuery({
        queryKey: queryKeys.bauportalEntriesFor(onlyUnconfirmed),
        queryFn: () =>
            api<BauportalEntry[]>(
                `/api/v1/import/bauportal/entries?only_unconfirmed=${onlyUnconfirmed}`,
            ),
    });
}

/** Queues the Bauportal fetch (same task as the nightly schedule); 409 while a
 *  run is going. The page follows the task with `useImportTask`. */
export function useFetchBauportal() {
    return useMutation({
        mutationFn: () =>
            api<TaskLaunchResponse>("/api/v1/import/bauportal/fetch", { method: "POST" }),
    });
}

export function useUpdateBauportalEntry() {
    // Optimistic write-through so an assignment/confirm never appears to
    // "jump back" before the refetch; rolls back if the PATCH fails.
    return useOptimisticEntryPatch<BauportalEntry, BauportalEntry, BauportalUpdatePayload>({
        listKey: queryKeys.bauportalEntries,
        settledKeys: [queryKeys.bauportalEntries, queryKeys.progress],
        mutationFn: ({ entryId, data }) =>
            api<BauportalEntry>(`/api/v1/import/bauportal/entries/${entryId}`, {
                method: "PATCH",
                json: data,
            }),
    });
}

export function useConfirmAllBauportal() {
    return useInvalidatingMutation(
        (entryIds: number[]) =>
            api<{ confirmed: number }>("/api/v1/import/bauportal/confirm-all", {
                method: "POST",
                json: { entry_ids: entryIds },
            }),
        [
            queryKeys.bauportalEntries,
            queryKeys.progress,
        ],
    );
}

export function useDismissBauportal() {
    return useInvalidatingMutation(
        (entryIds: number[]) =>
            api<{ dismissed: number }>("/api/v1/import/bauportal/dismiss", {
                method: "POST",
                json: { entry_ids: entryIds },
            }),
        [queryKeys.bauportalEntries],
    );
}

// ---------------------------------------------------------------------------
// Medien/Presse importer (#48)
// ---------------------------------------------------------------------------

export type MediaEntry = components["schemas"]["MediaEntrySchema"];

export type MediaUpdatePayload = components["schemas"]["MediaUpdateInput"];

export function useMediaEntries(onlyUnconfirmed = false) {
    return useQuery({
        queryKey: queryKeys.mediaEntriesFor(onlyUnconfirmed),
        queryFn: () =>
            api<MediaEntry[]>(`/api/v1/import/media/entries?only_unconfirmed=${onlyUnconfirmed}`),
    });
}

export function useExtractMedia() {
    return useInvalidatingMutation(
        ({ url, text }: { url?: string; text?: string }) =>
            api<MediaEntry>("/api/v1/import/media/extract", {
                method: "POST",
                json: { url: url || null, text: text || null },
            }),
        [queryKeys.mediaEntries],
    );
}

export function useUpdateMediaEntry() {
    return useInvalidatingMutation(
        ({ entryId, data }: { entryId: number; data: MediaUpdatePayload }) =>
            api<MediaEntry>(`/api/v1/import/media/entries/${entryId}`, {
                method: "PATCH",
                json: data,
            }),
        [
            queryKeys.mediaEntries,
            queryKeys.progress,
        ],
    );
}

export function useDeleteMediaEntry() {
    return useInvalidatingMutation(
        (entryId: number) =>
            api<void>(`/api/v1/import/media/entries/${entryId}`, { method: "DELETE" }),
        [
            queryKeys.mediaEntries,
            queryKeys.progress,
        ],
    );
}

// ---------------------------------------------------------------------------
// Fulda-Runde importer (read by an agent over MCP; feature-fulda-import.md)
// ---------------------------------------------------------------------------

export type FuldaEntry = components["schemas"]["FuldaEntrySchema"];

export type FuldaDocument = components["schemas"]["FuldaDocumentSchema"];

export type FuldaCategory = components["schemas"]["FuldaCategorySchema"];

export type FuldaYearSummary = components["schemas"]["FuldaYearSummary"];

export type FuldaUpdatePayload = components["schemas"]["FuldaUpdateInput"];

export function useFuldaEntries(onlyUnconfirmed = false, year: number | null = null) {
    return useQuery({
        queryKey: queryKeys.fuldaEntriesFor(onlyUnconfirmed, year),
        queryFn: () => {
            const params = new URLSearchParams({ only_unconfirmed: String(onlyUnconfirmed) });
            if (year != null) params.set("year", String(year));
            return api<FuldaEntry[]>(`/api/v1/import/fulda/entries?${params.toString()}`);
        },
    });
}

export function useFuldaYearSummaries() {
    return useQuery({
        queryKey: queryKeys.fuldaYearSummaries,
        queryFn: () => api<FuldaYearSummary[]>("/api/v1/import/fulda/year-summaries"),
    });
}

export function useFuldaCategories() {
    return useQuery({
        queryKey: queryKeys.fuldaCategories,
        queryFn: () => api<FuldaCategory[]>("/api/v1/import/fulda/categories"),
        staleTime: Infinity,
    });
}

export function useUpdateFuldaEntry() {
    // Optimistic write-through so an edit never appears to "jump back" before
    // the refetch; rolls back if the PATCH fails.
    return useOptimisticEntryPatch<FuldaEntry, FuldaEntry, FuldaUpdatePayload>({
        listKey: queryKeys.fuldaEntries,
        settledKeys: [queryKeys.fuldaEntries, queryKeys.fuldaYearSummaries, queryKeys.progress],
        mutationFn: ({ entryId, data }) =>
            api<FuldaEntry>(`/api/v1/import/fulda/entries/${entryId}`, {
                method: "PATCH",
                json: data,
            }),
    });
}

export function useDeleteFuldaEntry() {
    return useInvalidatingMutation(
        (entryId: number) =>
            api<void>(`/api/v1/import/fulda/entries/${entryId}`, { method: "DELETE" }),
        [
            queryKeys.fuldaEntries,
            queryKeys.fuldaYearSummaries,
            queryKeys.progress,
        ],
    );
}

export function useConfirmFuldaYear() {
    return useInvalidatingMutation(
        (year: number) =>
            api<{ confirmed: number }>(`/api/v1/import/fulda/years/${year}/confirm`, {
                method: "POST",
            }),
        [
            queryKeys.fuldaEntries,
            queryKeys.fuldaYearSummaries,
            queryKeys.progress,
        ],
    );
}

export function useDeleteFuldaYear() {
    return useInvalidatingMutation(
        (year: number) =>
            api<void>(`/api/v1/import/fulda/years/${year}`, { method: "DELETE" }),
        [
            queryKeys.fuldaEntries,
            queryKeys.fuldaYears,
            queryKeys.fuldaYearSummaries,
            queryKeys.progress,
        ],
    );
}

export function useVibAiAvailable() {
    return useQuery({
        queryKey: queryKeys.vibAiAvailable,
        queryFn: () => api<{ available: boolean; model: string | null }>("/api/v1/import/vib/ai-available"),
    });
}

export function useVibOcrAvailable() {
    return useQuery({
        queryKey: queryKeys.vibOcrAvailable,
        queryFn: () => api<{ available: boolean; model: string | null }>("/api/v1/import/vib/ocr-available"),
    });
}

export function useSaveVibDraft() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({ taskId, data }: { taskId: string; data: VibParseTaskResult }) =>
            api<void>(`/api/v1/import/vib/draft/${taskId}`, {
                method: "PATCH",
                json: data,
            }),
        onSuccess: (_, { taskId, data }) => {
            queryClient.setQueryData(queryKeys.vibParseResult(taskId), data);
        },
    });
}

export function useRetryVibAiForEntry() {
    return useMutation({
        mutationFn: ({ taskId, entryIdx }: { taskId: string; entryIdx: number }) =>
            api<VibEntryProposed>(`/api/v1/import/vib/extract-ai/${taskId}/entry/${entryIdx}`, {
                method: "POST",
            }),
    });
}

export type VibDraftSchema = components["schemas"]["VibDraftSchema"];

export function useVibDrafts() {
    return useQuery({
        queryKey: queryKeys.vibDrafts,
        queryFn: () => api<VibDraftSchema[]>("/api/v1/import/vib/drafts"),
    });
}

export function useDeleteVibDraft() {
    return useInvalidatingMutation(
        (taskId: string) =>
            api<void>(`/api/v1/import/vib/drafts/${taskId}`, { method: "DELETE" }),
        [queryKeys.vibDrafts],
    );
}

// ---------------------------------------------------------------------------
// Admin: Offene Zuordnungen (unassigned FinVe / VIB / GVFG entries)
// ---------------------------------------------------------------------------

export type UnassignedFinve = components["schemas"]["UnassignedFinveSchema"];

export type UnassignedVibEntry = components["schemas"]["UnassignedVibEntrySchema"];

export function useUnassignedFinves(enabled = true) {
    return useQuery({
        queryKey: queryKeys.adminUnassignedFinves,
        queryFn: () => api<UnassignedFinve[]>("/api/v1/admin/unassigned-finves"),
        enabled,
    });
}

export function useUnassignedVibEntries(enabled = true) {
    return useQuery({
        queryKey: queryKeys.adminUnassignedVibEntries,
        queryFn: () => api<UnassignedVibEntry[]>("/api/v1/admin/unassigned-vib-entries"),
        enabled,
    });
}

export function useAssignFinve() {
    return useInvalidatingMutation(
        ({ finveId, projectIds }: { finveId: number; projectIds: number[] }) =>
            api<void>(`/api/v1/admin/unassigned-finves/${finveId}/assign`, {
                method: "PATCH",
                json: { project_ids: projectIds },
            }),
        [
            queryKeys.adminUnassignedFinves,
            queryKeys.finves,
            ["project-finves"],
            queryKeys.progress,
            ["project-changelog"],
        ],
    );
}

export function useAssignVibEntry() {
    return useInvalidatingMutation(
        ({ entryId, projectIds }: { entryId: number; projectIds: number[] }) =>
            api<void>(`/api/v1/admin/unassigned-vib-entries/${entryId}/assign`, {
                method: "PATCH",
                json: { project_ids: projectIds },
            }),
        [queryKeys.adminUnassignedVibEntries],
    );
}

/** GVFG Vorhaben of the newest edition without a project. */
export function useUnassignedGvfgEntries(enabled = true) {
    return useQuery({
        queryKey: queryKeys.adminUnassignedGvfgEntries,
        queryFn: () => api<GvfgEntry[]>("/api/v1/admin/unassigned-gvfg-entries"),
        enabled,
    });
}

export function useAssignGvfgEntry() {
    return useInvalidatingMutation(
        ({ entryId, projectIds }: { entryId: number; projectIds: number[] }) =>
            api<void>(`/api/v1/admin/unassigned-gvfg-entries/${entryId}/assign`, {
                method: "PATCH",
                json: { project_ids: projectIds },
            }),
        [queryKeys.adminUnassignedGvfgEntries, queryKeys.gvfgPrograms, ["project-gvfg"]],
    );
}

// ---------------------------------------------------------------------------
// Routing / Geometry management
// ---------------------------------------------------------------------------

export type OperationalPointRef = components["schemas"]["OperationalPointRef"];

// The backend types the preview Feature loosely (dict); the concrete shape is
// stable (services/route_service.py) and narrowed here on top of the schema.
export type RoutePreviewFeature = Omit<
    components["schemas"]["RoutePreviewOut"],
    "geometry" | "properties"
> & {
    geometry: { type: "LineString"; coordinates: number[][] };
    properties: {
        distance_m: number;
        duration_ms: number;
        profile: string;
        graph_version: string;
        bbox: number[];
        details: Record<string, unknown>;
        cache_key: string;
        /** Network switches used (services/routing_networks.py). */
        networks?: RouteNetworks;
        /** Contiguous stretches by track status and class, as coordinate index ranges. */
        sections?: RouteSection[];
        /** Kilometres per track status. */
        status_km?: Partial<Record<TrackStatus, number>>;
        /** Kilometres per track class. */
        class_km?: Partial<Record<TrackClass, number>>;
        /** Combined mode (EK-2026-389): km on track classes that were not chosen. */
        bridged_km?: number;
        /** Combined mode: indices of the waypoints that snapped onto a track of another class. */
        foreign_waypoints?: number[];
        /** Deviation from the compared project's lines; null when it has none. */
        deviation?: RouteDeviation | null;
    };
};

/** Lifecycle status of a track (OSM), see services/routing_networks.py. */
export type TrackStatus = "existing" | "construction" | "proposed";

/**
 * Kind of track (OSM railway=*): rail = Vollbahn, light_rail = S-Bahn/Stadtbahn, subway,
 * tram, narrow_gauge; unknown = planned track whose type OSM does not give.
 */
export type TrackClass = "rail" | "light_rail" | "subway" | "tram" | "narrow_gauge" | "unknown";

export type RouteSection = {
    track_status: TrackStatus;
    /** Missing for routes calculated before track classes were recorded. */
    railway_class?: TrackClass;
    from_index: number;
    to_index: number;
    length_km: number;
};

/**
 * Network switches of the route calculation (services/routing_networks.py): status
 * switches plus track classes — ["rail"] by default, rail never with light_rail, subway,
 * tram or narrow_gauge — and the combined mode bridge_gaps (EK-2026-389), which lets the
 * route cross other classes where the chosen ones have a gap.
 */
export type RouteNetworks = {
    construction: boolean;
    proposed: boolean;
    track_classes: TrackClass[];
    bridge_gaps?: boolean;
};

/** Network of an operational point: RINF (rail) or a stop imported from OSM. */
export type OperationalPointNetwork = "rail" | "light_rail" | "subway" | "tram";

export type RouteDeviation = {
    route_length_km: number;
    existing_length_km: number;
    corridor_m: number;
    route_within_corridor_share: number;
    existing_within_corridor_share: number;
    max_deviation_m: number;
    mean_deviation_m: number;
};

export function useOperationalPointSearch(q: string) {
    return useQuery({
        queryKey: queryKeys.operationalPoints(q),
        enabled: q.length >= 2,
        queryFn: () =>
            api<OperationalPointRef[]>(`/api/v1/operational-points/?q=${encodeURIComponent(q)}&limit=20`),
        staleTime: 30_000,
    });
}

export function useCalculateRoute() {
    return useMutation({
        mutationFn: (payload: {
            waypoints: Array<{ lat: number; lon: number }>;
            profile?: string;
            /** Optional networks beyond existing track; all off by default. */
            networks?: RouteNetworks;
            /** Project whose lines the route is compared with (properties.deviation). */
            compare_project_id?: number;
        }) =>
            api<RoutePreviewFeature>("/api/v1/routes/calculate", {
                method: "POST",
                json: { profile: "rail_default", options: {}, ...payload },
            }),
    });
}

export function useConfirmRoute(projectId: number) {
    return useInvalidatingMutation(
        (feature: RoutePreviewFeature) =>
            api<ProjectRoute>(`/api/v1/projects/${projectId}/routes`, {
                method: "POST",
                json: { feature },
            }),
        [queryKeys.projectRoutes(projectId)],
    );
}

/**
 * Refresh everything that renders a project's geometry: project lists, the
 * overview map (group geometries, cached per group) and the parent, whose
 * geometry the backend may have rebuilt from its subprojects.
 */
export function invalidateAfterGeometryChange(queryClient: QueryClient, project: Project) {
    queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    queryClient.invalidateQueries({ queryKey: queryKeys.projectGroups });
    if (project.superior_project_id != null) {
        queryClient.invalidateQueries({ queryKey: queryKeys.project(project.superior_project_id) });
    }
}

export function useUpdateProjectGeometry(projectId: number) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (geojson_representation: string | null) =>
            updateProject(projectId, { geojson_representation }),
        onSuccess: (updatedProject) => {
            queryClient.setQueryData(queryKeys.project(projectId), updatedProject);
            invalidateAfterGeometryChange(queryClient, updatedProject);
        },
    });
}

/**
 * Switch a superior project between the two geometry sources: aggregated from its
 * subprojects (true) or maintained on the project itself (false). Turning it back on
 * makes the backend rebuild the geometry from the subprojects right away.
 */
export function useUpdateProjectGeojsonSource(projectId: number) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: (geojson_from_subprojects: boolean) =>
            updateProject(projectId, { geojson_from_subprojects }),
        onSuccess: (updatedProject) => {
            queryClient.setQueryData(queryKeys.project(projectId), updatedProject);
            invalidateAfterGeometryChange(queryClient, updatedProject);
        },
    });
}

// ---------------------------------------------------------------------------
// To-dos (Aufgaben)
// ---------------------------------------------------------------------------

export type Todo = components["schemas"]["TodoSchema"];
export type TodoCreate = components["schemas"]["TodoCreate"];
export type TodoUpdate = components["schemas"]["TodoUpdate"];
export type TodoStatus = Todo["status"];
export type TodoPriority = Todo["priority"];
export type TodoTag = components["schemas"]["TodoTagSchema"];
export type TodoTagUpdate = components["schemas"]["TodoTagUpdate"];
export type TodoChangeLog = components["schemas"]["TodoChangeLogSchema"];
export type TodoComment = components["schemas"]["TodoCommentSchema"];
export type UserOption = components["schemas"]["UserOption"];

export type TodoFilters = {
    status?: TodoStatus;
    priority?: TodoPriority;
    assignee_id?: number;
    project_id?: number;
    created_by_id?: number;
    include_done?: boolean;
    /** Tag name (case-insensitive). */
    tag?: string;
    /** Text search in title and description. */
    q?: string;
};

const todosKey = (filters?: TodoFilters) =>
    filters ? ([...queryKeys.todos, filters] as const) : queryKeys.todos;

function buildTodoQuery(filters?: TodoFilters): string {
    if (!filters) return "";
    const params = new URLSearchParams();
    if (filters.status) params.set("status", filters.status);
    if (filters.priority) params.set("priority", filters.priority);
    if (filters.assignee_id != null) params.set("assignee_id", String(filters.assignee_id));
    if (filters.project_id != null) params.set("project_id", String(filters.project_id));
    if (filters.created_by_id != null) params.set("created_by_id", String(filters.created_by_id));
    if (filters.include_done != null) params.set("include_done", String(filters.include_done));
    if (filters.tag) params.set("tag", filters.tag);
    if (filters.q) params.set("q", filters.q);
    const qs = params.toString();
    return qs ? `?${qs}` : "";
}

/** List tasks (logged-in users only). Pass `enabled: false` when logged out. */
export function useTodos(filters?: TodoFilters, enabled = true) {
    return useQuery({
        queryKey: todosKey(filters),
        enabled,
        queryFn: () => api<Todo[]>(`/api/v1/todos/${buildTodoQuery(filters)}`),
    });
}

/** All task tags with their task count (logged-in users only). */
export function useTodoTags(enabled = true) {
    return useQuery({
        queryKey: queryKeys.todoTags,
        enabled,
        queryFn: () => api<TodoTag[]>(`/api/v1/todos/tags`),
    });
}

/** Rename a tag or change its description (409 when the name is taken). */
export function useUpdateTodoTag() {
    return useInvalidatingMutation(
        ({ id, payload }: { id: number; payload: TodoTagUpdate }) =>
            api<TodoTag>(`/api/v1/todos/tags/${id}`, {
                method: "PATCH",
                json: payload,
            }),
        [queryKeys.todos],
    );
}

/** Remove a tag from all tasks and delete it. */
export function useDeleteTodoTag() {
    return useInvalidatingMutation(
        (id: number) => api<void>(`/api/v1/todos/tags/${id}`, { method: "DELETE" }),
        [queryKeys.todos],
    );
}

/** Change history of one task, newest first. */
export function useTodoHistory(todoId: number | null) {
    return useQuery({
        queryKey: queryKeys.todoHistory(todoId ?? 0),
        enabled: todoId !== null,
        queryFn: () => api<TodoChangeLog[]>(`/api/v1/todos/${todoId}/history`),
    });
}

/** Comments of one task, oldest first. */
export function useTodoComments(todoId: number | null) {
    return useQuery({
        queryKey: queryKeys.todoComments(todoId ?? 0),
        enabled: todoId !== null,
        queryFn: () => api<TodoComment[]>(`/api/v1/todos/${todoId}/comments`),
    });
}

// Comment mutations invalidate the whole "todos" prefix: the cards show
// ``comment_count``.
export function useCreateTodoComment() {
    return useInvalidatingMutation(
        ({ todoId, body }: { todoId: number; body: string }) =>
            api<TodoComment>(`/api/v1/todos/${todoId}/comments`, {
                method: "POST",
                json: { body },
            }),
        [queryKeys.todos],
    );
}

export function useUpdateTodoComment() {
    return useInvalidatingMutation(
        ({ todoId, commentId, body }: { todoId: number; commentId: number; body: string }) =>
            api<TodoComment>(`/api/v1/todos/${todoId}/comments/${commentId}`, {
                method: "PATCH",
                json: { body },
            }),
        [queryKeys.todos],
    );
}

export function useDeleteTodoComment() {
    return useInvalidatingMutation(
        ({ todoId, commentId }: { todoId: number; commentId: number }) =>
            api<void>(`/api/v1/todos/${todoId}/comments/${commentId}`, { method: "DELETE" }),
        [queryKeys.todos],
    );
}

/** Minimal user list (id + username) for the assignee picker. */
export function useUserOptions(enabled = true) {
    return useQuery({
        queryKey: queryKeys.userOptions,
        enabled,
        queryFn: () => api<UserOption[]>(`/api/v1/users/options`),
    });
}

export function useCreateTodo() {
    return useInvalidatingMutation(
        (payload: TodoCreate) =>
            api<Todo>(`/api/v1/todos/`, {
                method: "POST",
                json: payload,
            }),
        [queryKeys.todos],
    );
}

export function useUpdateTodo() {
    return useInvalidatingMutation(
        ({ id, payload }: { id: number; payload: TodoUpdate }) =>
            api<Todo>(`/api/v1/todos/${id}`, {
                method: "PATCH",
                json: payload,
            }),
        [queryKeys.todos],
    );
}

export function useDeleteTodo() {
    return useInvalidatingMutation(
        (id: number) =>
            api<void>(`/api/v1/todos/${id}`, { method: "DELETE" }),
        [queryKeys.todos],
    );
}

// --- Guides ("Anleitungen") section overrides --------------------------------

export type GuideOverride = components["schemas"]["GuideOverrideSchema"];

export function useGuideOverrides(guideSlug: string) {
    return useQuery({
        queryKey: queryKeys.guideOverrides(guideSlug),
        queryFn: () => api<GuideOverride[]>(`/api/v1/guides/${guideSlug}/overrides`),
    });
}

export function useSaveGuideOverride() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({
            guideSlug,
            sectionKey,
            bodyMarkdown,
        }: {
            guideSlug: string;
            sectionKey: string;
            bodyMarkdown: string;
        }) =>
            api<GuideOverride>(`/api/v1/guides/${guideSlug}/overrides/${sectionKey}`, {
                method: "PUT",
                json: { body_markdown: bodyMarkdown },
            }),
        onSuccess: (_data, { guideSlug }) => {
            queryClient.invalidateQueries({ queryKey: queryKeys.guideOverrides(guideSlug) });
        },
    });
}

export function useDeleteGuideOverride() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({ guideSlug, sectionKey }: { guideSlug: string; sectionKey: string }) =>
            api<void>(`/api/v1/guides/${guideSlug}/overrides/${sectionKey}`, {
                method: "DELETE",
            }),
        onSuccess: (_data, { guideSlug }) => {
            queryClient.invalidateQueries({ queryKey: queryKeys.guideOverrides(guideSlug) });
        },
    });
}

// ── Wahlkreise & Abgeordnete ─────────────────────────────────────────────────
// Read-only and public, like the rest of the project reads: the assignment is
// public information about officeholders.

export type ProjectConstituencies = components["schemas"]["ProjectConstituenciesSchema"];
export type ProjectConstituency = components["schemas"]["ProjectConstituencySchema"];
export type Mandate = components["schemas"]["MandateSchema"];
export type PoliticianListItem = components["schemas"]["PoliticianListItemSchema"];
export type PoliticianDetail = components["schemas"]["PoliticianDetailSchema"];
export type ConstituencyListItem = components["schemas"]["ConstituencyListItemSchema"];
export type ConstituencyDetail = components["schemas"]["ConstituencyDetailSchema"];
export type ParliamentStatus = components["schemas"]["ParliamentStatusSchema"];

export function useProjectConstituencies(projectId: number) {
    return useQuery({
        queryKey: queryKeys.projectConstituencies(projectId),
        queryFn: () => api<ProjectConstituencies>(`/api/v1/projects/${projectId}/constituencies`),
        enabled: !Number.isNaN(projectId),
    });
}

export function useParliamentStatus() {
    return useQuery({
        queryKey: queryKeys.parliamentStatus,
        queryFn: () => api<ParliamentStatus>("/api/v1/parliament/status"),
    });
}

/** Refresh people, mandates and committees from abgeordnetenwatch (Celery). */
export function useStartParliamentImport() {
    return useMutation({
        mutationFn: () =>
            api<TaskLaunchResponse>("/api/v1/parliament/import", { method: "POST" }),
    });
}

/** Rebuild project ↔ constituency links for the whole portfolio (Celery). */
export function useStartConstituencyLinkRebuild() {
    return useMutation({
        mutationFn: () =>
            api<TaskLaunchResponse>("/api/v1/parliament/recompute-links", { method: "POST" }),
    });
}

/** Upload the constituency outlines (GeoJSON); the worker imports them and rebuilds the links. */
export function useStartConstituencyImport() {
    return useMutation({
        mutationFn: ({ file, electionYear }: { file: File; electionYear: number }) => {
            const form = new FormData();
            form.append("geojson", file);
            form.append("election_year", String(electionYear));
            return api<TaskLaunchResponse>("/api/v1/parliament/constituencies/import", {
                method: "POST",
                body: form,
            });
        },
    });
}

export function usePoliticians(params: {
    query?: string;
    committee?: string | null;
    fraction?: string | null;
}) {
    const query = params.query?.trim() ?? "";
    const committee = params.committee ?? null;
    const fraction = params.fraction ?? null;
    return useQuery({
        queryKey: queryKeys.politiciansFiltered(query, committee, fraction),
        queryFn: () => {
            const search = new URLSearchParams();
            if (query) search.set("query", query);
            if (committee) search.set("committee", committee);
            if (fraction) search.set("fraction", fraction);
            const suffix = search.toString();
            return api<PoliticianListItem[]>(
                `/api/v1/parliament/politicians${suffix ? `?${suffix}` : ""}`,
            );
        },
    });
}

export function usePolitician(mandateId: number | null) {
    return useQuery({
        queryKey: queryKeys.politician(mandateId ?? 0),
        queryFn: () => api<PoliticianDetail>(`/api/v1/parliament/politicians/${mandateId}`),
        enabled: mandateId !== null,
    });
}

export function useConstituencies() {
    return useQuery({
        queryKey: queryKeys.constituencies,
        queryFn: () => api<ConstituencyListItem[]>("/api/v1/parliament/constituencies"),
    });
}

export function useConstituency(constituencyId: number | null) {
    return useQuery({
        queryKey: queryKeys.constituency(constituencyId ?? 0),
        queryFn: () => api<ConstituencyDetail>(`/api/v1/parliament/constituencies/${constituencyId}`),
        enabled: constituencyId !== null,
    });
}

export type ConstituencyFeatureCollection = {
    type: "FeatureCollection";
    attribution?: string;
    features: Array<{
        type: "Feature";
        id?: number;
        geometry: unknown;
        properties: {
            constituency_id: number;
            number: number;
            name: string;
            state: string | null;
        };
    }>;
};

export function useConstituencyGeojson(enabled: boolean) {
    return useQuery({
        queryKey: queryKeys.constituencyGeojson,
        queryFn: () =>
            api<ConstituencyFeatureCollection>("/api/v1/parliament/constituencies/geojson"),
        enabled,
        // The outlines change once per election — no reason to refetch them.
        staleTime: Infinity,
    });
}

// ---------------------------------------------------------------------------
// GVFG-Bundesprogramm (docs/features/feature-gvfg-import.md)
// ---------------------------------------------------------------------------

export type GvfgParseResultSummary = components["schemas"]["GvfgParseResultSummary"];
export type GvfgParseResultDetail = components["schemas"]["GvfgParseResultDetail"];
export type GvfgProgram = components["schemas"]["GvfgProgramSchema"];
export type GvfgEntry = components["schemas"]["GvfgEntrySchema"];
export type GvfgProjectEntry = components["schemas"]["GvfgProjectEntrySchema"];
export type GvfgConfirmRequest = components["schemas"]["GvfgConfirmRequest"];
export type GvfgConfirmResponse = components["schemas"]["GvfgConfirmResponse"];

/** One amount line of a parsed Vorhaben (result_json is untyped on the wire). */
export type GvfgParsedAmount = {
    category: "SUM" | "A" | "B" | "C";
    computed: boolean;
    cost_total: string | null;
    cost_eligible: string | null;
    aid_total: string | null;
    periods: Record<string, string>;
};

export type GvfgParsedEntry = {
    key: string;
    key_raw: string;
    land: string;
    kind: "kommunal" | "db";
    part: "finanzrelevant" | "nachrichtlich";
    page: number;
    city: string | null;
    name: string | null;
    lph: string | null;
    funding_type: string | null;
    funding_rate: number | null;
    amounts: GvfgParsedAmount[];
};

export type GvfgSuggestion = {
    selected: number[];
    source: "previous" | "key" | "key_without_suffix" | "none";
    candidates: { id: number; score: number; reason: string }[];
    flags: string[];
};

export type GvfgParseResultJson = {
    title: string | null;
    year_from: number;
    year_to: number;
    stand: string | null;
    is_annex: boolean;
    periods: { label: string; year_from: number | null; year_to: number | null; kind: string }[];
    entries: GvfgParsedEntry[];
    warnings: string[];
    suggestions: {
        by_key: Record<string, GvfgSuggestion>;
        projects: Record<string, { id: number; name: string; project_number: string | null; is_draft: boolean }>;
    };
};

export function useGvfgParseResults() {
    return useQuery({
        queryKey: queryKeys.gvfgParseResults,
        queryFn: () => api<GvfgParseResultSummary[]>("/api/v1/import/gvfg/parse-result"),
    });
}

export function useGvfgParseResult(id: number) {
    return useQuery({
        queryKey: queryKeys.gvfgParseResult(id),
        enabled: Number.isFinite(id),
        queryFn: () => api<GvfgParseResultDetail>(`/api/v1/import/gvfg/parse-result/${id}`),
    });
}

export function useStartGvfgImport() {
    return useMutation({
        mutationFn: (pdf: File) => {
            const form = new FormData();
            form.append("pdf", pdf);
            return api<TaskLaunchResponse>("/api/v1/import/gvfg/parse", { method: "POST", body: form });
        },
    });
}

export function useDeleteGvfgParseResult() {
    return useInvalidatingMutation(
        (id: number) => api<void>(`/api/v1/import/gvfg/parse-result/${id}`, { method: "DELETE" }),
        [queryKeys.gvfgParseResults],
    );
}

export function useConfirmGvfgImport() {
    return useInvalidatingMutation(
        ({ id, body }: { id: number; body: GvfgConfirmRequest }) =>
            api<GvfgConfirmResponse>(`/api/v1/import/gvfg/parse-result/${id}/confirm`, {
                method: "POST",
                json: body,
            }),
        (_data, { id }) => [
            queryKeys.gvfgParseResults,
            queryKeys.gvfgParseResult(id),
            queryKeys.gvfgPrograms,
            queryKeys.projects,
            queryKeys.projectGroups,
        ],
    );
}

export function useGvfgPrograms() {
    return useQuery({
        queryKey: queryKeys.gvfgPrograms,
        queryFn: () => api<GvfgProgram[]>("/api/v1/gvfg/programs"),
    });
}

export function useGvfgProgramEntries(programId: number | null) {
    return useQuery({
        queryKey: queryKeys.gvfgProgramEntries(programId ?? Number.NaN),
        enabled: programId !== null && Number.isFinite(programId),
        queryFn: () => api<GvfgEntry[]>(`/api/v1/gvfg/programs/${programId}/entries`),
    });
}

/** GVFG entries of a project — with those of its direct subprojects, so a
 *  parent can show "Förderung in Teilprojekten". */
export function useProjectGvfg(projectId: number, withSubprojects = true) {
    return useQuery({
        queryKey: queryKeys.projectGvfg(projectId, withSubprojects),
        enabled: Number.isFinite(projectId),
        queryFn: () =>
            api<GvfgProjectEntry[]>(
                `/api/v1/gvfg/projects/${projectId}/entries?with_subprojects=${withSubprojects}`,
            ),
    });
}

// ---------------------------------------------------------------------------
// Infraplan (docs/features/feature-infraplan-import.md)
// ---------------------------------------------------------------------------

export type InfraplanParseResultListItem = components["schemas"]["InfraplanParseResultListItem"];
export type InfraplanParseResult = components["schemas"]["InfraplanParseResultSchema"];
export type InfraplanParsedRow = components["schemas"]["InfraplanParsedRow"];
export type InfraplanSectionKey = InfraplanParsedRow["section"];
export type InfraplanWarning = components["schemas"]["InfraplanWarning"];
export type InfraplanRowPatch = components["schemas"]["InfraplanRowPatch"];
export type InfraplanConfirmRequest = components["schemas"]["InfraplanConfirmRequest"];
export type InfraplanConfirmResult = components["schemas"]["InfraplanConfirmResult"];
export type InfraplanReport = components["schemas"]["InfraplanReportSchema"];
export type InfraplanKpi = components["schemas"]["InfraplanKpiSchema"];
export type InfraplanKpiValue = components["schemas"]["InfraplanKpiValueSchema"];
export type InfraplanKpiValueInput = components["schemas"]["InfraplanKpiValueInput"];
export type InfraplanKpiValuesUpdate = components["schemas"]["InfraplanKpiValuesUpdate"];
export type InfraplanPublicReport = components["schemas"]["InfraplanPublicReport"];
export type InfraplanReportEntry = components["schemas"]["InfraplanReportEntrySchema"];
export type InfraplanPublicKpi = components["schemas"]["InfraplanPublicKpi"];
export type InfraplanProjectEntry = components["schemas"]["InfraplanProjectEntrySchema"];
export type ProjectInfraplan = components["schemas"]["ProjectInfraplanSchema"];
export type InfraplanCostForecast = components["schemas"]["InfraplanCostForecast"];
export type UnassignedInfraplanEntry = components["schemas"]["UnassignedInfraplanEntrySchema"];

const INFRAPLAN_IMPORT = "/api/v1/import/infraplan";

/** URL of a rendered PDF page of a draft (cookie auth, usable as <img src>). */
export function infraplanPageImageUrl(parseResultId: number, page: number, apiBase: string): string {
    return `${apiBase}${INFRAPLAN_IMPORT}/parse-result/${parseResultId}/page/${page}.png`;
}

export function useInfraplanParseResults() {
    return useQuery({
        queryKey: queryKeys.infraplanParseResults,
        queryFn: () => api<InfraplanParseResultListItem[]>(`${INFRAPLAN_IMPORT}/parse-result`),
        // A draft that is still being read updates itself.
        refetchInterval: (query) =>
            (query.state.data ?? []).some((d) => d.status === "PENDING" || d.status === "RUNNING") ? 4000 : false,
    });
}

export function useInfraplanParseResult(id: number) {
    return useQuery({
        queryKey: queryKeys.infraplanParseResult(id),
        enabled: Number.isFinite(id),
        queryFn: () => api<InfraplanParseResult>(`${INFRAPLAN_IMPORT}/parse-result/${id}`),
        refetchInterval: (query) => {
            const status = query.state.data?.status;
            return status === "PENDING" || status === "RUNNING" ? 3000 : false;
        },
    });
}

export function useStartInfraplanImport() {
    return useInvalidatingMutation(
        ({ pdf, year }: { pdf: File; year: number }) => {
            const form = new FormData();
            form.append("pdf", pdf);
            form.append("year", String(year));
            return api<components["schemas"]["InfraplanParseLaunchResponse"]>(`${INFRAPLAN_IMPORT}/parse`, {
                method: "POST",
                body: form,
            });
        },
        [queryKeys.infraplanParseResults],
    );
}

export function useReparseInfraplan() {
    return useInvalidatingMutation(
        (id: number) =>
            api<components["schemas"]["InfraplanParseLaunchResponse"]>(
                `${INFRAPLAN_IMPORT}/parse-result/${id}/reparse`,
                { method: "POST" },
            ),
        (_data, id) => [queryKeys.infraplanParseResults, queryKeys.infraplanParseResult(id)],
    );
}

export function useDeleteInfraplanParseResult() {
    return useInvalidatingMutation(
        (id: number) => api<void>(`${INFRAPLAN_IMPORT}/parse-result/${id}`, { method: "DELETE" }),
        [queryKeys.infraplanParseResults],
    );
}

/** Replace one row of a cached draft and keep its assigned count in step. */
function withRow(draft: InfraplanParseResult, row: InfraplanParsedRow): InfraplanParseResult {
    if (!draft.result_json) return draft;
    const rows = draft.result_json.rows.map((r) => (r.row_key === row.row_key ? row : r));
    return {
        ...draft,
        result_json: { ...draft.result_json, rows },
        assigned_count: rows.filter((r) => (r.project_ids ?? []).length > 0).length,
    };
}

/** PATCH a draft row; the answer replaces the row in the cache (no refetch of
 *  the whole draft, which carries several hundred rows). */
export function usePatchInfraplanRow(parseResultId: number) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({ rowKey, patch }: { rowKey: string; patch: InfraplanRowPatch }) =>
            api<InfraplanParsedRow>(
                `${INFRAPLAN_IMPORT}/parse-result/${parseResultId}/rows/${encodeURIComponent(rowKey)}`,
                { method: "PATCH", json: patch },
            ),
        onSuccess: (row) => {
            queryClient.setQueryData<InfraplanParseResult>(queryKeys.infraplanParseResult(parseResultId), (old) =>
                old ? withRow(old, row) : old,
            );
            queryClient.invalidateQueries({ queryKey: queryKeys.infraplanParseResults });
        },
    });
}

export function useApplyInfraplanSuggestions(parseResultId: number) {
    return useInvalidatingMutation(
        (body: components["schemas"]["InfraplanApplySuggestions"]) =>
            api<components["schemas"]["InfraplanApplyResult"]>(
                `${INFRAPLAN_IMPORT}/parse-result/${parseResultId}/apply-suggestions`,
                { method: "POST", json: body },
            ),
        [queryKeys.infraplanParseResult(parseResultId), queryKeys.infraplanParseResults],
    );
}

export function useCreateInfraplanSubproject(parseResultId: number) {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({ rowKey, parentId, name }: { rowKey: string; parentId: number; name?: string | null }) =>
            api<components["schemas"]["InfraplanSubprojectResult"]>(
                `${INFRAPLAN_IMPORT}/parse-result/${parseResultId}/rows/${encodeURIComponent(rowKey)}/subproject`,
                { method: "POST", json: { parent_id: parentId, name: name || null } },
            ),
        onSuccess: (result) => {
            queryClient.setQueryData<InfraplanParseResult>(queryKeys.infraplanParseResult(parseResultId), (old) =>
                old ? withRow(old, result.row) : old,
            );
            // The new subproject must show up in every project picker.
            queryClient.invalidateQueries({ queryKey: queryKeys.projects });
            queryClient.invalidateQueries({ queryKey: queryKeys.infraplanParseResult(parseResultId) });
        },
    });
}

export function useConfirmInfraplanImport() {
    return useInvalidatingMutation(
        (body: InfraplanConfirmRequest) =>
            api<InfraplanConfirmResult>(`${INFRAPLAN_IMPORT}/confirm`, { method: "POST", json: body }),
        (_data, body) => [
            queryKeys.infraplanParseResults,
            queryKeys.infraplanParseResult(body.parse_result_id),
            queryKeys.infraplanReports,
            queryKeys.infraplanPublic,
            queryKeys.adminUnassignedInfraplanEntries,
            queryKeys.progress,
            queryKeys.projects,
        ],
    );
}

export function useInfraplanReports(enabled = true) {
    return useQuery({
        queryKey: queryKeys.infraplanReports,
        queryFn: () => api<InfraplanReport[]>(`${INFRAPLAN_IMPORT}/report`),
        enabled,
    });
}

export function useDeleteInfraplanReport() {
    return useInvalidatingMutation(
        (year: number) => api<void>(`${INFRAPLAN_IMPORT}/report/${year}`, { method: "DELETE" }),
        [
            queryKeys.infraplanReports,
            queryKeys.infraplanParseResults,
            queryKeys.infraplanPublic,
            queryKeys.adminUnassignedInfraplanEntries,
            queryKeys.progress,
        ],
    );
}

export function useInfraplanKpis() {
    return useQuery({
        queryKey: queryKeys.infraplanKpis,
        queryFn: () => api<InfraplanKpi[]>(`${INFRAPLAN_IMPORT}/kpis`),
    });
}

export type InfraplanKpiUpdate = components["schemas"]["InfraplanKpiUpdate"];

/** Admin settings of one KPI (name, unit, how /infraplan draws it). */
export function useUpdateInfraplanKpi() {
    return useInvalidatingMutation(
        ({ key, body }: { key: string; body: InfraplanKpiUpdate }) =>
            api<InfraplanKpi>(`${INFRAPLAN_IMPORT}/kpis/${encodeURIComponent(key)}`, { method: "PATCH", json: body }),
        [queryKeys.infraplanKpis, queryKeys.infraplanPublicKpis],
    );
}

export function useInfraplanKpiValues(year: number) {
    return useQuery({
        queryKey: queryKeys.infraplanKpiValues(year),
        enabled: Number.isFinite(year),
        queryFn: () => api<InfraplanKpiValue[]>(`${INFRAPLAN_IMPORT}/report/${year}/kpi-values`),
    });
}

export function useSaveInfraplanKpiValues(year: number) {
    return useInvalidatingMutation(
        (body: InfraplanKpiValuesUpdate) =>
            api<components["schemas"]["InfraplanKpiValuesResult"]>(`${INFRAPLAN_IMPORT}/report/${year}/kpi-values`, {
                method: "PUT",
                json: body,
            }),
        [
            queryKeys.infraplanKpiValues(year),
            queryKeys.infraplanKpis,
            queryKeys.infraplanReports,
            queryKeys.infraplanPublicKpis,
        ],
    );
}

export function useApproveInfraplanKpiValues(year: number) {
    return useInvalidatingMutation(
        () =>
            api<components["schemas"]["InfraplanKpiApproveResult"]>(
                `${INFRAPLAN_IMPORT}/report/${year}/kpi-values/approve`,
                { method: "POST" },
            ),
        [queryKeys.infraplanKpiValues(year), queryKeys.infraplanReports, queryKeys.infraplanPublicKpis],
    );
}

// --- Public ------------------------------------------------------------------

export function useInfraplanPublicReports() {
    return useQuery({
        queryKey: queryKeys.infraplanPublicReports,
        queryFn: () => api<InfraplanPublicReport[]>("/api/v1/infraplan/reports"),
    });
}

export function useInfraplanReportEntries(year: number | null) {
    return useQuery({
        queryKey: queryKeys.infraplanPublicEntries(year ?? Number.NaN),
        enabled: year !== null && Number.isFinite(year),
        queryFn: () => api<InfraplanReportEntry[]>(`/api/v1/infraplan/reports/${year}/entries`),
    });
}

export function useInfraplanPublicKpis() {
    return useQuery({
        queryKey: queryKeys.infraplanPublicKpis,
        queryFn: () => api<InfraplanPublicKpi[]>("/api/v1/infraplan/kpis"),
    });
}

export function useProjectInfraplan(projectId: number) {
    return useQuery({
        queryKey: queryKeys.projectInfraplan(projectId),
        enabled: Number.isFinite(projectId),
        queryFn: () => api<ProjectInfraplan>(`/api/v1/infraplan/projects/${projectId}`),
    });
}

// --- Admin: Offene Zuordnungen -----------------------------------------------

/** Infraplan entries of the newest year without a project. */
export function useUnassignedInfraplanEntries(enabled = true) {
    return useQuery({
        queryKey: queryKeys.adminUnassignedInfraplanEntries,
        queryFn: () => api<UnassignedInfraplanEntry[]>("/api/v1/admin/unassigned-infraplan-entries"),
        enabled,
    });
}

export function useAssignInfraplanEntry() {
    return useInvalidatingMutation(
        ({ entryId, projectIds }: { entryId: number; projectIds: number[] }) =>
            api<void>(`/api/v1/admin/unassigned-infraplan-entries/${entryId}/assign`, {
                method: "PATCH",
                json: { project_ids: projectIds },
            }),
        [
            queryKeys.adminUnassignedInfraplanEntries,
            queryKeys.infraplanReports,
            queryKeys.infraplanPublic,
            queryKeys.progress,
        ],
    );
}

// --- Admin: „Dauerhaft ignorieren“ (feature-unassigned-assignments.md) ------

export type AssignmentKind = components["schemas"]["DismissedAssignmentSchema"]["kind"];
export type DismissedAssignment = components["schemas"]["DismissedAssignmentSchema"];

const UNASSIGNED_KEY: Record<AssignmentKind, readonly unknown[]> = {
    finve: queryKeys.adminUnassignedFinves,
    vib: queryKeys.adminUnassignedVibEntries,
    gvfg: queryKeys.adminUnassignedGvfgEntries,
    infraplan: queryKeys.adminUnassignedInfraplanEntries,
};

/** Records hidden from „Offene Zuordnungen“, newest first. */
export function useDismissedAssignments(enabled = true) {
    return useQuery({
        queryKey: queryKeys.adminDismissedAssignments,
        queryFn: () => api<DismissedAssignment[]>("/api/v1/admin/dismissed-assignments"),
        enabled,
    });
}

/** Ignore an open record for good; it leaves its list and the header count. */
export function useDismissAssignment() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({ kind, entryId, note }: { kind: AssignmentKind; entryId: number; note?: string | null }) =>
            api<void>(`/api/v1/admin/dismissed-assignments/${kind}/${entryId}`, {
                method: "PUT",
                json: { note: note || null },
            }),
        onSuccess: (_data, { kind }) => {
            queryClient.invalidateQueries({ queryKey: UNASSIGNED_KEY[kind] });
            queryClient.invalidateQueries({ queryKey: queryKeys.adminDismissedAssignments });
        },
    });
}

/** Undo „Dauerhaft ignorieren“; the record is open again. */
export function useRestoreAssignment() {
    const queryClient = useQueryClient();
    return useMutation({
        mutationFn: ({ kind, entryId }: { kind: AssignmentKind; entryId: number }) =>
            api<void>(`/api/v1/admin/dismissed-assignments/${kind}/${entryId}`, { method: "DELETE" }),
        onSuccess: (_data, { kind }) => {
            queryClient.invalidateQueries({ queryKey: UNASSIGNED_KEY[kind] });
            queryClient.invalidateQueries({ queryKey: queryKeys.adminDismissedAssignments });
        },
    });
}

// ---------------------------------------------------------------------------
// InfraGO-Zustandsbericht (docs/features/feature-zustandsbericht.md)
// ---------------------------------------------------------------------------

export type ConditionPublicReport = components["schemas"]["ConditionPublicReport"];
export type ConditionPublicYear = components["schemas"]["ConditionPublicYear"];
export type ConditionAssetClass = components["schemas"]["ConditionAssetClassSchema"];
export type ConditionValue = components["schemas"]["ConditionValueSchema"];
export type ConditionSeriesValue = components["schemas"]["ConditionSeriesValue"];
export type ConditionReport = components["schemas"]["ConditionReportSchema"];
export type ConditionCheckResult = components["schemas"]["ConditionCheckResult"];
export type ConditionReportCreate = components["schemas"]["ConditionReportCreate"];

const CONDITION = "/api/v1/condition";
const CONDITION_IMPORT = "/api/v1/import/condition";

export function useConditionPublicReports() {
    return useQuery({
        queryKey: queryKeys.conditionPublicReports,
        queryFn: () => api<ConditionPublicReport[]>(`${CONDITION}/reports`),
    });
}

export function useConditionPublicYear(year: number | null) {
    return useQuery({
        queryKey: queryKeys.conditionPublicYear(year ?? 0),
        enabled: year !== null,
        queryFn: () => api<ConditionPublicYear>(`${CONDITION}/reports/${year}`),
    });
}

export function useConditionPublicSeries() {
    return useQuery({
        queryKey: queryKeys.conditionPublicSeries,
        queryFn: () => api<ConditionSeriesValue[]>(`${CONDITION}/series`),
    });
}

/** URL of a rendered page of a report's PDF (cookie auth, usable as <img src>). */
export function conditionPageImageUrl(year: number, page: number, apiBase: string): string {
    return `${apiBase}${CONDITION_IMPORT}/reports/${year}/page/${page}.png`;
}

export function useConditionImportReports() {
    return useQuery({
        queryKey: queryKeys.conditionImportReports,
        queryFn: () => api<ConditionReport[]>(`${CONDITION_IMPORT}/reports`),
    });
}

export function useConditionImportValues(year: number) {
    return useQuery({
        queryKey: queryKeys.conditionImportValues(year),
        queryFn: () => api<ConditionValue[]>(`${CONDITION_IMPORT}/reports/${year}/values`),
    });
}

export function useConditionImportCheck(year: number) {
    return useQuery({
        queryKey: queryKeys.conditionImportCheck(year),
        queryFn: () => api<ConditionCheckResult>(`${CONDITION_IMPORT}/reports/${year}/check`),
    });
}

export function useConditionImportClasses() {
    return useQuery({
        queryKey: queryKeys.conditionImportClasses,
        queryFn: () => api<ConditionAssetClass[]>(`${CONDITION_IMPORT}/classes`),
    });
}

export function useCreateConditionReport() {
    return useInvalidatingMutation(
        (body: ConditionReportCreate) =>
            api<ConditionReport>(`${CONDITION_IMPORT}/reports`, { method: "POST", json: body }),
        [queryKeys.conditionImport],
    );
}

export function useUploadConditionPdf() {
    return useInvalidatingMutation(
        ({ year, pdf }: { year: number; pdf: File }) => {
            const form = new FormData();
            form.append("pdf", pdf);
            return api<ConditionReport>(`${CONDITION_IMPORT}/reports/${year}/pdf`, { method: "POST", body: form });
        },
        [queryKeys.conditionImport],
    );
}

export function useCorrectConditionValue() {
    return useInvalidatingMutation(
        ({ id, value }: { id: number; year: number; value: number }) =>
            api<components["schemas"]["ConditionValueCorrectionResult"]>(`${CONDITION_IMPORT}/values/${id}`, {
                method: "PATCH",
                json: { value },
            }),
        (_data, { year }) => [queryKeys.conditionImportValues(year), queryKeys.conditionImportCheck(year), queryKeys.conditionPublic],
    );
}

export function useDeleteConditionValue() {
    return useInvalidatingMutation(
        ({ id }: { id: number; year: number }) =>
            api<void>(`${CONDITION_IMPORT}/values/${id}`, { method: "DELETE" }),
        (_data, { year }) => [queryKeys.conditionImportValues(year), queryKeys.conditionImportCheck(year), queryKeys.conditionPublic],
    );
}

export function useReleaseConditionReport() {
    return useInvalidatingMutation(
        (year: number) =>
            api<components["schemas"]["ConditionReleaseResult"]>(`${CONDITION_IMPORT}/reports/${year}/release`, {
                method: "POST",
            }),
        [queryKeys.conditionImport, queryKeys.conditionPublic],
    );
}

export function useDeleteConditionReport() {
    return useInvalidatingMutation(
        (year: number) => api<void>(`${CONDITION_IMPORT}/reports/${year}`, { method: "DELETE" }),
        [queryKeys.conditionImport, queryKeys.conditionPublic],
    );
}
