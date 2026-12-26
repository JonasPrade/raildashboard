import { useState } from "react";
import {
    ActionIcon,
    Anchor,
    Badge,
    Button,
    Checkbox,
    Group,
    Pagination,
    SegmentedControl,
    Select,
    Stack,
    Table,
    Text,
    TextInput,
    Title,
} from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { notifications } from "@mantine/notifications";
import { X } from "lucide-react";

import {
    useEbaAssignment,
    useEbaProcedures,
    useProjectOptions,
    type EbaAssignable,
    type EbaAssignmentChange,
    type EbaView,
} from "../../shared/api/queries";
import { filterProjectOption } from "../../lib/filterProjectOption";
import { ResponsiveTable } from "../../shared/ui/ResponsiveTable";
import { LoadingState } from "../../shared/ui/LoadingState";
import { ConfirmBadge } from "../import-review/shared";

const PAGE_SIZE = 25;

const VIEWS: { value: EbaView; label: string }[] = [
    { value: "suggested", label: "Vorschläge" },
    { value: "open", label: "Ohne Zuordnung" },
    { value: "assigned", label: "Zugeordnet" },
    { value: "no_project", label: "Kein Projekt" },
];

type Option = { value: string; label: string };

function AssignmentRow({
    procedure,
    projectOptions,
    onChange,
}: {
    procedure: EbaAssignable;
    projectOptions: Option[];
    onChange: (change: EbaAssignmentChange) => void;
}) {
    const vorhaben_id = procedure.vorhaben_id;
    return (
        <Table.Tr>
            <Table.Td>
                <Stack gap={2}>
                    <Anchor href={procedure.url} target="_blank" rel="noreferrer" size="sm">
                        {procedure.title}
                    </Anchor>
                    <Text size="xs" c="dimmed">
                        {[vorhaben_id, procedure.place, procedure.line].filter(Boolean).join(" · ")}
                    </Text>
                </Stack>
            </Table.Td>
            <Table.Td style={{ width: "45%" }}>
                <Stack gap="xs">
                    {procedure.projects.map((link) => (
                        <Stack key={link.project_id} gap={4}>
                            <Group gap="xs" wrap="nowrap" justify="space-between">
                                <Text size="sm">{link.project_name}</Text>
                                <ActionIcon
                                    variant="subtle"
                                    color="gray"
                                    aria-label="Zuordnung entfernen"
                                    onClick={() => onChange({ vorhaben_id, project_id: link.project_id, remove: true })}
                                >
                                    <X size={14} />
                                </ActionIcon>
                            </Group>
                            <Group gap="md">
                                <ConfirmBadge
                                    confirmed={link.confirmed}
                                    canConfirm
                                    onToggle={() =>
                                        onChange({ vorhaben_id, project_id: link.project_id, confirmed: !link.confirmed })
                                    }
                                />
                                <Checkbox
                                    size="xs"
                                    label="deckt nur einen Teil ab"
                                    checked={link.is_partial}
                                    onChange={(e) =>
                                        onChange({
                                            vorhaben_id,
                                            project_id: link.project_id,
                                            is_partial: e.currentTarget.checked,
                                        })
                                    }
                                />
                            </Group>
                        </Stack>
                    ))}
                    {procedure.no_project ? (
                        <Group gap="xs">
                            <Badge variant="light" color="gray">
                                kein Projekt
                            </Badge>
                            <Button
                                size="compact-xs"
                                variant="subtle"
                                onClick={() => onChange({ vorhaben_id, no_project: false })}
                            >
                                Zurücknehmen
                            </Button>
                        </Group>
                    ) : (
                        <Group gap="xs" wrap="nowrap">
                            {/* A choice by hand is a decision of a person, so it is confirmed at once. */}
                            <Select
                                style={{ flex: 1 }}
                                size="xs"
                                placeholder="Projekt zuordnen …"
                                data={projectOptions}
                                value={null}
                                onChange={(v) =>
                                    v && onChange({ vorhaben_id, project_id: Number(v), confirmed: true })
                                }
                                searchable
                                filter={filterProjectOption}
                                nothingFoundMessage="Kein Projekt gefunden"
                            />
                            {procedure.projects.length === 0 && (
                                <Button
                                    size="compact-xs"
                                    variant="subtle"
                                    color="gray"
                                    onClick={() => onChange({ vorhaben_id, no_project: true })}
                                >
                                    Kein Projekt
                                </Button>
                            )}
                        </Group>
                    )}
                </Stack>
            </Table.Td>
        </Table.Tr>
    );
}

export default function EbaAssignmentSection() {
    const [view, setView] = useState<EbaView>("suggested");
    const [search, setSearch] = useState("");
    const [page, setPage] = useState(1);
    const [debounced] = useDebouncedValue(search.trim(), 300);
    const list = useEbaProcedures(view, debounced, (page - 1) * PAGE_SIZE, PAGE_SIZE);
    const { data: projects } = useProjectOptions();
    const assignment = useEbaAssignment();

    const projectOptions: Option[] = (projects ?? [])
        .filter((p) => p.id != null && p.name)
        .map((p) => ({ value: String(p.id), label: p.superior_project_id ? `   ↳ ${p.name}` : (p.name as string) }));

    const change = (next: EbaAssignmentChange) =>
        assignment.mutate(next, {
            onError: () =>
                notifications.show({ color: "red", title: "Fehler", message: "Die Änderung wurde nicht gespeichert." }),
        });

    const pages = Math.max(1, Math.ceil((list.data?.total ?? 0) / PAGE_SIZE));

    return (
        <Stack gap="xs">
            <Title order={3}>Zuordnung zu Projekten</Title>
            <Text size="sm" c="dimmed">
                Nur bestätigte Zuordnungen erscheinen auf der Projektseite. Vorschläge kommen von Claude (Skill
                eba-zuordnung); eine hier selbst gewählte Zuordnung gilt sofort als bestätigt.
            </Text>
            <Group gap="sm">
                <SegmentedControl
                    data={VIEWS}
                    value={view}
                    onChange={(v) => {
                        setView(v as EbaView);
                        setPage(1);
                    }}
                />
                <TextInput
                    placeholder="Titel, Ort, Strecke oder ID"
                    value={search}
                    onChange={(e) => {
                        setSearch(e.currentTarget.value);
                        setPage(1);
                    }}
                />
                <Text size="sm" c="dimmed">
                    {list.data?.total ?? 0} Verfahren
                </Text>
            </Group>
            {list.isLoading ? (
                <LoadingState />
            ) : list.data?.procedures.length ? (
                <ResponsiveTable>
                    <Table.Thead>
                        <Table.Tr>
                            <Table.Th>Verfahren</Table.Th>
                            <Table.Th>Projekt</Table.Th>
                        </Table.Tr>
                    </Table.Thead>
                    <Table.Tbody>
                        {list.data.procedures.map((p) => (
                            <AssignmentRow
                                key={p.vorhaben_id}
                                procedure={p}
                                projectOptions={projectOptions}
                                onChange={change}
                            />
                        ))}
                    </Table.Tbody>
                </ResponsiveTable>
            ) : (
                <Text size="sm" c="dimmed">
                    Keine Verfahren in dieser Ansicht.
                </Text>
            )}
            {pages > 1 && <Pagination total={pages} value={page} onChange={setPage} />}
        </Stack>
    );
}
