"""Read the pages of beteiligung.bund.de (feature-eba-verfahren.md, „Quelle").

Pure parsers for the three server-rendered pages: the search result list, the
procedure page and the participation page. The portal has no API, so the
parsers depend on its markup; every one of them raises ``PortalFormatError``
instead of returning a partial or empty answer for a page it does not
recognise — otherwise a layout change would look like vanished procedures.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from urllib.parse import unquote

BASE_URL = "https://beteiligung.bund.de"
_PAGES = f"{BASE_URL}/DE/VorhabenFindenUndBeteiligen"

# All three states must be named; ``status=alle`` returns nothing.
LIST_URL = (
    f"{_PAGES}/VorhabenSuche/form.html?art=EBA&art.GROUP=1&status=laufend"
    "&status=oeffentlichkeitsbeteiligung_moeglich&status=abgeschlossen&status.GROUP=1"
)


def procedure_url(vorhaben_id: str) -> str:
    return f"{_PAGES}/Details/Vorhaben.html?id={vorhaben_id}"


def participation_url(vorhaben_id: str, participation_id: str) -> str:
    return f"{_PAGES}/Details/Beteiligung.html?id={vorhaben_id}&idb={participation_id}"


class PortalFormatError(ValueError):
    """The page does not look as expected."""


@dataclass(frozen=True)
class ListEntry:
    vorhaben_id: str
    title: str
    status: str
    published_date: date
    updated_date: date
    place: str | None = None
    description: str | None = None


@dataclass(frozen=True)
class Document:
    kind: str
    filename: str
    url: str
    size_bytes: int | None


@dataclass
class DetailPage:
    documents: list[Document] = field(default_factory=list)
    line: str | None = None
    authority: str | None = None
    participation_id: str | None = None


@dataclass
class ParticipationPage:
    documents: list[Document] = field(default_factory=list)
    objection_deadline: date | None = None


def _without_comments(page: str) -> str:
    return re.sub(r"<!--.*?-->", "", page, flags=re.S)


def _text(fragment: str) -> str:
    fragment = re.sub(r"<(svg|script|style)\b.*?</\1>", " ", fragment, flags=re.S)
    fragment = re.sub(r"<br\s*/?>", " ", fragment)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    return " ".join(html.unescape(fragment).split())


def _date(value: str) -> date:
    return datetime.strptime(value, "%d.%m.%Y").date()


def _first(pattern: str, block: str) -> str | None:
    match = re.search(pattern, block, flags=re.S)
    return (_text(match.group(1)) or None) if match else None


def parse_list(page: str) -> list[ListEntry]:
    page = _without_comments(page)
    total = re.search(r"<strong>\s*([\d.]+)\s+Ergebnisse\s*</strong>", page)
    if total is None:
        raise PortalFormatError("Trefferzahl der Liste nicht gefunden.")
    expected = int(total.group(1).replace(".", ""))

    entries: dict[str, ListEntry] = {}
    for block in re.split(r'<li class="fpp-result">', page)[1:]:
        vorhaben_id = re.search(r"Vorhaben-ID:\s*(V-E\d+)", block)
        title = _first(r"<h3[^>]*>(.*?)</h3>", block)
        published = re.search(r"Veröffentlicht am:\s*(\d\d\.\d\d\.\d{4})", block)
        updated = re.search(r"Zuletzt aktualisiert am:\s*(\d\d\.\d\d\.\d{4})", block)
        footer = re.search(r"fpp-result__footer.*?fpp-icon-card__text\">(.*?)</span>", block, flags=re.S)
        status = _text(footer.group(1)) if footer else None
        if not (vorhaben_id and title and published and updated and status):
            raise PortalFormatError("Listeneintrag ohne Pflichtfelder.")
        entries[vorhaben_id.group(1)] = ListEntry(
            vorhaben_id=vorhaben_id.group(1),
            title=title,
            status=status,
            published_date=_date(published.group(1)),
            updated_date=_date(updated.group(1)),
            place=_first(r">Ort:(.*?)</p>", block),
            description=_first(r'fpp-result__content">\s*<p class="fpp-result__text">(.*?)</p>', block),
        )
    if not entries or len(entries) != expected:
        raise PortalFormatError(f"Liste unvollständig: {len(entries)} von {expected} Verfahren gelesen.")
    return list(entries.values())


_SIZE_UNITS = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3}

_DOCUMENT_LINK = re.compile(
    r'href="\s*(?P<url>(?:https://beteiligung\.bund\.de)?/download/p/[^/"]+/(?P<kind>[^/"]+)/(?P<name>[^"]+?))\s*"'
    r".*?</a>(?:\s*<span>\s*\(\s*(?P<size>[\d.,]+)\s*(?P<unit>[KMG]?B)\s*\))?",
    flags=re.S,
)


def _documents(main: str) -> list[Document]:
    documents: dict[str, Document] = {}
    for match in _DOCUMENT_LINK.finditer(main):
        url = html.unescape(match["url"])
        if url.startswith("/"):
            url = BASE_URL + url
        size = None
        if match["size"]:
            size = int(float(match["size"].replace(".", "").replace(",", ".")) * _SIZE_UNITS[match["unit"]])
        documents[url] = Document(
            kind=unquote(match["kind"]), filename=unquote(html.unescape(match["name"])), url=url, size_bytes=size
        )
    if not documents and "/download/" in main:
        raise PortalFormatError("Dokumentverweise nicht erkannt.")
    return list(documents.values())


def _main(page: str, vorhaben_id: str) -> str:
    page = _without_comments(page)
    start, end = page.find("<main"), page.find("</main>")
    main = page[start:end] if 0 <= start < end else ""
    if vorhaben_id not in _text(main):
        raise PortalFormatError(f"Seite gehört nicht zu {vorhaben_id}.")
    return main


def parse_procedure_page(page: str, vorhaben_id: str) -> DetailPage:
    main = _main(page, vorhaben_id)
    if "zum Vorhaben" not in _text(main):
        raise PortalFormatError(f"Vorhabenseite {vorhaben_id} ohne Angaben.")
    participation = re.search(r"Beteiligung\.html\?id=[\w-]+&(?:amp;)?idb=(B-E\d+-\d+)", main)
    return DetailPage(
        documents=_documents(main),
        line=_first(r"<strong>Strecke</strong></p>\s*<p>(.*?)</p>", main),
        authority=_first(r"<strong>Zuständige Behörde</strong></p>\s*<p>(.*?)</p>", main),
        participation_id=participation.group(1) if participation else None,
    )


def parse_participation_page(page: str, vorhaben_id: str) -> ParticipationPage:
    main = _main(page, vorhaben_id)
    deadline = re.search(r"Letzter Tag für Einwendungen:\s*(\d\d\.\d\d\.\d{4})", _text(main))
    return ParticipationPage(
        documents=_documents(main),
        objection_deadline=_date(deadline.group(1)) if deadline else None,
    )
