import { describe, expect, it } from "vitest";

import { eventText, germanDate } from "./eventText";

describe("eventText", () => {
    it("writes dates the German way", () => {
        expect(germanDate("2027-01-11")).toBe("11.01.2027");
        expect(germanDate(null)).toBe("–");
    });

    it("describes a moved deadline and a decision", () => {
        expect(eventText({ kind: "DEADLINE_CHANGED", old_value: "2027-01-11", new_value: "2027-01-25" })).toBe(
            "Einwendungsfrist: 11.01.2027 → 25.01.2027",
        );
        expect(eventText({ kind: "DECISION", old_value: null, new_value: "ABGELEHNT" })).toBe(
            "Entscheidung erkannt: Antrag abgelehnt",
        );
    });
});
