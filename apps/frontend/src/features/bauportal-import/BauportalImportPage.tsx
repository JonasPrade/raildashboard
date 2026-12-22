import { useMemo, useState } from "react";
import {
    Alert,
    Anchor,
    Button,
    Badge,
    Container,
    Group,
    SegmentedControl,
    Select,
    Stack,
    Table,
    Text,
    Title,
} from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useQueryClient } from "@tanstack/react-query";
import { CheckCheck, ExternalLink, RefreshCw } from "lucide-react";

import {
    queryKeys,
    useBauportalEntries,
    useConfirmAllBauportal,
    useDismissBauportal,
    useFetchBauportal,
    useProjectOptions,
    useUpdateBauportalEntry,
    type BauportalEntry,
    type BauportalImportSummary,
    type Project,
} from "../../shared/api/queries";
import { apiErrorDetail } from "../../shared/api/client";
import { filterProjectOption } from "../../lib/filterProjectOption";
import CreateDraftProjectModal from "../projects/CreateDraftProjectModal";
import { ResponsiveTable } from "../../shared/ui/ResponsiveTable";
import {
    ConfirmBadge,
    MissingProjectAnchor,
    SavingIndicator,
    TaskProgressIndicator,
    useImportTask,
    usePatchWithToast,
} from "../import-review/shared";
import { PhaseTag } from "../projects/components/progress/PhaseBadge";
import { LoadingState } from "../../shared/ui/LoadingState";
import { effectiveProjectId, groupOf, type Group as Queue } from "./groups";

type ProjectOption = { value: string; label: string };

function MatchRow({
    entry,
    projectOptions,
    onCreateDraft,
}: {
    entry: BauportalEntry;
    projectOptions: ProjectOption[];
    onCreateDraft: (entry: BauportalEntry) => void;
}) {
    const update = useUpdateBauportalEntry();
    const patch = usePatchWithToast(update, entry.id);

    const projectId = effectiveProjectId(entry);
    const isSuggestion = entry.project_id == null && projectId != null;
    const candidates = groupOf(entry) === "check" ? (entry.candidates ?? []) : [];

    return (
        <Table.Tr>
            <Table.Td>
                <Stack gap={2}>
                    <Text size="sm" fw={500}>
                        {entry.shorttitle}
                    </Text>
                    {entry.url && (
                        <Anchor href={entry.url} target="_blank" rel="noreferrer" size="xs">
                            <Group gap={4} wrap="nowrap" component="span">
                                <ExternalLink size={12} />
                                Bauportal
                            </Group>
                        </Anchor>
                    )}
                </Stack>
            </Table.Td>
            <Table.Td>
                {entry.mapped_phase ? (
                    <PhaseTag phase={entry.mapped_phase} />
                ) : (
                    <Text size="xs" c="dimmed" title={entry.status_raw ?? undefined}>
                        kein Beitrag
                    </Text>
                )}
            </Table.Td>
            <Table.Td>
                <Text size="xs" c="dimmed">
                    {entry.projecttime_raw ?? "–"}
                </Text>
            </Table.Td>
            <Table.Td style={{ width: "34%" }}>
                <Stack gap={4}>
                    <Select
                        placeholder="Projekt zuordnen …"
                        data={projectOptions}
                        value={projectId ? String(projectId) : null}
                        onChange={(v) => patch({ project_id: v ? Number(v) : null })}
                        searchable
                        clearable
                        filter={filterProjectOption}
                        nothingFoundMessage="Kein Projekt gefunden"
                    />
                    {candidates.length > 0 && (
                        <Group gap={4}>
                            {candidates.map((c) => (
                                <Button
                                    key={c.id}
                                    size="compact-xs"
                                    variant="light"
                                    onClick={() => patch({ project_id: c.id })}
                                >
                                    {c.name}
                                </Button>
                            ))}
                        </Group>
                    )}
                    <Group gap="xs" justify="space-between" wrap="nowrap">
                        {isSuggestion ? (
                            <Text size="xs" c="dimmed">
                                ✦ Sicherer Treffer – noch nicht übernommen
                            </Text>
                        ) : (
                            <span />
                        )}
                        <Group gap="xs" wrap="nowrap">
                            {!entry.confirmed && !entry.no_project && (
                                <Button
                                    size="compact-xs"
                                    variant="subtle"
                                    color="gray"
                                    onClick={() => patch({ no_project: true })}
                                >
                                    Kein Projekt
                                </Button>
                            )}
                            <MissingProjectAnchor onClick={() => onCreateDraft(entry)} />
                        </Group>
                    </Group>
                </Stack>
            </Table.Td>
            <Table.Td>
                <Group gap="xs" wrap="nowrap">
                    {entry.no_project ? (
                        <Badge
                            variant="light"
                            color="gray"
                            style={{ cursor: "pointer" }}
                            title="Zurücknehmen"
                            onClick={() => patch({ no_project: false })}
                        >
                            kein Projekt
                        </Badge>
                    ) : (
                        <ConfirmBadge
                            confirmed={entry.confirmed}
                            canConfirm={projectId != null}
                            onToggle={() =>
                                patch(
                                    entry.confirmed
                                        ? { confirmed: false }
                                        : { project_id: projectId, confirmed: true },
                                )
                            }
                            blockedTitle="Erst ein Projekt zuordnen"
                        />
                    )}
                    {update.isPending && <SavingIndicator />}
                </Group>
            </Table.Td>
        </Table.Tr>
    );
}

export default function BauportalImportPage() {
    const [selected, setSelected] = useState<Queue | null>(null);
    const { data: entries, isLoading } = useBauportalEntries();
    const { data: projects } = useProjectOptions();
    const fetchBauportal = useFetchBauportal();
    const queryClient = useQueryClient();
    const confirmAll = useConfirmAllBauportal();
    const dismiss = useDismissBauportal();
    const update = useUpdateBauportalEntry();

    const [draftFor, setDraftFor] = useState<BauportalEntry | null>(null);

    const projectOptions = useMemo<ProjectOption[]>(
        () =>
            (projects ?? [])
                .filter((p) => p.id != null && p.name)
                .map((p) => ({
                    value: String(p.id),
                    label: p.superior_project_id ? `   ↳ ${p.name}` : (p.name as string),
                })),
        [projects],
    );

    const queues = useMemo(() => {
        const result: Record<Queue, BauportalEntry[]> = { ready: [], check: [], none: [], done: [] };
        for (const entry of entries ?? []) result[groupOf(entry)].push(entry);
        return result;
    }, [entries]);
    // Until the editor picks a queue, show the first one that still has work.
    const queue: Queue =
        selected ?? (["ready", "check", "none"] as const).find((q) => queues[q].length) ?? "done";

    // The fetch is a Celery task — the same one the scheduler runs every night
    // at 02:40 (feature-routine-abrufe.md). The button only starts it early.
    const fetchTask = useImportTask({
        onSuccess: (result) => {
            fetchTask.reset();
            const summary = result as BauportalImportSummary;
            queryClient.invalidateQueries({ queryKey: queryKeys.bauportalEntries });
            queryClient.invalidateQueries({ queryKey: queryKeys.routineJobs });
            notifications.show({
                color: "green",
                title: "Bauportal abgerufen",
                message:
                    `${summary.fetched} Einträge · ${summary.created} neu · ${summary.updated} aktualisiert` +
                    (summary.status_changed ? ` · ${summary.status_changed} Statuswechsel` : ""),
            });
        },
        onFailure: (error) => {
            queryClient.invalidateQueries({ queryKey: queryKeys.routineJobs });
            notifications.show({
                color: "red",
                title: "Abruf fehlgeschlagen",
                message: error ?? "Die Bauportal-API ist nicht erreichbar.",
                autoClose: false,
            });
        },
    });
    const fetchBusy = fetchBauportal.isPending || fetchTask.taskId !== null;

    const handleFetch = () => {
        fetchBauportal.mutate(undefined, {
            onSuccess: (response) => fetchTask.start(response.task_id),
            onError: (error) =>
                notifications.show({
                    color: "orange",
                    title: "Abruf nicht gestartet",
                    message: apiErrorDetail(error, "Der Abruf konnte nicht gestartet werden."),
                }),
        });
    };

    const handleConfirmAll = () => {
        confirmAll.mutate(queues.ready.map((e) => e.id), {
            onSuccess: (res) =>
                notifications.show({
                    color: "green",
                    title: "Übernommen",
                    message: `${res.confirmed} Einträge bestätigt — du kannst Zuordnungen weiterhin anpassen.`,
                }),
            onError: () =>
                notifications.show({
                    color: "red",
                    title: "Fehler",
                    message: "Die Einträge konnten nicht übernommen werden.",
                }),
        });
    };

    const handleDismissAll = () => {
        dismiss.mutate(queues.none.map((e) => e.id), {
            onSuccess: (res) =>
                notifications.show({
                    color: "green",
                    title: "Abgelegt",
                    message: `${res.dismissed} Einträge ohne Projekt abgelegt.`,
                }),
            onError: () =>
                notifications.show({
                    color: "red",
                    title: "Fehler",
                    message: "Die Einträge konnten nicht abgelegt werden.",
                }),
        });
    };

    // A newly created draft is assigned (unconfirmed) so the editor still reviews it.
    const handleDraftCreated = (entry: BauportalEntry) => (project: Project) => {
        if (project.id == null) return;
        update.mutate({ entryId: entry.id, data: { project_id: project.id } });
    };

    return (
        <Container size="xl" py="xl">
            <Stack gap="lg">
                <Group justify="space-between" align="flex-start">
                    <Stack gap={4}>
                        <Title order={2}>DB-Bauportal</Title>
                        <Text c="dimmed" size="sm">
                            Aktuellen Bau-/Planungsstand aus der offenen Bauportal-API abrufen und
                            den Projekten zuordnen. Sichere Treffer lassen sich gesammelt
                            übernehmen, Einträge ohne Projekt gesammelt ablegen; nur der Rest
                            braucht einen Blick. Bestätigte Zuordnungen erzeugen eine abgeleitete
                            Beobachtung (Quelle „Bauportal").
                        </Text>
                        <Text c="dimmed" size="sm">
                            Der Abruf läuft jede Nacht um 02:40 Uhr von selbst; der Knopf holt
                            ihn vor. Projekte, deren bestätigter Eintrag den Status wechselt,
                            werden danach sofort neu berechnet.
                        </Text>
                    </Stack>
                    <Group gap="sm">
                        {queue === "ready" && queues.ready.length > 0 && (
                            <Button
                                leftSection={<CheckCheck size={16} />}
                                onClick={handleConfirmAll}
                                loading={confirmAll.isPending}
                            >
                                Alle übernehmen ({queues.ready.length})
                            </Button>
                        )}
                        {queue === "none" && queues.none.length > 0 && (
                            <Button
                                leftSection={<CheckCheck size={16} />}
                                onClick={handleDismissAll}
                                loading={dismiss.isPending}
                            >
                                Alle ohne Projekt ablegen ({queues.none.length})
                            </Button>
                        )}
                        <Button
                            leftSection={<RefreshCw size={16} />}
                            onClick={handleFetch}
                            loading={fetchBusy}
                            variant="light"
                        >
                            Bauportal abrufen
                        </Button>
                    </Group>
                </Group>

                {fetchTask.taskId !== null && (
                    <TaskProgressIndicator
                        progress={fetchTask.progress}
                        label="Bauportal wird abgerufen …"
                        warning={fetchTask.warning}
                    />
                )}

                <SegmentedControl
                    value={queue}
                    onChange={(v) => setSelected(v as Queue)}
                    data={[
                        { value: "ready", label: `Sicher (${queues.ready.length})` },
                        { value: "check", label: `Prüfen (${queues.check.length})` },
                        { value: "none", label: `Ohne Projekt (${queues.none.length})` },
                        { value: "done", label: `Erledigt (${queues.done.length})` },
                    ]}
                />

                {isLoading ? (
                    <LoadingState rows={6} />
                ) : !entries || entries.length === 0 ? (
                    <Alert variant="light" title="Keine Daten">
                        Noch keine Bauportal-Einträge. Klicke auf „Bauportal abrufen", um die Liste
                        zu laden.
                    </Alert>
                ) : (
                    <ResponsiveTable minWidth={900} striped highlightOnHover verticalSpacing="sm">
                        <Table.Thead>
                            <Table.Tr>
                                <Table.Th>Bauportal-Projekt</Table.Th>
                                <Table.Th data-role="status">Phase</Table.Th>
                                <Table.Th>Bauzeitraum</Table.Th>
                                <Table.Th>Zuordnung</Table.Th>
                                <Table.Th>Übernehmen</Table.Th>
                            </Table.Tr>
                        </Table.Thead>
                        <Table.Tbody>
                            {queues[queue].map((entry) => (
                                <MatchRow
                                    key={entry.id}
                                    entry={entry}
                                    projectOptions={projectOptions}
                                    onCreateDraft={setDraftFor}
                                />
                            ))}
                        </Table.Tbody>
                    </ResponsiveTable>
                )}
            </Stack>

            <CreateDraftProjectModal
                opened={draftFor !== null}
                onClose={() => setDraftFor(null)}
                initialName={draftFor?.shorttitle}
                sourceLabel="DB-Bauportal"
                onCreated={draftFor ? handleDraftCreated(draftFor) : () => {}}
            />
        </Container>
    );
}
