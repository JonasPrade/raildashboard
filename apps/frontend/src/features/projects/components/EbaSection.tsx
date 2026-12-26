import { Anchor, Group, Paper, Stack, Text, Title } from "@mantine/core";
import { useProjectEba, type ProjectEbaProcedure } from "../../../shared/api/queries";
import { germanDate, outcomeLabel } from "../../eba/eventText";

// Approval procedures of the Eisenbahn-Bundesamt on the project page
// (docs/features/feature-eba-verfahren.md). Only confirmed assignments; without
// one there is no card.

function details(p: ProjectEbaProcedure): string {
    const open = p.status_raw === "Öffentlichkeitsbeteiligung möglich" && p.objection_deadline;
    return [
        p.outcome ? outcomeLabel(p.outcome) : p.status_raw,
        open ? `Einwendungen bis ${germanDate(p.objection_deadline)}` : null,
        p.is_plan_change ? "Planänderung" : null,
        p.is_partial ? "betrifft einen Teil des Projekts" : null,
        p.subprojects.length ? `Teilprojekt: ${p.subprojects.join(", ")}` : null,
        p.published_date ? `veröffentlicht ${germanDate(p.published_date)}` : null,
    ]
        .filter(Boolean)
        .join(" · ");
}

export default function EbaSection({ projectId }: { projectId: number }) {
    const { data } = useProjectEba(projectId);
    if (!data?.length) return null;

    return (
        <Paper withBorder p="var(--card-pad)">
            <Stack gap="md">
                <Group justify="space-between">
                    <Title order={2} className="idt-title-plain">Planfeststellung (EBA)</Title>
                    <Text size="xs" c="dimmed">Quelle: beteiligung.bund.de</Text>
                </Group>
                {data.map((p) => (
                    <Stack key={p.vorhaben_id} gap={2}>
                        <Anchor
                            href={p.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            fw={600}
                            style={{ overflowWrap: "anywhere" }}
                        >
                            {p.title}
                        </Anchor>
                        <Text size="sm" c="dimmed">{details(p)}</Text>
                    </Stack>
                ))}
            </Stack>
        </Paper>
    );
}
