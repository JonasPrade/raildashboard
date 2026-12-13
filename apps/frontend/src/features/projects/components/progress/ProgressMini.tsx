import { Box, Group, Stack, Text, Tooltip } from "@mantine/core";

import { useProjectProgress } from "../../../../shared/api/queries";
import {
    LIFECYCLE_LABEL,
    MAIN_PHASE_LABEL,
    UNKNOWN_LABEL,
    mainPhaseIndex,
    phaseSpanLabel,
    type LifecycleStatus,
    type MainPhase,
    visiblePhases,
} from "./phaseMeta";
import { LANE_STATE_COLOR } from "../../../../shared/theme/semanticColors";

const ACTIVE: string = LANE_STATE_COLOR.active;
const DONE: string = LANE_STATE_COLOR.done;
const IDLE: string = LANE_STATE_COLOR.idle;

/**
 * Kompakte Leistungsphasen-Darstellung für die Kurzansicht eines Projekts
 * (Karten-Popup, Unter-/Übergeordnet-Abschnitte). Zeigt eine schlanke
 * Segment-Leiste über die Hauptphasen (ohne die von der Projektgruppe
 * ausgeblendeten) plus eine Beschriftung des
 * aktuellen Stands. Spiegelt die Logik des großen ``PhaseStepper`` wider,
 * ohne Meilensteine/Parallelspuren.
 */
export default function ProgressMini({ projectId }: { projectId: number }) {
    const { data: progress } = useProjectProgress(projectId);
    if (!progress) return null;

    const lifecycle = progress.lifecycle_status as LifecycleStatus;
    const dimmed = lifecycle !== "AKTIV";
    const effectivePhase = progress.effective_phase as MainPhase;
    const isUnknownLeaf = !progress.is_superior && !progress.is_known;
    const isSpan = Boolean(progress.is_superior && progress.span_min_phase && progress.span_max_phase);
    const spanMin = isSpan ? (progress.span_min_phase as MainPhase) : null;
    const spanMax = isSpan ? (progress.span_max_phase as MainPhase) : null;
    // Superior with unknown children → cannot claim earlier phases are completed.
    const noCompleted = progress.is_superior && progress.children.some((c) => c.is_known === false);

    const currentIdx = mainPhaseIndex(effectivePhase);
    let minIdx = currentIdx;
    let maxIdx = currentIdx;
    if (isUnknownLeaf) {
        minIdx = -1;
        maxIdx = -1;
    } else if (isSpan) {
        minIdx = mainPhaseIndex(spanMin as MainPhase);
        maxIdx = mainPhaseIndex(spanMax as MainPhase);
    }

    let caption: string;
    if (progress.is_superior) {
        if (isSpan) {
            caption = `Unterprojekte: ${phaseSpanLabel(spanMin as MainPhase, spanMax as MainPhase)}`;
        } else if (progress.is_overridden) {
            caption = MAIN_PHASE_LABEL[effectivePhase];
        } else {
            caption = UNKNOWN_LABEL;
        }
    } else if (isUnknownLeaf) {
        caption = UNKNOWN_LABEL;
    } else {
        caption = MAIN_PHASE_LABEL[effectivePhase];
    }

    return (
        <Stack gap={4}>
            <Group gap={3} wrap="nowrap" style={{ opacity: dimmed ? 0.45 : 1 }}>
                {visiblePhases(progress.hidden_phases).map((phase) => {
                    const idx = mainPhaseIndex(phase);
                    const inSpan = !isUnknownLeaf && idx >= minIdx && idx <= maxIdx;
                    const isDone = !isUnknownLeaf && !noCompleted && idx < minIdx;
                    // "In Betrieb" is the terminal phase — reaching it means the
                    // project is effectively complete, so it takes the done ink
                    // (status, never green) rather than the in-progress violet.
                    let color = IDLE;
                    if (inSpan) color = phase === "IN_BETRIEB" ? DONE : ACTIVE;
                    else if (isDone) color = DONE;
                    return (
                        <Tooltip
                            key={phase}
                            label={MAIN_PHASE_LABEL[phase]}
                            withArrow
                            events={{ hover: true, focus: true, touch: true }}
                        >
                            <Box
                                style={{
                                    flex: 1,
                                    height: 6,
                                    minWidth: 12,
                                    borderRadius: 0,
                                    backgroundColor: color,
                                    cursor: "default",
                                }}
                            />
                        </Tooltip>
                    );
                })}
            </Group>
            <Group gap={6} wrap="nowrap" align="baseline">
                <Text component="div" className="idt-eyebrow" style={{ flexShrink: 0 }}>
                    Planungsstand
                </Text>
                <Text size="xs" c={dimmed ? "dimmed" : undefined} style={{ lineHeight: 1.2 }}>
                    {caption}
                    {progress.is_superior && progress.unknown_subprojects > 0 ? ` · ? ${progress.unknown_subprojects}` : ""}
                    {dimmed ? ` · ${LIFECYCLE_LABEL[lifecycle]}` : ""}
                </Text>
            </Group>
        </Stack>
    );
}
