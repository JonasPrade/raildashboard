import { describe, expect, it } from "vitest";

import type { BauportalEntry } from "../../shared/api/queries";
import { effectiveProjectId, groupOf } from "./groups";

const entry = (over: Partial<BauportalEntry>) =>
    ({ id: 1, confirmed: false, no_project: false, project_id: null, ...over }) as BauportalEntry;

describe("Bauportal work queues", () => {
    it.each([
        [{ match_kind: "sicher", suggested_project_id: 4 }, "ready", 4],
        [{ project_id: 7 }, "ready", 7],
        [{ match_kind: "pruefen" }, "check", null],
        [{ match_kind: "keins" }, "none", null],
        [{ no_project: true, match_kind: "keins" }, "done", null],
        [{ confirmed: true, project_id: 7 }, "done", 7],
    ] as const)("sorts %o into %s", (over, group, projectId) => {
        expect(groupOf(entry(over))).toBe(group);
        expect(effectiveProjectId(entry(over))).toBe(projectId);
    });
});
