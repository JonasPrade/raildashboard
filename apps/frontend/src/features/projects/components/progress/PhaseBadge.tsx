import type { ReactNode } from "react";
import { Badge, Group, Tooltip } from "@mantine/core";

import { SwatchTag } from "../../../../shared/ui/SwatchTag";
import {
    LIFECYCLE_LABEL,
    MAIN_PHASE_COLOR,
    MAIN_PHASE_LABEL,
    MAIN_PHASES,
    UNKNOWN_LABEL,
    UNKNOWN_PHASE_COLOR,
    phaseSpanLabel,
    unknownSubprojectsLabel,
    type LifecycleStatus,
    type MainPhase,
} from "./phaseMeta";

type Props = {
    /** Headline phase; null/unknown values render the "Unbekannt" badge. */
    phase: string | null | undefined;
    /** Lower end of a superior's span; below `phase` renders „Vorplanung – Bau“. */
    phaseMin?: string | null;
    /** Superior only: leaf subprojects without a known state, shown as „? n“. */
    unknownSubprojects?: number | null;
    lifecycle?: string | null;
};

const isMainPhase = (value: string | null | undefined): value is MainPhase =>
    typeof value === "string" && (MAIN_PHASES as string[]).includes(value);

/**
 * Phase tag (Stufe 3): outline badge with a square in the phase colour and the
 * phase name. Unknown values get the "Unbekannt" colour; `children` replaces the
 * label (e.g. "3× Bau" in a distribution).
 */
export function PhaseTag({
    phase,
    children,
    size = "sm",
    dimmed = false,
}: {
    phase: string | null | undefined;
    children?: ReactNode;
    size?: "xs" | "sm" | "md";
    dimmed?: boolean;
}) {
    const known = isMainPhase(phase);
    const label = known ? MAIN_PHASE_LABEL[phase] : phase || UNKNOWN_LABEL;
    return (
        <SwatchTag
            size={size}
            color={known ? MAIN_PHASE_COLOR[phase] : UNKNOWN_PHASE_COLOR}
            muted={dimmed}
        >
            {children ?? label}
        </SwatchTag>
    );
}

/**
 * Compact planning-phase badge for overview cards. Same tag as the
 * SubprojectsTable; a superior shows the span over its subprojects (one phase
 * when all agree) and „? n“ for subprojects without a known state; a
 * paused/aborted project gets a second grey lifecycle badge (the lifecycle
 * never changes the phase itself).
 */
export default function PhaseBadge({ phase, phaseMin, unknownSubprojects, lifecycle }: Props) {
    const paused = lifecycle === "PAUSIERT" || lifecycle === "ABGEBROCHEN";
    const lower = isMainPhase(phase) && isMainPhase(phaseMin) ? phaseMin : null;
    return (
        <Group gap={4} wrap="wrap">
            {isMainPhase(phase) ? (
                <PhaseTag phase={phase} dimmed={paused}>
                    {lower ? phaseSpanLabel(lower, phase) : undefined}
                </PhaseTag>
            ) : (
                <PhaseTag phase={null}>{UNKNOWN_LABEL}</PhaseTag>
            )}
            {!!unknownSubprojects && unknownSubprojects > 0 && (
                <Tooltip label={unknownSubprojectsLabel(unknownSubprojects)} withArrow>
                    <Badge size="sm" variant="outline" color="gray" aria-label={unknownSubprojectsLabel(unknownSubprojects)}>
                        ? {unknownSubprojects}
                    </Badge>
                </Tooltip>
            )}
            {paused && (
                <Badge size="sm" variant="outline" color="gray">
                    {LIFECYCLE_LABEL[lifecycle as LifecycleStatus]}
                </Badge>
            )}
        </Group>
    );
}
