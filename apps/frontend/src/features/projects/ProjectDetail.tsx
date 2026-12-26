import { lazy, Suspense, useEffect, useMemo, useRef, useState } from "react";
import { useAuth } from "../../lib/auth";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import {
    ActionIcon,
    Alert,
    Button,
    Collapse,
    Container,
    Grid,
    Group,
    Badge,
    Menu,
    Paper,
    Stack,
    Text,
    Title,
} from "@mantine/core";
import { EllipsisVertical } from "lucide-react";
import { SwatchTag } from "../../shared/ui/SwatchTag";
import { openConfirmModal } from "../../shared/ui/confirmModal";
import { notifications } from "@mantine/notifications";
import { useMutation, useQueryClient } from "@tanstack/react-query";

import {
    type Project,
    invalidateAfterGeometryChange,
    updateProject,
    useDeleteProject,
    useProject,
    useProjectBvwp,
    useProjectBauportal,
    useProjectEba,
    useProjectGvfg,
    useProjectInfraplan,
    useSubprojects,
    queryKeys,
} from "../../shared/api/queries";
import ProjectEdit, { createUpdatePayload, type ProjectEditFormValues } from "./ProjectEdit";
import { useIsMobile } from "../../shared/hooks/useBreakpoint";

// Lazy: pulls in terra-draw + the geometry editor only when the modal is opened.
const GeometryManagementModal = lazy(() => import("../routing/GeometryManagementModal"));
import ProjectSummaryCard from "./ProjectSummaryCard";
import MapView, { type MapViewProject } from "../map/LazyMapView";
import { MAP_COLOR } from "../../shared/theme/semanticColors";
import ProjectHistorySection from "../changelog/ProjectHistorySection";
import ProjectTextsSection from "./ProjectTextsSection";
import ProjectFamilyTreeSection from "./ProjectFamilyTreeSection";
import { ArchiveBanner, ArchiveProjectModal } from "./ProjectArchive";
import { ProjectRegister, type RegisterSection } from "./ProjectRegister";
import FinveSection from "./components/FinveSection";
import BauportalSection from "./components/BauportalSection";
import EbaSection from "./components/EbaSection";
import { bauportalLinkedEntries } from "./components/bauportalEntries";
import GvfgSection from "./components/GvfgSection";
import InfraplanSection from "./components/InfraplanSection";
import ProjectCostBlock from "./components/ProjectCostBlock";
import { gvfgAidMio } from "./components/projectCost";
import ProgressSection from "./components/progress/ProgressSection";
import ProjectConstituencySection from "../abgeordnete/ProjectConstituencySection";
import TasksSection from "../todos/TasksSection";
import TodoEditDrawer from "../todos/TodoEditDrawer";
import BvwpDataSection from "./components/BvwpDataSection";
import VibSection from "./components/VibSection";

type RouteParams = {
    projectId?: string;
};

import { trainCategoryLabels, featureGroups } from "./projectFeatureConfig";
import { LoadingState } from "../../shared/ui/LoadingState";

// ── Detail rows (Projektstammdaten) ──────────────────────────────────────────
// getValue returning null → Zeile wird nicht dargestellt

const SUPERIOR_ROW_ID = "superior";

const detailRows: Array<{
    id?: string;
    label: string;
    getValue: (project: Project) => string | null;
}> = [
    {
        label: "Projektnummer",
        getValue: (project) => project.project_number ?? null,
    },
    {
        label: "Länge",
        getValue: (project) =>
            project.length !== null && project.length !== undefined
                ? `${project.length.toLocaleString("de-DE")} km`
                : null,
    },
    {
        id: SUPERIOR_ROW_ID,
        label: "Übergeordnetes Projekt",
        getValue: (project) =>
            project.superior_project_id !== null && project.superior_project_id !== undefined
                ? String(project.superior_project_id)
                : null,
    },
    {
        label: "Neue Vmax",
        getValue: (project) =>
            project.increase_speed && project.new_vmax !== null && project.new_vmax !== undefined
                ? `${project.new_vmax} km/h`
                : null,
    },
    {
        label: "ETCS-Level",
        getValue: (project) =>
            project.etcs && project.etcs_level !== null && project.etcs_level !== undefined
                ? String(project.etcs_level)
                : null,
    },
    {
        label: "Anzahl Knotenbahnhöfe",
        getValue: (project) =>
            project.junction_station &&
            project.number_junction_station !== null &&
            project.number_junction_station !== undefined
                ? String(project.number_junction_station)
                : null,
    },
    {
        label: "Anzahl Überholbahnhöfe",
        getValue: (project) =>
            project.overtaking_station &&
            project.number_overtaking_station !== null &&
            project.number_overtaking_station !== undefined
                ? String(project.number_overtaking_station)
                : null,
    },
    {
        label: "Anzahl Tankstellen",
        getValue: (project) =>
            (project.filling_stations_efuel ||
                project.filling_stations_h2 ||
                project.filling_stations_diesel) &&
            project.filling_stations_count !== null &&
            project.filling_stations_count !== undefined
                ? String(project.filling_stations_count)
                : null,
    },
];

export default function ProjectDetail() {
    const params = useParams<RouteParams>();
    const navigate = useNavigate();
    const [searchParams] = useSearchParams();
    const queryClient = useQueryClient();
    const isMobile = useIsMobile();

    // Keep the group filter when going back to the overview.
    const groupParam = searchParams.get("group");
    const groupSuffix = groupParam ? `&group=${groupParam}` : "";
    const backToMapLink = `/?view=map${groupSuffix}`;
    const backToListLink = `/?view=list${groupSuffix}`;
    const [editOpened, setEditOpened] = useState(false);
    const [geometryModalOpen, setGeometryModalOpen] = useState(false);
    const [subProjectsOpen, setSubProjectsOpen] = useState(false);
    const [historyOpen, setHistoryOpen] = useState(false);
    const [taskDrawerOpen, setTaskDrawerOpen] = useState(false);

    // Section refs for the table of contents
    const detailsRef = useRef<HTMLDivElement>(null);
    const progressRef = useRef<HTMLDivElement>(null);
    const constituenciesRef = useRef<HTMLDivElement>(null);
    const textsRef = useRef<HTMLDivElement>(null);
    const justificationRef = useRef<HTMLDivElement>(null);
    const costRef = useRef<HTMLDivElement>(null);
    const infraplanRef = useRef<HTMLDivElement>(null);
    const finveRef = useRef<HTMLDivElement>(null);
    const gvfgRef = useRef<HTMLDivElement>(null);
    const bauportalRef = useRef<HTMLDivElement>(null);
    const ebaRef = useRef<HTMLDivElement>(null);
    const bvwpRef = useRef<HTMLDivElement>(null);
    const vibRef = useRef<HTMLDivElement>(null);
    const superiorRef = useRef<HTMLDivElement>(null);
    const subProjectsRef = useRef<HTMLDivElement>(null);
    const tasksRef = useRef<HTMLDivElement>(null);
    const familyTreeRef = useRef<HTMLDivElement>(null);
    const historyRef = useRef<HTMLDivElement>(null);
    const { user, can } = useAuth();
    const canEdit = can("project.edit");
    const canDelete = can("project.delete");
    const canCreateTask = can("todo.create");
    const projectId = Number(params.projectId);

    const isInvalidId = Number.isNaN(projectId);

    const { data, isLoading, isError, error } = useProject(projectId);
    const { data: gvfgEntries } = useProjectGvfg(projectId);
    const { data: infraplan } = useProjectInfraplan(projectId);
    const { data: bauportalEntries } = useProjectBauportal(projectId);
    const { data: ebaProcedures } = useProjectEba(projectId);
    const { data: bvwpData } = useProjectBvwp(projectId);

    const mutation = useMutation({
        mutationFn: (values: ProjectEditFormValues) => updateProject(projectId, createUpdatePayload(values)),
        onSuccess: (updatedProject) => {
            queryClient.setQueryData(queryKeys.project(projectId), updatedProject);
            // A changed parent moves the project in or out of the overview map.
            invalidateAfterGeometryChange(queryClient, updatedProject);
            setEditOpened(false);
            notifications.show({
                color: "green",
                title: "Projekt aktualisiert",
                message: "Die Projektdaten wurden erfolgreich gespeichert.",
            });
        },
        onError: (mutationError: unknown) => {
            const message =
                mutationError instanceof Error
                    ? mutationError.message
                    : "Die Änderungen konnten nicht gespeichert werden.";
            notifications.show({
                color: "red",
                title: "Speichern fehlgeschlagen",
                message,
            });
        },
    });

    const deleteMutation = useDeleteProject();
    const [archiveOpened, setArchiveOpened] = useState(false);

    const project = data;

    // A merged project's old id resolves to the project it was merged into
    // (project_redirect) — show the new id in the address bar.
    useEffect(() => {
        if (project && !isInvalidId && project.id !== projectId) {
            const search = searchParams.toString();
            navigate(`/projects/${project.id}${search ? `?${search}` : ""}`, { replace: true });
        }
    }, [project, projectId, isInvalidId, navigate, searchParams]);

    const mutationErrorMessage = mutation.isError
        ? mutation.error instanceof Error
            ? mutation.error.message
            : "Die Änderungen konnten nicht gespeichert werden."
        : undefined;

    // Übergeordnetes Projekt und Unterprojekte werden gezielt geladen — die
    // Alternative (die vollständige Projektliste holen und filtern) überträgt
    // die Geometrie jedes einzelnen Projekts im Bestand.
    // Drafts stay hidden here, as they were when this came out of the (already
    // draft-free) project list.
    const { data: superior } = useProject(project?.superior_project_id ?? Number.NaN);
    const superiorProject = superior && !superior.is_draft ? superior : null;

    const { data: subProjectsData } = useSubprojects(project?.id ?? Number.NaN);
    const subProjects = useMemo(
        () => (subProjectsData ?? []).filter((p) => typeof p.id === "number"),
        [subProjectsData],
    );

    // Löschen: zweistufige Bestätigung, weil der Vorgang nicht rückgängig zu machen ist
    // und angehängte Unterprojekte mitgelöscht werden (FK ON DELETE CASCADE).
    const handleDelete = () => {
        if (!project || project.id == null) return;

        const runDelete = () =>
            deleteMutation.mutate(project.id as number, {
                onSuccess: () => {
                    notifications.show({
                        color: "green",
                        title: "Projekt gelöscht",
                        message: `„${project.name}" wurde gelöscht.`,
                    });
                    navigate("/");
                },
                onError: (deleteError: unknown) => {
                    notifications.show({
                        color: "red",
                        title: "Löschen fehlgeschlagen",
                        message:
                            deleteError instanceof Error
                                ? deleteError.message
                                : "Das Projekt konnte nicht gelöscht werden.",
                    });
                },
            });

        openConfirmModal({
            title: "Projekt löschen",
            children: (
                <Stack gap="xs">
                    <Text size="sm">
                        Soll das Projekt „{project.name}" wirklich gelöscht werden?
                    </Text>
                    {subProjects.length > 0 && (
                        <Text size="sm" c="red" fw={500}>
                            Achtung: {subProjects.length}{" "}
                            {subProjects.length === 1 ? "Unterprojekt wird" : "Unterprojekte werden"}{" "}
                            mitgelöscht.
                        </Text>
                    )}
                    <Text size="sm" c="dimmed">
                        Texte, Planungsstand, Verknüpfungen und Versionshistorie des Projekts gehen
                        dabei verloren.
                    </Text>
                </Stack>
            ),
            labels: { confirm: "Löschen", cancel: "Abbrechen" },
            danger: true,
            // Zweite Rückfrage — erst danach wird tatsächlich gelöscht.
            onConfirm: () =>
                openConfirmModal({
                    title: "Wirklich endgültig löschen?",
                    children: (
                        <Text size="sm">
                            Letzte Nachfrage: „{project.name}" wird unwiderruflich gelöscht. Dieser
                            Schritt kann nicht rückgängig gemacht werden.
                        </Text>
                    ),
                    labels: { confirm: "Endgültig löschen", cancel: "Abbrechen" },
                    danger: true,
                    onConfirm: runDelete,
                }),
        });
    };

    // Projekte für die Detailkarte: Unterprojekte wenn vorhanden, sonst das Projekt selbst
    const mapProjects = useMemo((): MapViewProject[] => {
        if (subProjects.length > 0) {
            return subProjects
                .filter((p): p is typeof p & { id: number } => typeof p.id === "number")
                .map((p) => ({ ...p, id: p.id, groupColor: MAP_COLOR.default }));
        }
        if (project && typeof project.id === "number") {
            return [{ ...project, id: project.id, groupColor: MAP_COLOR.default }];
        }
        return [];
    }, [project, subProjects]);

    // Nur Gruppen mit mindestens einem aktiven Feature
    const activeFeatureGroups = useMemo(() => {
        if (!project) return [];
        return featureGroups
            .map((group) => ({
                groupLabel: group.groupLabel,
                activeFeatures: group.features.filter(({ key }) => Boolean(project[key])),
            }))
            .filter(({ activeFeatures }) => activeFeatures.length > 0);
    }, [project]);

    if (isInvalidId) {
        return (
            <Container size="md" py="xl">
                <Alert color="red" title="Ungültige Projekt-ID" variant="light">
                    Die angeforderte Projektkennung ist ungültig. Bitte überprüfe den Link.
                </Alert>
                <Button mt="md" component={Link} to="/projects">
                    Zur Projektübersicht
                </Button>
            </Container>
        );
    }

    if (isLoading) {
        return (
            <Container size="md" py="xl">
                <LoadingState rows={8} />
            </Container>
        );
    }

    if (isError) {
        const message = error instanceof Error ? error.message : "Das Projekt konnte nicht geladen werden.";
        return (
            <Container size="md" py="xl">
                <Stack gap="md">
                    <Alert color="red" title="Projekt konnte nicht geladen werden" variant="light">
                        {message}
                    </Alert>
                    <Group>
                        <Button variant="default" onClick={() => navigate(-1)}>
                            Zurück
                        </Button>
                        <Button component={Link} to="/projects">
                            Projektübersicht öffnen
                        </Button>
                    </Group>
                </Stack>
            </Container>
        );
    }

    if (!project) {
        return (
            <Container size="md" py="xl">
                <Stack gap="md">
                    <Alert color="yellow" title="Projekt nicht gefunden" variant="light">
                        Das gewünschte Projekt existiert nicht oder wurde entfernt.
                    </Alert>
                    <Button component={Link} to="/projects">
                        Zur Projektübersicht
                    </Button>
                </Stack>
            </Container>
        );
    }

    const visibleDetailRows = detailRows
        .map(({ id, label, getValue }) => ({
            label,
            // The raw id is meaningless to readers — show the parent's name once it is loaded.
            value:
                id === SUPERIOR_ROW_ID && superiorProject
                    ? superiorProject.name
                    : getValue(project),
        }))
        .filter(({ value }) => value !== null) as Array<{ label: string; value: string }>;

    const tocSections: RegisterSection[] = [
        { id: "details", label: "Projektdetails", ref: detailsRef, visible: true },
        {
            id: "costs",
            label: "Kosten",
            ref: costRef,
            visible: infraplan?.cost_forecast != null || gvfgAidMio(gvfgEntries ?? [], projectId) != null,
        },
        { id: "progress", label: "Planungsstand", ref: progressRef, visible: true },
        {
            id: "subprojects",
            label: `Unterprojekte (${subProjects.length})`,
            ref: subProjectsRef,
            visible: subProjects.length > 0,
            isCollapsible: true,
            isOpen: subProjectsOpen,
            onOpen: () => setSubProjectsOpen(true),
        },
        {
            id: "infraplan",
            label: "Infraplan",
            ref: infraplanRef,
            visible: (infraplan?.entries?.length ?? 0) > 0,
        },
        {
            id: "gvfg",
            label: "GVFG",
            ref: gvfgRef,
            visible: (gvfgEntries?.length ?? 0) > 0,
        },
        {
            id: "eba",
            label: "Planfeststellung (EBA)",
            ref: ebaRef,
            visible: (ebaProcedures?.length ?? 0) > 0,
        },
        {
            id: "bauportal",
            label: "DB-Bauportal",
            ref: bauportalRef,
            visible: bauportalLinkedEntries(bauportalEntries).length > 0,
        },
        {
            id: "finve",
            label: "FinVe",
            ref: finveRef,
            visible: true,
        },
        { id: "texts", label: "Texte", ref: textsRef, visible: true },
        {
            id: "justification",
            label: "Begründung",
            ref: justificationRef,
            visible: !!(project.justification?.trim()),
        },
        {
            id: "bvwp",
            label: "BVWP-Bewertung",
            ref: bvwpRef,
            visible: bvwpData != null,
        },
        {
            id: "vib",
            label: "Verkehrsinvestitionsberichte",
            ref: vibRef,
            visible: user !== null,
        },
        {
            id: "superior",
            label: "Übergeordnetes Projekt",
            ref: superiorRef,
            visible: !!superiorProject,
        },
        {
            id: "constituencies",
            label: "Wahlkreise und Abgeordnete",
            ref: constituenciesRef,
            visible: user !== null,
        },
        {
            id: "tasks",
            label: "Aufgaben",
            ref: tasksRef,
            visible: user !== null,
        },
        {
            id: "family-tree",
            label: "Stammbaum",
            ref: familyTreeRef,
            // Drafts and archived projects are outside the hierarchy (the section
            // renders nothing for them).
            visible: canEdit && !project.is_draft && !project.is_archived,
        },
        {
            id: "history",
            label: "Versionshistorie",
            ref: historyRef,
            visible: user !== null,
            isCollapsible: true,
            isOpen: historyOpen,
            onOpen: () => setHistoryOpen(true),
        },
    ];

    return (
        <Container size="lg" py={{ base: "md", sm: "xl" }} px={{ base: 0, sm: "md" }}>
            <div className="project-register-layout">
            <ProjectRegister
                sections={tocSections}
                onCreateTask={user !== null && canCreateTask ? () => setTaskDrawerOpen(true) : undefined}
            />
            <Stack gap="xl">
                <Group justify="space-between" align="flex-start" wrap="wrap" gap="sm">
                    <Stack gap={4} style={{ flex: "1 1 240px", minWidth: 0 }}>
                        <Group gap="sm" align="baseline">
                            <Title order={1}>{project.name}</Title>
                            {project.project_number && (
                                <Badge variant="outline">{project.project_number}</Badge>
                            )}
                        </Group>
                        <Text size="sm" c="dimmed">
                            Projekt-ID: {project.id ?? "–"}
                        </Text>
                    </Stack>
                    {isMobile ? (
                        // Five buttons do not fit next to a project title on a phone:
                        // "Bearbeiten" stays visible, the rest moves into a menu.
                        <Group gap="xs" wrap="nowrap">
                            {canEdit && <Button onClick={() => setEditOpened(true)}>Bearbeiten</Button>}
                            <Menu position="bottom-end" withinPortal>
                                <Menu.Target>
                                    <ActionIcon variant="default" size={42} aria-label="Weitere Aktionen">
                                        <EllipsisVertical size={16} />
                                    </ActionIcon>
                                </Menu.Target>
                                <Menu.Dropdown>
                                    <Menu.Item component={Link} to={backToMapLink}>Zur Karte</Menu.Item>
                                    <Menu.Item component={Link} to={backToListLink}>Zur Projektübersicht</Menu.Item>
                                    {canEdit && (
                                        <Menu.Item onClick={() => setGeometryModalOpen(true)}>
                                            Geometrie verwalten
                                        </Menu.Item>
                                    )}
                                    {canDelete && (
                                        <Menu.Item onClick={() => setArchiveOpened(true)}>
                                            {project.is_archived ? "Wiederherstellen" : "Archivieren"}
                                        </Menu.Item>
                                    )}
                                    {canDelete && (
                                        <Menu.Item color="red" onClick={handleDelete}>
                                            Löschen
                                        </Menu.Item>
                                    )}
                                </Menu.Dropdown>
                            </Menu>
                        </Group>
                    ) : (
                        <Group gap="sm">
                            <Button variant="default" component={Link} to={backToMapLink}>
                                Zur Karte
                            </Button>
                            <Button variant="default" component={Link} to={backToListLink}>
                                Zur Projektübersicht
                            </Button>
                            {canEdit && (
                                <>
                                    <Button variant="default" onClick={() => setGeometryModalOpen(true)}>
                                        Geometrie verwalten
                                    </Button>
                                    <Button onClick={() => setEditOpened(true)}>Bearbeiten</Button>
                                </>
                            )}
                            {canDelete && (
                                <Button variant="default" onClick={() => setArchiveOpened(true)}>
                                    {project.is_archived ? "Wiederherstellen" : "Archivieren"}
                                </Button>
                            )}
                            {canDelete && (
                                <Button
                                    variant="outline"
                                    color="red"
                                    onClick={handleDelete}
                                    loading={deleteMutation.isPending}
                                >
                                    Löschen
                                </Button>
                            )}
                        </Group>
                    )}
                </Group>

                <ArchiveBanner project={project} />
                {canDelete && (
                    <ArchiveProjectModal
                        project={project}
                        opened={archiveOpened}
                        onClose={() => setArchiveOpened(false)}
                    />
                )}

                {/* Zweispaltiges Layout: Details/Beschreibung links, Karte rechts */}
                <div ref={detailsRef}>
                {mapProjects.length > 0 ? (
                    <Grid gutter="md" align="stretch">
                        <Grid.Col span={{ base: 12, md: 4 }}>
                            <Stack gap="md" style={{ height: "100%" }}>
                                <Paper withBorder p="var(--card-pad)">
                                    <Stack gap="sm">
                                        <Title order={2}>Projektdetails</Title>
                                        {visibleDetailRows.length > 0 && (
                                            <Stack gap={18}>
                                                {visibleDetailRows.map(({ label, value }) => (
                                                    <DetailRow key={label} label={label} value={value} />
                                                ))}
                                            </Stack>
                                        )}
                                        <Text component="div" className="idt-eyebrow">Verkehrsarten</Text>
                                        <Group gap="xs">
                                            {trainCategoryLabels.map(({ key, label, color }) => {
                                                const isActive = Boolean(project[key]);
                                                return (
                                                    <SwatchTag key={String(key)} color={color} inactive={!isActive}>
                                                        {label}
                                                    </SwatchTag>
                                                );
                                            })}
                                        </Group>
                                        {activeFeatureGroups.length > 0 && (
                                            <>
                                                <Text component="div" className="idt-eyebrow">Merkmale</Text>
                                                <Stack gap="md">
                                                    {activeFeatureGroups.map(({ groupLabel, activeFeatures }) => (
                                                        <Stack key={groupLabel} gap={6}>
                                                            <Text component="div" size="sm" fw={600} c="var(--text-muted)">{groupLabel}</Text>
                                                            <Group gap="xs">
                                                                {activeFeatures.map(({ key, label }) => (
                                                                    <Badge key={String(key)} variant="outline">
                                                                        {label}
                                                                    </Badge>
                                                                ))}
                                                            </Group>
                                                        </Stack>
                                                    ))}
                                                </Stack>
                                            </>
                                        )}
                                    </Stack>
                                </Paper>
                                {project.description && project.description.trim() !== "" && (
                                    <Paper withBorder p="var(--card-pad)">
                                        <Stack gap="sm">
                                            <Title order={2}>Beschreibung</Title>
                                            <Text size="sm">{project.description}</Text>
                                        </Stack>
                                    </Paper>
                                )}
                            </Stack>
                        </Grid.Col>
                        <Grid.Col span={{ base: 12, md: 8 }}>
                            <Paper withBorder p="var(--card-pad)" style={{ height: "100%" }}>
                                <Stack gap="sm" style={{ height: "100%" }}>
                                    <Title order={2}>
                                        {subProjects.length > 0 ? "Karte – Unterprojekte" : "Karte"}
                                    </Title>
                                    <div style={{ flex: 1, minHeight: 0 }}>
                                        <MapView
                                            projects={mapProjects}
                                            height="var(--map-height-detail, 500px)"
                                            clickable={subProjects.length > 0}
                                            fitToProjects
                                        />
                                    </div>
                                </Stack>
                            </Paper>
                        </Grid.Col>
                    </Grid>
                ) : (
                    <>
                        <Paper withBorder p="var(--card-pad)">
                            <Stack gap="sm">
                                <Title order={2}>Projektdetails</Title>
                                {visibleDetailRows.length > 0 && (
                                    <Stack gap={18}>
                                        {visibleDetailRows.map(({ label, value }) => (
                                            <DetailRow key={label} label={label} value={value} />
                                        ))}
                                    </Stack>
                                )}
                                <Text component="div" className="idt-eyebrow">Verkehrsarten</Text>
                                <Group gap="xs">
                                    {trainCategoryLabels.map(({ key, label, color }) => {
                                        const isActive = Boolean(project[key]);
                                        return (
                                            <SwatchTag key={String(key)} color={color} inactive={!isActive}>
                                                {label}
                                            </SwatchTag>
                                        );
                                    })}
                                </Group>
                                {activeFeatureGroups.length > 0 && (
                                    <>
                                        <Text component="div" className="idt-eyebrow">Merkmale</Text>
                                        <Stack gap="md">
                                            {activeFeatureGroups.map(({ groupLabel, activeFeatures }) => (
                                                <Stack key={groupLabel} gap={6}>
                                                    <Text component="div" size="sm" fw={600} c="var(--text-muted)">{groupLabel}</Text>
                                                    <Group gap="xs">
                                                        {activeFeatures.map(({ key, label }) => (
                                                            <Badge key={String(key)} variant="outline">
                                                                {label}
                                                            </Badge>
                                                        ))}
                                                    </Group>
                                                </Stack>
                                            ))}
                                        </Stack>
                                    </>
                                )}
                            </Stack>
                        </Paper>
                        {project.description && project.description.trim() !== "" && (
                            <Paper withBorder p="var(--card-pad)">
                                <Stack gap="sm">
                                    <Title order={2}>Beschreibung</Title>
                                    <Text size="sm">{project.description}</Text>
                                </Stack>
                            </Paper>
                        )}
                    </>
                )}
                </div>

                {/* Kosten: Infraplan-Prognose neben den FinVe-Mitteln (bzw. der GVFG-Bundesförderung) */}
                <div ref={costRef}>
                    <ProjectCostBlock projectId={projectId} />
                </div>

                {/* Planungsstand */}
                <div ref={progressRef}>
                    <ProgressSection projectId={projectId} />
                </div>

                {/* Unterprojekte */}
                {subProjects.length > 0 && (
                    <div ref={subProjectsRef}>
                    <Paper withBorder p="var(--card-pad)">
                        <Stack gap="sm">
                            <Group className="idt-section-head" justify="space-between" align="center">
                                <Title order={2} className="idt-title-plain">Unterprojekte ({subProjects.length})</Title>
                                <Button
                                    size="xs"
                                    variant="subtle"
                                    color="gray"
                                    onClick={() => setSubProjectsOpen((o) => !o)}
                                >
                                    {subProjectsOpen ? "Ausblenden" : "Anzeigen"}
                                </Button>
                            </Group>
                            <Collapse in={subProjectsOpen}>
                                <Stack gap="sm">
                                    {subProjects.map((sub) => (
                                        <Paper key={sub.id} withBorder p="var(--card-pad)">
                                            <Stack gap="sm">
                                                <ProjectSummaryCard project={sub} />
                                                <Button
                                                    size="xs"
                                                    variant="light"
                                                    component={Link}
                                                    to={`/projects/${sub.id}`}
                                                >
                                                    Zum Projekt
                                                </Button>
                                            </Stack>
                                        </Paper>
                                    ))}
                                </Stack>
                            </Collapse>
                        </Stack>
                    </Paper>
                    </div>
                )}

                {/* Infraplan */}
                <div ref={infraplanRef}>
                    <InfraplanSection projectId={projectId} />
                </div>

                {/* GVFG-Bundesprogramm */}
                <div ref={gvfgRef}>
                    <GvfgSection projectId={projectId} />
                </div>

                {/* EBA-Verfahren (nur mit bestätigter Zuordnung) */}
                <div ref={ebaRef}>
                    <EbaSection projectId={projectId} />
                </div>

                {/* DB-Bauportal (nur mit bestätigtem Eintrag samt Link) */}
                <div ref={bauportalRef}>
                    <BauportalSection projectId={projectId} />
                </div>

                {/* FinVe */}
                <div ref={finveRef}>
                    <FinveSection projectId={projectId} />
                </div>

                {/* Texte */}
                <div ref={textsRef}>
                    <ProjectTextsSection projectId={projectId} canEdit={canEdit} />
                </div>

                {/* Begründung */}
                {project.justification && project.justification.trim() !== "" && (
                    <div ref={justificationRef}>
                    <Paper withBorder p="var(--card-pad)">
                        <Stack gap="sm">
                            <Title order={2}>Begründung</Title>
                            <Text size="sm">{project.justification}</Text>
                        </Stack>
                    </Paper>
                    </div>
                )}

                {/* BVWP-Bewertung */}
                <div ref={bvwpRef}>
                    <BvwpDataSection projectId={projectId} />
                </div>

                {/* Verkehrsinvestitionsberichte – nur für eingeloggte Nutzer */}
                {user !== null && (
                    <div ref={vibRef}>
                        <VibSection projectId={projectId} />
                    </div>
                )}

                {/* Übergeordnetes Projekt */}
                {superiorProject && (
                    <div ref={superiorRef}>
                    <Paper withBorder p="var(--card-pad)">
                        <Stack gap="sm">
                            <Title order={2}>Übergeordnetes Projekt</Title>
                            <Paper withBorder p="var(--card-pad)">
                                <Stack gap="sm">
                                    <ProjectSummaryCard project={superiorProject} />
                                    <Button
                                        size="xs"
                                        variant="light"
                                        component={Link}
                                        to={`/projects/${superiorProject.id}`}
                                    >
                                        Zum Projekt
                                    </Button>
                                </Stack>
                            </Paper>
                        </Stack>
                    </Paper>
                    </div>
                )}

                {/* Wahlkreise und Abgeordnete */}
                {user !== null && (
                    <div ref={constituenciesRef}>
                        <ProjectConstituencySection projectId={projectId} />
                    </div>
                )}

                {/* Aufgaben – nur für eingeloggte Nutzer sichtbar */}
                {user !== null && (
                    <div ref={tasksRef}>
                        <TasksSection projectId={projectId} />
                    </div>
                )}

                {/* Stammbaum – nur für Bearbeiter und höher */}
                {canEdit && (
                    <div ref={familyTreeRef}>
                        <ProjectFamilyTreeSection projectId={projectId} />
                    </div>
                )}

                {/* Versionshistorie – nur für eingeloggte Nutzer sichtbar */}
                {user !== null && (
                    <div ref={historyRef}>
                    <Paper withBorder p="var(--card-pad)">
                        <Stack gap="sm">
                            <Group className="idt-section-head" justify="space-between" align="center">
                                <Title order={2} className="idt-title-plain">Versionshistorie</Title>
                                <Button
                                    size="xs"
                                    variant="subtle"
                                    color="gray"
                                    onClick={() => setHistoryOpen((o) => !o)}
                                >
                                    {historyOpen ? "Ausblenden" : "Anzeigen"}
                                </Button>
                            </Group>
                            <Collapse in={historyOpen}>
                                <ProjectHistorySection projectId={projectId} canEdit={canEdit} />
                            </Collapse>
                        </Stack>
                    </Paper>
                    </div>
                )}

            </Stack>
            </div>

            {user !== null && (
                <TodoEditDrawer
                    opened={taskDrawerOpen}
                    onClose={() => setTaskDrawerOpen(false)}
                    todo={null}
                    defaultProjectId={projectId}
                    lockProject
                />
            )}

            <ProjectEdit
                project={project}
                opened={editOpened}
                onClose={() => setEditOpened(false)}
                onSubmit={(values) => mutation.mutate(values)}
                isSubmitting={mutation.isPending}
                errorMessage={mutationErrorMessage}
            />

            {geometryModalOpen && (
                <Suspense fallback={null}>
                    <GeometryManagementModal
                        project={project}
                        opened={geometryModalOpen}
                        onClose={() => setGeometryModalOpen(false)}
                        subProjectCount={subProjects.length}
                    />
                </Suspense>
            )}
        </Container>
    );
}

type DetailRowProps = {
    label: string;
    value: string;
};

function DetailRow({ label, value }: DetailRowProps) {
    // Read-only field pair after the prototype's `.feldzeile`: label 13.5/600 muted
    // above the value 16px body. Stacked at every width (the card is a narrow column).
    return (
        <Stack gap={4}>
            <Text component="div" size="sm" fw={600} c="var(--text-muted)">
                {label}
            </Text>
            <Text size="md" c="var(--text-body)">
                {value}
            </Text>
        </Stack>
    );
}
