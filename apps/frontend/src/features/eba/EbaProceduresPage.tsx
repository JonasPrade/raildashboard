import { Anchor, Button, Container, Group, Stack, Table, Text, Title } from "@mantine/core";
import { notifications } from "@mantine/notifications";
import { useQueryClient } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";

import {
    queryKeys,
    useEbaChanges,
    useEbaParticipations,
    useFetchEba,
    type EbaProcedure,
} from "../../shared/api/queries";
import { apiErrorDetail } from "../../shared/api/client";
import { ResponsiveTable } from "../../shared/ui/ResponsiveTable";
import { LoadingState } from "../../shared/ui/LoadingState";
import { TaskProgressIndicator, useImportTask } from "../import-review/shared";
import EbaAssignmentSection from "./EbaAssignmentSection";
import { eventText, germanDate } from "./eventText";

function ProcedureLink({ procedure }: { procedure: EbaProcedure }) {
    return (
        <Stack gap={2}>
            <Anchor href={procedure.url} target="_blank" rel="noreferrer" size="sm">
                {procedure.title}
            </Anchor>
            <Text size="xs" c="dimmed">
                {[procedure.vorhaben_id, procedure.place].filter(Boolean).join(" · ")}
            </Text>
        </Stack>
    );
}

export default function EbaProceduresPage() {
    const queryClient = useQueryClient();
    const changes = useEbaChanges();
    const participations = useEbaParticipations();
    const fetchEba = useFetchEba();

    const refresh = () => {
        queryClient.invalidateQueries({ queryKey: queryKeys.ebaChanges });
        queryClient.invalidateQueries({ queryKey: queryKeys.ebaParticipations });
        queryClient.invalidateQueries({ queryKey: queryKeys.routineJobs });
    };

    const task = useImportTask({
        onSuccess: () => {
            task.reset();
            refresh();
            notifications.show({ color: "green", title: "Abruf abgeschlossen", message: "Die Listen sind aktuell." });
        },
        onFailure: (error) => {
            refresh();
            notifications.show({
                color: "red",
                title: "Abruf fehlgeschlagen",
                message: error ?? "beteiligung.bund.de ist nicht erreichbar.",
                autoClose: false,
            });
        },
    });
    const busy = fetchEba.isPending || task.taskId !== null;

    const handleFetch = () => {
        fetchEba.mutate(undefined, {
            onSuccess: (response) => task.start(response.task_id),
            onError: (error) =>
                notifications.show({
                    color: "orange",
                    title: "Abruf nicht gestartet",
                    message: apiErrorDetail(error, "Der Abruf konnte nicht gestartet werden."),
                }),
        });
    };

    return (
        <Container size="xl" py="xl">
            <Stack gap="lg">
                <Group justify="space-between" align="flex-start">
                    <Stack gap={4}>
                        <Title order={2}>EBA-Verfahren</Title>
                        <Text c="dimmed" size="sm">
                            Planfeststellungsverfahren des Eisenbahn-Bundesamts von beteiligung.bund.de. Der
                            Abruf läuft jede Nacht um 02:10 Uhr und hält fest, was sich geändert hat. Er
                            wartet zwischen zwei Seiten 30 Sekunden und kann deshalb eine halbe Stunde dauern.
                        </Text>
                    </Stack>
                    <Button leftSection={<RefreshCw size={16} />} onClick={handleFetch} loading={busy}>
                        Jetzt abrufen
                    </Button>
                </Group>
                {task.taskId !== null && (
                    <TaskProgressIndicator progress={task.progress} warning={task.warning} label="Abruf läuft …" />
                )}

                <EbaAssignmentSection />

                <Stack gap="xs">
                    <Title order={3}>Öffentlichkeitsbeteiligung möglich</Title>
                    {participations.isLoading ? (
                        <LoadingState />
                    ) : participations.data?.length ? (
                        <ResponsiveTable>
                            <Table.Thead>
                                <Table.Tr>
                                    <Table.Th>Einwendungen bis</Table.Th>
                                    <Table.Th>Verfahren</Table.Th>
                                </Table.Tr>
                            </Table.Thead>
                            <Table.Tbody>
                                {participations.data.map((p) => (
                                    <Table.Tr key={p.id}>
                                        <Table.Td>{germanDate(p.objection_deadline)}</Table.Td>
                                        <Table.Td>
                                            <ProcedureLink procedure={p} />
                                        </Table.Td>
                                    </Table.Tr>
                                ))}
                            </Table.Tbody>
                        </ResponsiveTable>
                    ) : (
                        <Text size="sm" c="dimmed">
                            Keine laufende Beteiligung erfasst.
                        </Text>
                    )}
                </Stack>

                <Stack gap="xs">
                    <Title order={3}>Letzte Änderungen</Title>
                    {changes.isLoading ? (
                        <LoadingState />
                    ) : changes.data?.length ? (
                        <ResponsiveTable>
                            <Table.Thead>
                                <Table.Tr>
                                    <Table.Th>Erkannt am</Table.Th>
                                    <Table.Th>Änderung</Table.Th>
                                    <Table.Th>Verfahren</Table.Th>
                                </Table.Tr>
                            </Table.Thead>
                            <Table.Tbody>
                                {changes.data.map((event) => (
                                    <Table.Tr key={event.id}>
                                        <Table.Td>{germanDate(event.detected_at)}</Table.Td>
                                        <Table.Td>{eventText(event)}</Table.Td>
                                        <Table.Td>
                                            <ProcedureLink procedure={event.procedure} />
                                        </Table.Td>
                                    </Table.Tr>
                                ))}
                            </Table.Tbody>
                        </ResponsiveTable>
                    ) : (
                        <Text size="sm" c="dimmed">
                            Noch keine Änderungen. Der erste Abruf legt nur den Bestand an.
                        </Text>
                    )}
                </Stack>
            </Stack>
        </Container>
    );
}
