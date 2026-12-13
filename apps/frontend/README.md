# Railway Dashboard Frontend

This project implements the React frontend for the railway dashboard. It is built with [Vite](https://vitejs.dev/), [TypeScript](https://www.typescriptlang.org/), and [Mantine](https://mantine.dev/) to provide a modular interface for visualising rail infrastructure projects.

> **Language note:** The codebase and developer-facing documentation are written in English, but the website UI content should be presented in German.

## Quick start

```bash
npm install
npm run dev
```

* `npm run dev` starts the development environment (Vite dev server).
* `npm run build` runs the TypeScript check (`tsc`) and creates the production build.
* `npm run preview` starts a local server to inspect the build output.

> **Note:** The scripts `npm run gen:api` and `npm run gen:zod` generate client code from an OpenAPI schema. They require a backend endpoint to be available at `http://127.0.0.1:8000/openapi.json`.

## Project structure
## Configuration

The frontend talks to a backend at `http://localhost:8000` by default. Use `VITE_API_BASE_URL` (for example in a `.env` file at the project root) to override the API base URL.

The map view expects a raster tile URL provided via `REACT_APP_TILE_LAYER_URL`. The Vite configuration accepts both `VITE_` and `REACT_APP_` prefixes, so either environment prefix can be used if you decide to migrate to `VITE_TILE_LAYER_URL` later. The map renders project routes from each project's `geojson_representation` payload, supports a click popover to navigate to `/projects/:projectId`, and syncs selected project groups via the `group` query parameter. An optional `REACT_APP_TILE_LAYER_URL_DARK` is used instead in the dark colour scheme (the basemap tiles are swapped in place; without it the light tiles stay).

## Projektstruktur

```
├── public/                # Static assets (favicon set, web manifest, brand images)
├── src/
│   ├── components/        # Reusable UI building blocks (e.g. header)
│   ├── features/          # Domain-specific feature modules (map, projects, documentation …)
│   ├── lib/               # Utilities and infrastructure
│   ├── shared/            # Modules shared across features
│   │   ├── api/           # Generated types + react-query hooks (queries.ts)
│   │   ├── hooks/         # Cross-feature hooks (useBreakpoint: useIsMobile/useIsCompact)
│   │   ├── theme/         # IDT design: tokens.css (DS), mantine-bridge.css, theme.ts, components.css, layout.css, semanticColors.ts, fonts/
│   │   └── ui/            # Cross-feature UI building blocks (ResponsiveTable, EmptyState/LoadingState/ErrorState, SaveStatus, Stat/StatBand, SwatchTag)
│   └── router.tsx         # Route definitions
├── README.md              # This document
├── AGENT.md               # Contribution guidelines
└── package.json           # npm scripts and dependencies
```

## Key dependencies

| Package | Purpose |
|---|---|
| `@mantine/core` | UI component library (layout, forms, modals, …) |
| `@mantine/charts` + `recharts` | Chart components (`DonutChart`, `LineChart`) used for FinVe budget visualisation. **Important:** `@mantine/charts/styles.css` must be imported in `main.tsx` — without it, `DonutChart` collapses to zero height and is invisible (its dimensions are set entirely via CSS classes, unlike `LineChart` which uses an explicit `h` prop). |
| `@tanstack/react-query` | Server-state management; all API calls go through `shared/api/queries.ts` |
| `react-router-dom` | Client-side routing |
| `maplibre-gl` | Map rendering for the map view and the geometry editor preview |
| `terra-draw` + `terra-draw-maplibre-gl-adapter` | Interactive hand-drawing of lines/points in the geometry editor (`GeometryPreviewMap`) |
| `lucide-react` | The only icon set (stroke 1.75, sizes 16/20/24 from the design system); there is no other icon package |
| `axios` | HTTP client (configured in `shared/api/client.gen.ts`) — note: manual API calls use the custom `fetch`-based wrapper in `shared/api/client.ts` |

## Responsive layout (smartphone support)

Every route has to work on a 360 px screen. The rules — plan and per-surface behaviour in
[`docs/features/feature-mobile-usability.md`](../../docs/features/feature-mobile-usability.md):

- **Two breakpoints, no more.** `useIsMobile()` (< 48em, phone) and `useIsCompact()` (< 62em, phone
  or small tablet) from `shared/hooks/useBreakpoint.ts`; the same two values are used in
  `app.css` and `shared/theme/layout.css`. Prefer Mantine's responsive props (`SimpleGrid cols={{ base, sm }}`,
  `Grid.Col span={{ … }}`, `visibleFrom`/`hiddenFrom`) for pure layout and the hooks only when the
  rendered tree itself differs (bottom sheet vs. floating panel).
- **Layout tokens instead of pixels.** `--page-pad`, `--card-pad`, `--map-height` and
  `--map-height-detail` (in `shared/theme/layout.css`) shrink on phones; read the token
  rather than hard-coding a value.
- **Data tables use `shared/ui/ResponsiveTable`**, never a bare `<Table>`: from 48em up it is a
  table inside a `Table.ScrollContainer` (a wide table scrolls inside its card instead of widening
  the page); under 48em every row becomes a card of label/value pairs (the header cells give the
  labels). `Table.Thead`/`Tbody`/`Tr`/`Td` children stay unchanged.
- **The project page has a register**, not a table of contents: `features/projects/ProjectRegister`
  is a sticky column at the left edge on desktop and the button „Abschnitte“ (drawer) on phones.
- **Links to a project get `features/projects/ProjectHoverCard`** around them: hovering shows the
  Kurzansicht (`ProjectSummaryCard`), fetched on open. Touch devices get the bare link. In `shared/ui`
  (which must not import features) pass it in instead, e.g. `LinkedProjects`' `wrapLink`.
- **Drawers pass `size={isMobile ? "100%" : …}`**; modals become full-width through the mobile CSS
  layer in `app.css` — no per-modal change needed.
- **Filter rows wrap**, they never scroll: `Group … wrap="wrap"` with `flex="1 1 <basis>"` on the
  inputs.
- The mobile CSS layer in `src/app.css` also keeps form controls at 16 px (iOS zoom), guarantees
  touch targets on coarse pointers, and hyphenates long German headings.

## Design

The look follows the design system of the Initiative Deutschlandtakt and the studio's
Anwendungsebene. The rules are in [`docs/DESIGN.md`](../../docs/DESIGN.md), the plan and decisions
in [`docs/features/feature-idt-design.md`](../../docs/features/feature-idt-design.md). Never
hard-code a colour, size or font in a component — take a token or a mapping.

`src/shared/theme/`:

| File | Purpose |
|---|---|
| `tokens.css` | The design system's tokens, vendored (do not edit by hand; replace the file when the DS changes). Ends in a `[data-theme="dark"]` block generated from `tokens.json` (#224) |
| `fonts/` | Self-hosted `InterVariable` (woff2), the only typeface; bundled by Vite through the `@font-face` rules in `tokens.css` |
| `theme.ts` | Mantine theme: colour scales mixed from the DS colours, radius 0, component defaults |
| `mantine-bridge.css` | Maps Mantine CSS variables onto the DS semantic aliases, in both colour schemes |
| `components.css` | Mantine components (buttons, fields, tables, dialogs, badges, alerts, notifications, tabs, card variants) after the Anwendungsebene |
| `layout.css` | Layout tokens only: header height, `--page-pad`, `--card-pad`, map heights, row height |
| `semanticColors.ts` | The one place that maps domain terms to colours (planning phases, `STATUS_TONE`, traffic types, sources, chart and map colours) |
| `ThemeAttributeSync.tsx` | Mirrors Mantine's computed colour scheme into `<html data-theme>` for the dark tokens |

**Dark scheme:** `MantineProvider defaultColorScheme="auto"` follows the system setting; the toggle
in the header stores the explicit choice under `schienendashboard.thema`. An inline script in
`index.html` sets the scheme before the first paint (same key, keep both in sync). Maps use
`REACT_APP_TILE_LAYER_URL_DARK` in the dark scheme when it is set.

**Building blocks in `src/shared/ui/`:**

- `EmptyState`, `LoadingState`, `ErrorState` — empty, loading and failed data views; no spinners
  (loading shows flat placeholder bars).
- `SaveStatus` — „Gespeichert · 14:32“ / „Speichern …“ / failed with retry, for inline editing.
- `Stat` / `StatBand` — key figures (36 px, 56 px in a band) with unit and label.
- `SwatchTag` / `Swatch` — badge with a 9 px square in the data-category colour; tones from `STATUS_TONE`.
- `ResponsiveTable` — see *Responsive layout*.
- `charts.css` — shared axes, grid, legend and tooltip for Mantine/recharts charts.

## Notable features and components

### Authentication (`lib/auth.ts` + `shared/api/client.ts`)

Login issues a `POST /api/v1/auth/session` request with `{ username, password }`. On success the backend sets a signed `httpOnly` session cookie — JavaScript never has access to the token. All subsequent `fetch` calls in `shared/api/client.ts` include `credentials: "include"` so the browser attaches the cookie automatically.

On app mount, `AuthProvider` calls `GET /api/v1/users/me` to restore the session from the cookie transparently — no credentials need to be stored in memory or `localStorage`. Logout calls `DELETE /api/v1/auth/session`, which clears the cookie server-side.

### FinVe overview page (`features/finves/FinveOverviewPage.tsx`)

Available at `/finves` (**public — no login required**). Shows all Finanzierungsvereinbarungen as expandable cards with:
- FinVe-Nr, name, type badge (Regulär / Sammel-FinVe), "vorläufig" indicator, Aufnahme year, cost figures
- Linked projects rendered as clickable mini-cards (link to `/projects/:id`)
- Expandable budget section: same three-tab chart layout as `FinveSection.tsx` (DonutChart, LineChart, detail table)
- Client-side search (name or FinVe-Nr) and SegmentedControl filter (Alle / Regulär / Sammel-FinVes)

Data comes from `useFinves()` hook → `GET /api/v1/finves/` (returns budgets + project refs in one call).

### FinVe budget display (`features/projects/components/FinveSection.tsx`)

Shows Finanzierungsvereinbarungen linked to a project in the project detail page. Data is fetched via `useProjectFinves(projectId)` (`shared/api/queries.ts` → `GET /api/v1/projects/{id}/finves`).

Each FinVe renders as a collapsible card with three tabs:
- **Kostenentwicklung** — single-series `LineChart` of `cost_estimate_actual` per Haushaltsbericht (one data point per imported report year); Y-axis domain is max × 1.1, width 130 px (only shown for ≥ 2 budget years)
- **Budgetverteilung** — `DonutChart` showing `veranschlagt` per Haushaltstiteln for the **most recent report only**; subtitle and tab label include the report year (only shown when Haushaltstiteln data is available)
- **Haushaltbericht {year}** — detail table of the most recent budget year, split into regular and *nachrichtlich* entries

Sammel-FinVes (`is_sammel_finve = true`) render as a compact inline tag instead of the full card (no charts).

Charts use a custom `ChartLegend` component rendered below the chart SVG (avoids recharts clipping) with Mantine `ColorSwatch` + `Text`.

### BVWP assessment display (`features/projects/components/BvwpDataSection.tsx`)

Shows BVWP (Bundesverkehrswegeplan) assessment data for projects that have it. Rendered inside `ProjectDetail` after the FinVe section. Hidden entirely for projects without BVWP data (query returns `null` on 404).

Data comes from `useProjectBvwp(projectId)` → `GET /api/v1/projects/{id}/bvwp`.

Layout: Mantine `Tabs` with up to 11 groups — **Grunddaten** (NKV shown as `Badge`, priority as coloured badge), **Kosten**, **Prognose PV**, **Prognose GV**, **Nutzen PV**, **Nutzen GV**, **Weitere Nutzenwirkungen**, **Umwelt**, **Raumordnung**, **Kapazität** (congestion table with reference/plancase by time period), **Sonstiges**. Tabs with no non-null fields are hidden automatically. Float values are formatted with `toLocaleString('de-DE')`.

### Project search (`features/map/MapPage.tsx` + `MapControls.tsx`)

Available on the map, list and timeline view at `/`. A search `TextInput` (with magnifier icon and clear button) lets users find projects by name, project number, or description via case-insensitive substring matching. All filtering is client-side — no extra API calls are made, as all project metadata is already in memory from `useProjectGroups()`.

The group list carries project metadata only (`ProjectListItem`, flags folded into `active_features` — expand with `withActiveFeatures()` for `ProjectCard` / `ProjectSummaryCard`). The map loads simplified geometries per selected group via `useProjectGroupGeometries(groupIds, onlySuperior)` (`GET /project_groups/{id}/geometries`) and draws them as they arrive; the list tab loads none. `MapView` accepts either a parsed `geometry` (overview) or the exact `geojson_representation` string (detail page).

- **Map view:** Non-matching projects are removed from the MapLibre GeoJSON sources. The controls panel shows a "X von Y Projekten" count while a search is active. If no project matches, a centred overlay hint is displayed.
- **List view:** Project cards are filtered in-place (on the deferred search term, so typing stays responsive). The count label updates to "X von Y Projekten" and an empty-state alert is shown when nothing matches. Cards render in steps of 48 with a "Weitere … anzeigen" button; the step resets when group, search, phase filter or "Nur Hauptprojekte" change.
- **Prefetch:** Hovering/focusing a `ProjectCard` or selecting a project on the map preloads the detail page chunk and `GET /projects/{id}` (`usePrefetchProjectPage()`), so the detail page usually opens without a spinner.
- **URL persistence:** The term is stored in `?search=<term>` (debounced, 200 ms, `replace: true`) so it survives map ↔ list tab switches and browser back/forward navigation.
- **Dependency added:** `lucide-react` for the search and close icons.

### Phase filter (`features/projects/phaseFilter.ts` + `PhaseFilterSelect.tsx`)

Planning-phase filter on both the map and list view at `/` (#9/#10). Each `ProjectListItem` carries `headline_phase` (MainPhase or `null` = unknown) and `lifecycle_status` from the stored `project_progress` row, loaded in bulk by the group list endpoint — no per-project progress request.

- **Control:** `PhaseFilterSelect` (Mantine `MultiSelect`, label "Planungsphase") with the five main phases (labels from `components/progress/phaseMeta.ts`) plus "Unbekannt" for projects without a phase. Desktop map: floating `MapControls` panel under the search; phone: the "Karte einstellen" bottom sheet (an active filter puts a dot on the settings button and shows the "X von Y Projekten" count); list view: the filter row next to group and search.
- **URL persistence:** `?phase=BAU,VORPLANUNG,UNBEKANNT` (canonical order, invalid tokens dropped). ANDed with `?group` and `?search`, survives map ↔ list switches like the search. Several phases are ORed; no param = no filter.
- **Paused/aborted projects** are filtered by their headline phase (the lifecycle is an overlay, it never changes the phase).
- **Logic:** pure helpers `parsePhaseParam` / `serializePhaseParam` / `filterProjectsByPhase` / `phaseFilterOptions` in `phaseFilter.ts`, unit-tested in `phaseFilter.test.ts`.
- **Badge:** `components/progress/PhaseBadge.tsx` on every `ProjectCard` in the list view (palette `MAIN_PHASE_COLOR`, same as `SubprojectsTable`; grey outline "Unbekannt"; extra grey "Pausiert"/"Abgebrochen" badge).

### Zeitstrahl (`features/timeline/`)

Third view on `/` next to Karte and Liste (`?view=timeline`). It reuses the list's controls (one group, search, "Nur Hauptprojekte") and draws one row per project with credible dates on a shared year axis: phase bars in `MAIN_PHASE_COLOR` (the part after today hatched as planned), opening as a green dot, Planfeststellung / parliamentary involvement as diamonds, evidence ("spätestens seit") as hollow dots, plus a "heute" line. Sorting (Inbetriebnahme, Baubeginn, Name) lives in `?sort=`. Data via `useProjectGroupTimeline(groupId, onlySuperior)` → `GET /project_groups/{id}/timeline`; the pure layout (segments, range, ticks, sorting, labels) is in `timelineLayout.ts` with Vitest tests. Rows stack name-over-bar, so 360 px needs no horizontal scrolling. See `docs/features/feature-project-timeline.md`.

### Project edit form (`features/projects/ProjectEdit.tsx`)

Slide-over drawer for editors/admins to update all project fields including group membership. The form is opened from `ProjectDetail` and submits a `PATCH /api/v1/projects/{id}` request via the `createUpdatePayload()` helper in `ProjectDetail.tsx`.

- `ProjectGroupRef` (id, name, short_name, color) is now included in `ProjectSchema`, so the current group membership is available from the project object
- **Group membership field:** `MultiSelect` populated from `useProjectGroups()`, seeded from `project.project_groups`, sent as `project_group_ids: number[]` in the PATCH body
- `hasChanges` comparison handles the `project_group_ids` array with element-wise comparison (plain `!==` would always be `true` for arrays)

### Admin: Project group map settings (`features/admin/ProjectGroupsAdminPage.tsx`)

Available at `/admin/project-groups` (admin only, linked from the admin board in `/admin/users`). Lets admins configure map display behaviour per group:

- **Anzeigemodus** (`SegmentedControl`): `preconfigured` — only pre-selected groups shown on map open; `all` — all visible groups shown on map open.
- **Sichtbar** (`Switch`): per-group `is_visible` toggle — hidden groups are filtered from the map, the project list, and the group filter drawer entirely.
- **Vorausgewählt** (`Switch`): per-group `is_default_selected` toggle — disabled when mode is `all` or the group is hidden.

Settings are persisted in the `AppSettings` singleton table (backend) and fetched via `useAppSettings()` / `useUpdateAppSettings()`. The map page reads `map_group_mode` on load; explicit `?group=` URL param always takes precedence.

### Project text attachments + PDF preview (`features/projects/ProjectTextsSection.tsx`)

Each `ProjectText` can have file attachments (PDF, Word, Excel, images, max 50 MB). Attachments are listed in `AttachmentList` with a download anchor for all types.

PDF attachments additionally show an eye icon (`IconEye`) that opens `PdfPreviewModal.tsx` — an in-page viewer built on `react-pdf` (PDF.js). Features:
- Page-by-page navigation with previous / next buttons and a `{page} / {total}` counter
- Loading spinner, error state with download fallback link
- PDF only fetches when the modal is opened (lazy)
- PDF.js worker loaded from unpkg CDN at the exact `pdfjs-dist` version bundled with `react-pdf`

The backend download endpoint (`GET /api/v1/projects/texts/{text_id}/attachments/{attachment_id}/download`) accepts `?inline=true` to serve PDFs with `Content-Disposition: inline`; all non-PDF types ignore the param and always force download.

### Geometry management (`features/routing/`)

Available inside the project detail page via "Geometrie verwalten" (editor/admin only). A full-screen modal with two panels:

- **Left panel** — controls: current geometry status, optional "delete existing" toggle, hand-drawing tools, route calculator form, operational-point picker, GeoJSON file upload
- **Right panel** — MapLibre preview map showing existing geometry (blue) and the new preview geometry (orange dashed)

The same editor (`GeometryEditor`) also runs in the project-creation wizard (step 2). See `docs/features/feature-manual-geometry.md` for the hand-drawing feature.

**Hand-drawing flow (`terra-draw`):** `GeometryPreviewMap` owns the MapLibre instance and layers a `TerraDraw` instance (via `terra-draw-maplibre-gl-adapter`) on top. The editor exposes "Linie zeichnen" / "Punkt setzen" / "Bearbeiten" / "Fertig"; `drawMode` switches the terra-draw mode (`null` → neutral `static` so the selection-mode click handlers stay intact), and every snapshot change mirrors the drawn line/point features back into the editor's `drawnFeatures` state. On save they are appended to (or replace, with "delete existing") the FeatureCollection written via `useUpdateProjectGeometry()`. Mutually exclusive with the "select & delete features" mode.

**In-place editing of saved geometry:** the switch "Bestehende Geometrie bearbeiten" explodes the saved FeatureCollection into terra-draw LineString/Point parts tagged with `srcIdx`/`srcPart` (`editExisting.ts`) and loads them via the `editableParts` prop; the map reports their current state through `onEditedPartsChange`. On save, `applyEditedParts()` writes only changed parts back into the original features (order and properties preserved) before any newly added geometry is appended.

**Route calculator flow:**
1. User picks start/via/end operational points in `RouteCalculatorForm`
2. `useCalculateRoute()` → `POST /api/v1/routes/calculate` — returns a `RoutePreviewFeature` (not persisted). The checkboxes „Gleise im Bau (OSM)“ / „Geplante Gleise (OSM)“ send `networks`; with existing geometry the editor sends `compare_project_id` and shows the deviation
3. Preview renders on the map, coloured by track status (`TRACK_STATUS_MAP_COLOR`); on save the route is split into one line per status, each tagged with `geometry_source`/`track_status` (`geometryOrigin.ts`), drawn lines get `manual`, uploads `upload`
4. On "Übernehmen": `useConfirmRoute()` → `POST /api/v1/projects/{id}/routes` saves the route; `useUpdateProjectGeometry()` → `PATCH /api/v1/projects/{id}` updates `geojson_representation` **only if** there is no existing geometry or the "delete existing" toggle is active

**GeoJSON upload flow:** Parses the uploaded file client-side, validates basic GeoJSON structure, previews on map, then calls `useUpdateProjectGeometry()` on confirm.

**Delete-only flow:** Toggling "delete existing" without providing new geometry clears `geojson_representation` via `useUpdateProjectGeometry(null)`.

**Superior projects (`subProjectCount > 0`):** the panel starts with the toggle "Geometrie automatisch aus Unterprojekten zusammensetzen" (`project.geojson_from_subprojects`). While it is on, the geometry belongs to the subprojects — every editing section is replaced by an explanatory alert and the save button is hidden; the map still shows the aggregated geometry. Turning it on asks for confirmation first, because the backend then replaces the project's own geometry with the union of its subprojects. `ProjectDetail` passes the subproject count down through `GeometryManagementModal`; the creation wizard leaves it at 0, so the toggle never appears there. See `docs/features/feature-parent-geometry-mode.md`.

Key hooks (all in `shared/api/queries.ts`):
- `useCalculateRoute()` — mutation for the calculate endpoint
- `useConfirmRoute(projectId)` — mutation for the confirm endpoint
- `useUpdateProjectGeometry(projectId)` — mutation wrapping `updateProject` for the `geojson_representation` field
- `useUpdateProjectGeojsonSource(projectId)` — mutation wrapping `updateProject` for the `geojson_from_subprojects` toggle

### Wahlkreise und Abgeordnete (`features/abgeordnete/`)

Three entry points on the same data, answering one question: what connects this member of
parliament with this project?

- `ProjectConstituencySection.tsx` — the block on the project detail page. Constituencies
  in descending order of kilometres; per constituency the MPs, with the direct mandate
  first and visibly separated from "über Liste, hier angetreten" (the candidacy, not a
  maintained *Betreuungswahlkreis* — the source has none). "Kein Direktmandat besetzt" is
  written out; where nobody ran on the list either, the block says there is no obvious
  contact. A project without geometry says so instead of rendering an empty list.
- `AbgeordnetePage.tsx` at `/abgeordnete` — the working list before an appointment: name
  search (umlaut-tolerant, same folding as the project search), committee and faction
  filters, all persisted as URL parameters. Expanding a person shows the projects in their
  constituency, sorted by kilometres.
- `ConstituencyPanel.tsx` — the selection panel of the map layer. The layer itself is a
  switch in `MapControls` (`?wahlkreise=1`), rendered by `MapView` below the project
  layers with the © GeoBasis-DE / BKG attribution.

Shared presentation (mandate row, committee badges, "51 km" vs. "Lage im Wahlkreis") lives
in `mandateDisplay.tsx`. Data via `useProjectConstituencies()`, `usePoliticians()`,
`usePolitician()`, `useConstituency()`, `useConstituencyGeojson()` and
`useParliamentStatus()` in `shared/api/queries.ts`. Everything here needs a login: for
anonymous visitors the nav entry, the project-detail block and the map's "Wahlkreise"
switch are hidden, and `/abgeordnete` shows a hint instead of the list. See `docs/features/feature-abgeordnete.md`.

### Haushalt PDF import (`features/haushalt-import/`)

Multi-step import workflow for federal budget PDFs. The `ReviewTable` shows auto-suggested project assignments (marked with ✦) computed during the Celery parse task via fuzzy name matching. The Projektzuordnung column has a minimum width of 320 px.

`HaushaltsGuidePage.tsx` (`/admin/haushalt-import/guide`) provides a step-by-step user guide (accordion format) with troubleshooting FAQ. Linked from both the import page and the review page.

### Infraplan import and display (`features/infraplan-import/`, `features/infraplan/`)

Plan: `docs/features/feature-infraplan-import.md`. Capability `infraplan.import` for the admin pages, `assignment.manage` for the section on `/admin/unassigned`.

- `/admin/infraplan-import` (`InfraplanImportPage`) — upload with the year (`useStartInfraplanImport()` → `POST /import/infraplan/parse`, polled with `useImportTask`), draft list (status, rows, parser warnings, re-parse, discard) and confirmed years (delete, link to the KPI page).
- `/admin/infraplan-import/review/:parseResultId` (`InfraplanReviewPage`) — rows per section, filter "nur ohne Zuordnung", project MultiSelect per row saved immediately (`usePatchInfraplanRow`, writes the returned row into the cached draft), suggestion badges with confidence, source badge (NUMBER/FUZZY/MANUAL/AGENT, agent note as tooltip), "Vorschläge übernehmen (≥ 85 %)", "Teilprojekt anlegen unter …", previous-year comparison and the confirm block (`published_on` as `<input type="date">`; a 409 about parser warnings offers "Trotzdem übernehmen" = `force: true`).
- `/admin/infraplan/kpis/:year` (`InfraplanKpiPage`) — manual KPI form (only changed slots are sent, removed slots as `value: null`; logic in `kpiForm.ts`) and the approval view (unchecked values next to the page image `GET /import/infraplan/parse-result/{id}/page/{page}.png`, loaded as `<img>` with the session cookie).
- `/infraplan` (`InfraplanPage`, public, nav entry "Infraplan") — one `CompositeChart` per KPI: Ist values of the newest year as stacked bars, the targets of every year as their own line (`buildKpiChart` in `infraplanFormat.ts`), below the measures of a year with project links.
- Project detail: `InfraplanSection` (entries of all years, deltas via `entryDeltas`, "nicht mehr im Infraplan …") and `ProjectCostBlock` (Gesamtkostenprognose labelled with its cost kind next to "Vom Bund zugesichert" = FinVe federal share; a parent's incomplete sub-project sum reads "mind." with "Summe aus n von m Teilprojekten" via `forecastCoverage` in `projectCost.ts`; no coverage ratio).
- Guide: `/admin/anleitungen/infraplan` (`guides/InfraplanGuidePage.tsx`, slug `infraplan`).

### Admin: Abgeordnetenstand (`features/admin/ParliamentAdminPage.tsx`)

`/admin/abgeordnete` (capability `parliament.import`) shows the Abrufstand of the people import, the geometry import and the link rebuild plus key figures from `GET /api/v1/parliament/status`, and launches the three Celery jobs via `useStartParliamentImport()` (`POST /parliament/import`), `useStartConstituencyImport()` (GeoJSON upload, `POST /parliament/constituencies/import`, rebuilds the links afterwards) and `useStartConstituencyLinkRebuild()` (`POST /parliament/recompute-links`), polled with `useImportTask`. Without geometries the rebuild button is disabled.

### Admin: Systemstatus (`features/admin/SystemStatusPage.tsx`)

`/admin/system` (capability `settings.manage`) answers „läuft im Hintergrund überhaupt jemand?": broker reachability, every Celery worker with what it is working on, the queue length, and the commands to run when something is off — plus a badge on the admin overview when no worker is online. Data via `useWorkerHealth()` / `useRecheckWorkerHealth()` → `GET /api/v1/tasks/workers`. The same page shows the routing service (GraphHopper) via `useRoutingHealth()` → `GET /api/v1/system/routing`.

The same diagnosis reaches the import pages: `useImportTask()` returns a `warning` once a job has stayed pending for ~12 s, which `TaskProgressIndicator` renders under the progress bar with a link to this page. See `docs/features/feature-worker-status.md`.

### Aufgaben / To-Dos (`features/todos/`)

Lightweight task system for **logged-in users only** (no public view). Central page `TasksPage.tsx` at `/tasks` groups tasks into Offen / In Arbeit / Erledigt with quick-add and filters (assignee, project, only-mine). `TasksSection.tsx` renders a project's tasks on the project detail page. Create/edit happens in `TodoEditDrawer.tsx`; shared status-change/delete handlers live in `useTodoActions.ts`. Data via `useTodos()/useCreateTodo()/useUpdateTodo()/useDeleteTodo()` (`shared/api/queries.ts` → `/api/v1/todos`); the assignee picker uses `useUserOptions()` → `GET /api/v1/users/options`. Editing is gated by the `todo.create` / `todo.edit` / `todo.delete` capabilities. See `docs/features/feature-tasks.md`.

## Development conventions

* **Stay strict with TypeScript:** New modules should embrace type safety (avoid `any`).
* **Feature folder structure:** Functional areas (e.g. map, projects, documentation) live in dedicated folders under `src/features`.
* **Separation of concerns:** Put UI components in `components/`, technical helpers in `lib/`, and global types in `types.ts` or `shared/`.
* **Mantine components:** Prefer Mantine for layout and UI work, and keep theme colours consistent (`src/shared/theme/theme.ts`, tokens in `src/shared/theme/tokens.css`, see `docs/DESIGN.md`).
* **Routing:** Register new pages as children of the shared `Layout` component in `router.tsx`.
* **Fetch the narrowest project list:** `useProjects()` returns the full `ProjectSchema`
  including `geojson_representation`, which dominates the payload. Use
  `useProjectOptions()` (id, name, number, parent) for pickers and dropdowns, and
  `useSubprojects(parentId)` for a project's direct children. Reserve `useProjects()` for
  views that genuinely render every project's geometry. All three cache keys sit under the
  `["projects"]` prefix, so existing invalidations cover them.
* **Keep documentation current:** Any functional or visual change must be reflected in both developer- and user-facing docs (README, in-app documentation page).

## Documentation inside the app

Navigate to `/documentation` to access the embedded documentation page. It outlines the key features, workflows, and quality requirements. Update this page whenever the functional scope changes.

## Docker (production)

The frontend ships with a multi-stage `Dockerfile` (`apps/frontend/Dockerfile`):

- **Builder stage** — runs `npm ci` and `npm run build` on `node:26-slim`. The `VITE_API_BASE_URL` build argument is set to `""` so API calls use a relative path (`/api/...`).
- **Runtime stage** — serves the compiled `dist/` folder via `nginx:alpine`. The custom `nginx.conf` handles SPA routing (`try_files $uri /index.html`) and proxies `/api/` to the backend container.

Build and start via the repository root:
```bash
make docker-prod-build
make docker-prod-up
```

## Quality checks

Run at least the following check before committing:

```bash
npm run build
```

Feel free to add project-specific tests or linters as they become available. Document the executed checks in the pull request.

## Licence

The project is currently internal. Add a licence file once the project is ready for public release.

---

See the **repository root** for the project-wide `README.md`, `AGENT.md`, `Makefile`, and `.env.example`.
