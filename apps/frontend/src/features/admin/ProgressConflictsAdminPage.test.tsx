import { fireEvent, render, screen } from "@testing-library/react";
import { MantineProvider } from "@mantine/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { describe, it, expect, vi } from "vitest";

import ProgressConflictsAdminPage from "./ProgressConflictsAdminPage";

vi.mock("../../lib/auth", () => ({
    useAuth: () => ({ can: () => true }),
}));

const startRecompute = vi.fn();
const updateProgress = vi.fn();

vi.mock("../../shared/api/queries", async (importOriginal) => ({
    ...(await importOriginal<typeof import("../../shared/api/queries")>()),
    useStartProgressRecomputeAll: () => ({ mutate: startRecompute, isPending: false }),
    useUpdateProjectProgress: () => ({ mutate: updateProgress, isPending: false }),
    useProgressConflicts: () => ({
        isLoading: false,
        data: [
            {
                project_id: 7,
                project_name: "ABS Beispiel",
                project_number: "2-001",
                computed_phase: "BAU",
                conflict: {
                    observation_id: 2,
                    source_type: "VIB",
                    asserted_phase: "VORPLANUNG",
                    observed_date: "2025-12-31",
                    date_precision: "EXACT",
                    date_text: "31.12.2025",
                    trust: 0.6,
                    contradicted_ids: [1],
                    contradicted_phase: "BAU",
                    applied: false,
                },
                contradicted: [
                    {
                        observation_id: 1,
                        source_type: "FINVE",
                        track: "MAIN",
                        asserted_state: "BAU",
                        observed_date: "2015-01-01",
                        date_precision: "YEAR",
                        date_text: "2015",
                        effective_confidence: 0.7,
                        was_decisive: true,
                        trust: 0.7,
                        is_lower_bound: true,
                        in_conflict: true,
                    },
                ],
            },
            {
                project_id: 8,
                project_name: "ABS Übernommen",
                project_number: null,
                computed_phase: "VORPLANUNG",
                conflict: {
                    observation_id: 4,
                    source_type: "INFRAPLAN",
                    asserted_phase: "VORPLANUNG",
                    observed_date: "2026-10-06",
                    date_precision: "EXACT",
                    date_text: "06.10.2026",
                    trust: 0.85,
                    contradicted_ids: [3],
                    contradicted_phase: "BAU",
                    applied: true,
                },
                contradicted: [],
            },
        ],
    }),
}));

function renderPage() {
    render(
        <QueryClientProvider client={new QueryClient()}>
            <MantineProvider>
                <MemoryRouter>
                    <ProgressConflictsAdminPage />
                </MemoryRouter>
            </MantineProvider>
        </QueryClientProvider>,
    );
}

describe("ProgressConflictsAdminPage", () => {
    it("lists only held-back conflicts and counts the applied ones", () => {
        renderPage();
        expect(screen.getByRole("link", { name: "ABS Beispiel" })).toHaveAttribute("href", "/projects/7");
        expect(screen.queryByRole("link", { name: "ABS Übernommen" })).not.toBeInTheDocument();
        expect(screen.getByText(/1 Rückstufung wurde automatisch übernommen/)).toBeInTheDocument();
        expect(screen.getByText(/FinVe · 2015 \(/)).toHaveTextContent("Untergrenze");
    });

    it("decides a conflict by pinning the chosen phase", () => {
        renderPage();
        fireEvent.click(screen.getByRole("button", { name: "Neuere gilt: Vorplanung" }));
        expect(updateProgress.mock.calls[0][0]).toMatchObject({ manual_phase_override: "VORPLANUNG" });
        expect(updateProgress.mock.calls[0][0].manual_override_note).toMatch(/neuere Meldung \(VIB 31\.12\.2025\) gilt/);
        fireEvent.click(screen.getByRole("button", { name: "Ältere gilt: Bau" }));
        expect(updateProgress.mock.calls[1][0]).toMatchObject({ manual_phase_override: "BAU" });
    });

    it("starts the recompute of all projects", () => {
        renderPage();
        fireEvent.click(screen.getByRole("button", { name: "Alle Projekte neu berechnen" }));
        expect(startRecompute).toHaveBeenCalledTimes(1);
    });
});
