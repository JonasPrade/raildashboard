import { MutationObserver } from "@tanstack/react-query";
import { afterEach, describe, expect, it } from "vitest";

import { queryKeys } from "../shared/api/queries";
import { queryClient } from "./query";

const isStale = (key: readonly unknown[]) => queryClient.getQueryState(key)?.isInvalidated ?? false;

describe("queryClient", () => {
    afterEach(() => queryClient.clear());

    it("marks project views stale after any successful write, but not edit drafts", async () => {
        const stale = [
            queryKeys.projectGroupGeometries(1, true),
            queryKeys.progressFor(7),
            queryKeys.project(7),
            queryKeys.projectDrafts,
            queryKeys.projectFinves(7),
        ];
        const fresh = [queryKeys.vibParseResult("t1"), queryKeys.users];
        for (const key of [...stale, ...fresh]) queryClient.setQueryData(key, {});

        await new MutationObserver(queryClient, { mutationFn: async () => null }).mutate();

        for (const key of stale) expect(isStale(key), JSON.stringify(key)).toBe(true);
        for (const key of fresh) expect(isStale(key), JSON.stringify(key)).toBe(false);
    });

    it("keeps everything fresh when a write fails", async () => {
        queryClient.setQueryData(queryKeys.project(7), {});

        const failing = new MutationObserver(queryClient, {
            mutationFn: async () => {
                throw new Error("nope");
            },
        });
        await expect(failing.mutate()).rejects.toThrow("nope");

        expect(isStale(queryKeys.project(7))).toBe(false);
    });
});
