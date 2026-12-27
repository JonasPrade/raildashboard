"""MCP server instance and its ASGI mount.

Streamable HTTP, stateless and with plain JSON responses: the backend may run
several Uvicorn workers, and a session held in one process would break as soon
as a follow-up request lands on another one.

The SDK's session manager can only be started once per instance, so
:class:`McpEndpoint` builds a fresh server inside every application lifespan
(production starts it once; the test suite enters the lifespan repeatedly).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from dashboard_backend.mcp.auth import McpAuthMiddleware
from dashboard_backend.mcp.context import RouteServiceProvider, SessionProvider
from dashboard_backend.mcp.tools import register_all
from dashboard_backend.mcp.tools.geometry_review import build_apps

MCP_PATH = "/mcp"

INSTRUCTIONS = (
    "Schienendashboard: Eisenbahn-Infrastrukturprojekte in Deutschland mit "
    "Finanzierung (FinVe, Haushalt), Planungsstand und Aufgaben. Projekte zuerst "
    "mit list_projects suchen (weitere Bedingungen wie Beschreibung oder Stilllegung "
    "über den Parameter filters; welche Felder es gibt, sagt list_project_filters), "
    "dann per id mit den get_*-Tools vertiefen. "
    "FinVe frei nach Nummer, Name oder Bedarfsplannummer mit list_finves suchen "
    "(auch ohne Projektzuordnung), Details mit get_finve; Projekte einer FinVe "
    "hinzufügen oder entfernen mit update_finve_projects. "
    "Haushalt (Anlage VWIB Teil B): Jahre mit offenen Punkten mit list_haushalt_years, "
    "FinVes eines Jahres mit list_haushalt_finves (open_only), Kandidaten mit "
    "suggest_haushalt_finve_projects; Sammel-FinVes je Jahr zuordnen mit "
    "set_sammel_finve_year_projects; das Nacharbeiten eines importierten Jahres führt "
    "der Skill haushalt-nacharbeit. "
    "GVFG-Bundesprogramm: Ausgaben mit list_gvfg_programs, Vorhaben mit "
    "list_gvfg_entries (Schlüssel, Name, ohne Projekt), Förderung eines Projekts mit "
    "list_project_gvfg, Verlauf über die Ausgaben mit get_gvfg_entry; das Nacharbeiten "
    "einer importierten Ausgabe (Zuordnung, Dubletten, Entwürfe) führt der Skill "
    "gvfg-nacharbeit. "
    "Infraplan (Fünfjahresplan des Bundes): Einträge eines Projekts über alle "
    "Jahrgänge mit get_project_infraplan; den Import eines hochgeladenen Jahrgangs "
    "führt der Skill infraplan-import. "
    "DB-Bauportal: Einträge mit list_bauportal_entries / get_bauportal_entry, Projekt "
    "zuordnen und bestätigen mit assign_bauportal_entry. "
    "Planfeststellungsverfahren des Eisenbahn-Bundesamts: list_eba_procedures / "
    "get_eba_procedure, Änderungen mit list_eba_changes; Projekte vorschlagen (ein "
    "Mensch bestätigt) führt der Skill eba-zuordnung; Planunterlagen archivieren und die "
    "auffälligen Seiten prüfen der Skill eba-archiv. "
    "InfraGO-Zustandsbericht (Netzzustand: Noten je Anlagenklasse, Netz und Land): "
    "einen Jahrgang einlesen führt der Skill zustandsbericht-import. "
    "Wahlkreise und Abgeordnete (lesend): wen betrifft ein Projekt mit "
    "get_project_constituencies, welche Projekte hat eine Person mit list_politicians / "
    "get_politician. Presseberichte zum Planungsstand trägt der Skill medien-import ein. "
    "Schreibende Tools wirken sofort und stehen im Änderungsprotokoll "
    "(get_project_changelog; ein Feld zurücksetzen mit revert_project_change). "
    "Ersetzte oder überholte Projekte mit archive_project archivieren (nicht auf "
    "Entwurf setzen; ersetzt genau ein Projekt das alte, replaced_by_project_id "
    "angeben), Dubletten mit merge_projects zusammenführen. "
    "Projektlängen kommen aus der Geometrie (compute_project_length mit apply), "
    "nicht aus veröffentlichten Angaben. Geometrie: Bahnstrecken mit "
    "route_project_geometry über das Schienennetz routen (Betriebsstellen mit "
    "search_operational_points finden, erst ohne apply prüfen; Neubaustrecken, die "
    "OSM als geplant oder im Bau erfasst, mit use_proposed bzw. use_construction; "
    "S-Bahn, U-Bahn, Straßenbahn oder Schmalspur mit track_classes statt der Vollbahn, "
    "Lücken im gewählten Netz (z. B. S-Bahn auf gemeinsam genutzten Vollbahngleisen) "
    "mit bridge_gaps überbrücken; Haltestellen dieser Netze per "
    "search_operational_points mit networks (Berliner und Hamburger S-Bahnhöfe stehen "
    "unter rail); "
    "das Ergebnis meldet die Abweichung von der bisherigen Geometrie); übrige "
    "Neubaustrecken, Punkte und Korrekturen mit edit_project_geometry; Bestand mit "
    "get_project_geometry ansehen. Datenpflege über viele Projekte: "
    "list_data_gaps (fehlende Daten) und check_geometry (auffällige Geometrien) "
    "statt jedes Projekt einzeln abzurufen. "
    "Geometrie auf einer Karte prüfen (Claude Web/Desktop) mit show_geometry_review; "
    "Korrekturen dort mit geometry_propose vorschlagen — geschrieben wird erst, wenn der "
    "Mensch in der Ansicht „Übernehmen“ klickt. "
    "Für mehrstufige Abläufe (z. B. Importe) zuerst list_skills aufrufen und die "
    "passende Anleitung mit get_skill laden; sie passt immer zu den laufenden Tools."
)


def build_server() -> MCPServer:
    # MCP Apps (ui:// views) as an extension; a fresh instance per server, like the server.
    server = MCPServer(name="raildashboard", instructions=INSTRUCTIONS, extensions=[build_apps()])
    register_all(server)
    return server


class McpEndpoint:
    """ASGI app for ``/mcp``: bearer auth in front of the SDK transport."""

    def __init__(
        self,
        session_provider: SessionProvider,
        route_service_provider: RouteServiceProvider | None = None,
    ) -> None:
        self._session_provider = session_provider
        self._route_service_provider = route_service_provider
        self._app: ASGIApp | None = None

    @asynccontextmanager
    async def lifespan(self) -> AsyncIterator[None]:
        server = build_server()
        transport = server.streamable_http_app(
            streamable_http_path=MCP_PATH,
            json_response=True,
            stateless_http=True,
            # Deliberate exception to the Origin/Host check the MCP spec (2026-07-28,
            # Streamable HTTP) asks for: /mcp accepts only ``Authorization: Bearer``
            # (mcp/auth.py: no cookie, no Basic), so a cross-site or DNS-rebinding
            # request carries no credentials and gains nothing. An allowlist would
            # need the origins of every client and protect nothing. The SDK default
            # would reject every non-local Host. Revisit before /mcp accepts cookie
            # or Basic auth: set allowed_hosts/allowed_origins first
            # (docs/features/feature-mcp-server.md, "Origin check").
            transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
        )
        async with server.session_manager.run():
            self._app = McpAuthMiddleware(
                transport, self._session_provider, self._route_service_provider
            )
            try:
                yield
            finally:
                self._app = None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if self._app is None:
            await JSONResponse({"detail": "MCP server not running"}, status_code=503)(
                scope, receive, send
            )
            return
        await self._app(scope, receive, send)
