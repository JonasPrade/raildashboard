// Drives the self-contained MCP App "Geometrie-Prüfung" (a single HTML file served by the
// backend) through a fake host: the test replaces window.parent and delivers JSON-RPC
// messages via MessageEvent, exactly as the MCP Apps host bridge would.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import fs from "node:fs";
import path from "node:path";

const APPS_DIR = process.env.MCP_APPS_DIR ?? path.resolve(__dirname, "../../../backend/dashboard_backend/mcp/apps");
const HTML = fs.readFileSync(path.join(APPS_DIR, "geometry_review.html"), "utf8");
const TOKENS = fs.readFileSync(path.resolve(__dirname, "../shared/theme/tokens.css"), "utf8");

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Json = any;
type Msg = { jsonrpc: "2.0"; id?: number; method?: string; params?: Json; result?: Json; error?: Json };
type ToolResult = { isError?: boolean; content?: { type: string; text: string }[]; structuredContent?: Json };

let sent: Msg[] = [];
let toolHandlers: Record<string, (args: Json) => ToolResult | Promise<ToolResult>> = {};
let fakeParent: { postMessage: (m: Msg) => void };
let messageListeners: EventListener[] = [];
const origAdd = window.addEventListener.bind(window);

function deliver(data: unknown, source: unknown = fakeParent) {
    const ev = new MessageEvent("message", { data });
    // jsdom only accepts Window/MessagePort in the init dict, so set source afterwards.
    Object.defineProperty(ev, "source", { value: source });
    window.dispatchEvent(ev);
}

function reply(id: number, result: unknown) {
    setTimeout(() => deliver({ jsonrpc: "2.0", id, result }), 0);
}

function installFakeHost() {
    sent = [];
    fakeParent = {
        postMessage(m: Msg) {
            sent.push(m);
            if (m.id === undefined || !m.method) return;
            if (m.method === "ui/initialize") {
                reply(m.id, { protocolVersion: "2026-01-26", hostContext: { theme: "light" } });
            } else if (m.method === "tools/call") {
                const handler = toolHandlers[m.params.name];
                if (!handler) return;
                void Promise.resolve(handler(m.params.arguments)).then((r) => reply(m.id as number, r));
            }
        },
    };
    Object.defineProperty(window, "parent", { value: fakeParent, configurable: true });
}

function loadApp() {
    const script = /<script>([\s\S]*?)<\/script>/.exec(HTML)![1];
    const markup = HTML.replace(/<script>[\s\S]*?<\/script>/, "");
    const doc = new DOMParser().parseFromString(markup, "text/html");
    const style = document.createElement("style");
    style.textContent = doc.querySelector("style")!.textContent;
    document.head.replaceChildren(style);
    document.body.innerHTML = doc.body.innerHTML;
    document.documentElement.removeAttribute("data-theme");
    // Run the inline script; remember its message listener so we can remove it afterwards.
    vi.spyOn(window, "addEventListener").mockImplementation((type, fn, opts) => {
        if (type === "message") messageListeners.push(fn as EventListener);
        origAdd(type, fn as EventListener, opts);
    });
    new Function(script)();
    vi.mocked(window.addEventListener).mockRestore();
}

const text = () => document.body.textContent ?? "";
const calls = (name: string) => sent.filter((m) => m.method === "tools/call" && m.params.name === name);
const button = (label: string) =>
    Array.from(document.querySelectorAll("button")).find((b) => b.textContent === label) as HTMLButtonElement;

async function boot() {
    loadApp();
    await vi.waitFor(() => expect(sent.some((m) => m.method === "ui/notifications/initialized")).toBe(true));
}

function toolResult(structuredContent: Json) {
    deliver({ jsonrpc: "2.0", method: "ui/notifications/tool-result", params: { content: [{ type: "text", text: "x" }], structuredContent } });
}

const line = (coords: number[][], origin = "routing_existing", index = 0) => ({
    type: "Feature",
    geometry: { type: "LineString", coordinates: coords },
    properties: { index, origin, length_km: 1.5 },
});

function projectPayload(over: Record<string, Json> = {}) {
    return {
        view: "project",
        can_edit: true,
        project: {
            id: 1, name: "ABS Köln – Dortmund", editable: true, aggregated_from_subprojects: false,
            stored_length_km: 55.6, length_km: 55.59,
            line_km_by_origin: { routing_existing: 50.1, manual: 5.5 }, line_km_by_class: { rail: 55.6 },
        },
        findings: [
            { check: "gaps", message: "Zwei Teile", components: 2, largest_gaps: [{ distance_km: 1.2, from: [8.0, 50.0], to: [8.01, 50.01] }] },
            { check: "length_mismatch", message: "Längen weichen ab", stored_length_km: 1, computed_length_km: 2 },
        ],
        unresolved_places: ["Nirgendwo"],
        geojson: { type: "FeatureCollection", features: [line([[8.0, 50.0], [8.0, 50.5]])] },
        bbox: [8.0, 50.0, 8.01, 50.5],
        simplified: false, vertices: 2, vertices_original: 2,
        ...over,
    };
}

function proposalPayload(over: Record<string, Json> = {}) {
    return {
        ...projectPayload({ view: "proposal" }),
        proposal: {
            proposal_id: "a".repeat(32), project_id: 1, kind: "route",
            expires_at: "2099-12-06T12:15:00Z", length_before_km: 55.59, length_after_km: 61.2,
            deviation: { share_within_100m: 0.4, max_km: 2.1 }, warnings: ["Achtung Umweg"],
            geojson: { type: "FeatureCollection", features: [line([[8.0, 50.0], [8.1, 50.6]], "routing_proposed")] },
            simplified: false, vertices: 2, vertices_original: 2,
        },
        ...over,
    };
}

beforeEach(() => {
    toolHandlers = {};
    installFakeHost();
});

afterEach(() => {
    messageListeners.forEach((fn) => window.removeEventListener("message", fn));
    messageListeners = [];
    document.body.innerHTML = "";
    vi.restoreAllMocks();
});

describe("geometry review app: host bridge", () => {
    it("sends ui/initialize, then ui/notifications/initialized, and applies the theme", async () => {
        loadApp();
        await vi.waitFor(() => expect(sent.length).toBeGreaterThanOrEqual(2));
        expect(sent[0]).toMatchObject({
            jsonrpc: "2.0", method: "ui/initialize",
            params: {
                protocolVersion: "2026-01-26",
                appInfo: { name: "raildashboard-geometry-review", version: "1" },
                appCapabilities: { availableDisplayModes: ["inline", "fullscreen"] },
            },
        });
        expect(typeof sent[0].id).toBe("number");
        expect(sent[1]).toMatchObject({ method: "ui/notifications/initialized" });
        expect(sent[1].id).toBeUndefined();
        expect(document.documentElement.getAttribute("data-theme")).toBe("light");
        deliver({ jsonrpc: "2.0", method: "ui/notifications/host-context-changed", params: { theme: "dark" } });
        expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
    });

    it("answers ui/resource-teardown with an empty result", async () => {
        await boot();
        deliver({ jsonrpc: "2.0", id: 77, method: "ui/resource-teardown", params: {} });
        expect(sent.find((m) => m.id === 77)).toMatchObject({ result: {} });
    });

    it("ignores messages from a foreign source and non JSON-RPC data", async () => {
        await boot();
        const payload = projectPayload({ project: { ...projectPayload().project, name: "Fremdprojekt" } });
        deliver({ jsonrpc: "2.0", method: "ui/notifications/tool-result", params: { structuredContent: payload } }, {});
        deliver("not an object");
        deliver({ method: "ui/notifications/tool-result", params: { structuredContent: payload } });
        expect(text()).not.toContain("Fremdprojekt");
        toolResult(payload);
        expect(text()).toContain("Fremdprojekt");
    });

    it("shows the text of an error tool result", async () => {
        await boot();
        deliver({ jsonrpc: "2.0", method: "ui/notifications/tool-result", params: { isError: true, content: [{ type: "text", text: "Kein Zugriff" }] } });
        expect(document.querySelector('[role="alert"]')?.textContent).toBe("Kein Zugriff");
    });
});

describe("geometry review app: project view", () => {
    it("shows 'Keine Geometrie' for an empty geometry", async () => {
        await boot();
        toolResult(projectPayload({
            geojson: { type: "FeatureCollection", features: [] }, bbox: null, findings: [{ check: "no_geometry", message: "Keine Geometrie." }],
        }));
        expect(text()).toContain("Keine Geometrie vorhanden");
        expect(document.querySelector("svg")).toBeNull();
    });

    it("draws lines, points and gap connectors; a finding click highlights the connector", async () => {
        await boot();
        toolResult(projectPayload({
            geojson: {
                type: "FeatureCollection",
                features: [
                    { type: "Feature", geometry: { type: "MultiLineString", coordinates: [[[8, 50], [8, 50.1]], [[8.2, 50.2], [8.3, 50.3]]] }, properties: { origin: "manual" } },
                    line([[9, 51], [9.1, 51.1]], "upload", 1),
                    { type: "Feature", geometry: { type: "Point", coordinates: [8.5, 50.5] }, properties: { index: 2, name: "Alt" } },
                ],
            },
        }));
        const svg = document.querySelector("svg")!;
        expect(svg.getAttribute("role")).toBe("img");
        expect(svg.getAttribute("aria-label")).toContain("3 Linien, 1 Punkte, 1 Lücken");
        expect(svg.querySelectorAll("path.geo-line")).toHaveLength(3);
        expect(svg.querySelectorAll("circle.geo-point")).toHaveLength(1);
        expect(svg.querySelectorAll("g.gapg line.gap")).toHaveLength(1);
        expect(document.querySelectorAll("ul.findings > li")).toHaveLength(2);
        const gapBtn = document.querySelector("ul.findings button") as HTMLButtonElement;
        gapBtn.click();
        expect(gapBtn.getAttribute("aria-pressed")).toBe("true");
        expect(svg.querySelector("g.gapg")!.getAttribute("class")).toContain("sel");
    });

    it("renders a single point", async () => {
        await boot();
        toolResult(projectPayload({
            findings: [],
            geojson: { type: "FeatureCollection", features: [{ type: "Feature", geometry: { type: "Point", coordinates: [8, 50] }, properties: {} }] },
        }));
        const c = document.querySelector("circle.geo-point")!;
        expect(Number(c.getAttribute("cx"))).toBeCloseTo(300, 0);
        expect(text()).toContain("Keine Befunde");
    });

    it("notes that aggregated projects are not editable", async () => {
        await boot();
        toolResult(projectPayload({ project: { ...projectPayload().project, editable: false, aggregated_from_subprojects: true } }));
        expect(text()).toContain("Teilprojekten");
    });

    it("renders data as text, never as HTML", async () => {
        await boot();
        const evil = "<img src=x onerror=alert(1)>";
        toolResult(projectPayload({
            project: { ...projectPayload().project, name: evil },
            findings: [{ check: "no_line", message: evil }],
            unresolved_places: [evil],
        }));
        expect(text()).toContain(evil);
        expect(document.querySelector("img")).toBeNull();
    });
});

describe("geometry review app: group view", () => {
    const group = {
        view: "group", can_edit: false, project_group: { id: 3, short_name: "VDE 8", name: "Verkehrsprojekte" },
        checked: 2, counts: { gaps: 1 },
        projects: [{ id: 1, name: "Projekt Eins", findings_count: 1, checks: ["gaps"] }, { id: 2, name: "Projekt Zwei", findings_count: 0, checks: [] }],
        truncated: false,
    };

    it("lists projects and opens one on a row click, with a way back", async () => {
        toolHandlers.geometry_review_get = () => ({ structuredContent: projectPayload() });
        await boot();
        toolResult(group);
        expect(document.querySelectorAll("tbody tr")).toHaveLength(2);
        expect(text()).toContain("Lücken");
        (document.querySelector("tbody tr") as HTMLElement).click();
        await vi.waitFor(() => expect(text()).toContain("ABS Köln – Dortmund"));
        expect(calls("geometry_review_get")).toHaveLength(1);
        expect(calls("geometry_review_get")[0].params.arguments).toEqual({ project_id: 1 });
        button("← Zur Gruppe").click();
        expect(document.querySelectorAll("tbody tr")).toHaveLength(2);
    });
});

describe("geometry review app: proposal view", () => {
    const review = projectPayload({ project: { ...projectPayload().project, stored_length_km: 55.6 } });

    it("shows lengths, deviation, warnings and both geometries", async () => {
        await boot();
        toolResult(proposalPayload());
        expect(text()).toContain("55,59 km → 61,20 km");
        expect(text()).toContain("max_km: 2,10");
        expect(text()).toContain("Achtung Umweg");
        expect(document.querySelectorAll("path.geo-line.ghost")).toHaveLength(1);
        expect(document.querySelectorAll("path.geo-line.prop")).toHaveLength(1);
    });

    it("disables the buttons without edit permission", async () => {
        await boot();
        toolResult(proposalPayload({ can_edit: false }));
        expect(button("Übernehmen").disabled).toBe(true);
        expect(button("Verwerfen").disabled).toBe(true);
    });

    it("applies once (double click), renders the review and offers 'Länge übernehmen'", async () => {
        let release!: () => void;
        const gate = new Promise<void>((r) => { release = r; });
        toolHandlers.geometry_apply = async () => {
            await gate;
            return { structuredContent: { applied: true, project_id: 1, length_km: 61.2, stored_length_km: 55.6, length_differs: true, hint: "Rücknahme über das Änderungsprotokoll.", review } };
        };
        toolHandlers.compute_project_length = () => ({ structuredContent: { computed_length_km: 61.2, stored_length_km: 55.6, applied: true } });
        await boot();
        toolResult(proposalPayload());
        const apply = button("Übernehmen");
        apply.click();
        apply.click();
        button("Übernehmen")?.click();
        release();
        await vi.waitFor(() => expect(text()).toContain("Geometrie übernommen."));
        expect(calls("geometry_apply")).toHaveLength(1);
        expect(calls("geometry_apply")[0].params.arguments).toEqual({ proposal_id: "a".repeat(32) });
        expect(text()).toContain("Rücknahme über das Änderungsprotokoll.");
        expect(document.querySelector(".bar")).toBeNull();
        expect(sent.some((m) => m.method === "ui/update-model-context")).toBe(true);
        button("Länge übernehmen").click();
        await vi.waitFor(() => expect(text()).toContain("Länge übernommen: 61,20 km"));
        expect(calls("compute_project_length")[0].params.arguments).toEqual({ project_id: 1, apply: true });
    });

    it("shows a conflict as alert and disables Übernehmen", async () => {
        toolHandlers.geometry_apply = () => ({ isError: true, content: [{ type: "text", text: "Die Geometrie wurde inzwischen geändert." }] });
        await boot();
        toolResult(proposalPayload());
        button("Übernehmen").click();
        await vi.waitFor(() => expect(document.querySelector('[role="alert"]')?.textContent).toBe("Die Geometrie wurde inzwischen geändert."));
        expect(button("Übernehmen").disabled).toBe(true);
    });

    it("discards the proposal and shows the plain project view", async () => {
        toolHandlers.geometry_discard = () => ({ structuredContent: { discarded: true, proposal_id: "a".repeat(32) } });
        await boot();
        toolResult(proposalPayload());
        button("Verwerfen").click();
        await vi.waitFor(() => expect(text()).toContain("Vorschlag verworfen."));
        expect(calls("geometry_discard")[0].params.arguments).toEqual({ proposal_id: "a".repeat(32) });
        expect(document.querySelector(".bar")).toBeNull();
        expect(document.querySelectorAll("path.geo-line.prop")).toHaveLength(0);
    });
});

describe("geometry review app: colour tokens", () => {
    const block = (src: string, header: RegExp) => {
        const m = header.exec(src);
        expect(m, `rule ${header} not found`).not.toBeNull();
        const start = m!.index + m![0].length;
        return src.slice(start, src.indexOf("}", start));
    };
    const decls = (body: string) =>
        Array.from(body.matchAll(/(--[\w-]+):\s*([^;]+);/g)).map((x) => [x[1], x[2].trim()] as const);

    const region = HTML.slice(HTML.indexOf("IDT TOKENS BEGIN"), HTML.indexOf("IDT TOKENS END"));

    it.each([
        ["light", /:root, \[data-theme="light"\] \{/],
        ["dark", /\[data-theme="dark"\] \{/],
    ])("%s values equal tokens.css", (_name, header) => {
        const mine = decls(block(region, header));
        const theirs = new Map(decls(block(TOKENS, header)));
        expect(mine.length).toBeGreaterThan(5);
        for (const [name, value] of mine) {
            expect(value, `${name} must be a hex colour`).toMatch(/^#[0-9a-f]{6}$/i);
            expect(theirs.get(name), `${name} missing in tokens.css`).toBe(value);
        }
    });
});
