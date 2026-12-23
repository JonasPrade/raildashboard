"""Match DB-Bauportal entries to projects (feature-bauportal-matching.md).

Bauportal titles follow three shapes, and each needs its own rule — a plain
string similarity cannot tell them apart:

- a single asset (``Görlitz Bahnhof``, ``Uelzen „Bahnhofstraße“ Eisenbahnbrücke``):
  only a project naming the same place *and* the same kind of asset counts;
- a route (``Berlin – Rostock``): the project has to name both ends;
- a proper name (``Hochrheinbahn``): the project has to contain all of it.

The result is one of three verdicts: ``SURE`` (one clear project), ``CHECK``
(plausible candidates, a person decides) or ``NONE`` (no project for this
entry). Only ``SURE`` is eligible for bulk confirmation.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from dashboard_backend.models.projects.project import Project

SURE = "sicher"
CHECK = "pruefen"
NONE = "keins"

_MAX_CANDIDATES = 3

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
# Remarks that do not belong to the name: "(Bahnprojekt Hamburg/Bremen – Hannover)".
_PARENTHESES = re.compile(r"\([^)]*\)")
_QUOTED = re.compile(r"[„“\"‚‘]")
_ROUTE_SPLIT = re.compile(r"\s+[–—-]\s+|\s*–\s*")
_WORD = re.compile(r"[a-z0-9]+")
_BORDER = re.compile(r"\s*(?:bundes)?grenze\b")

# Kind of a single asset, by a word in the (folded) title or project name.
_ASSETS: dict[str, re.Pattern[str]] = {
    "bridge": re.compile(
        r"ueberfuehrung|bruecke|kreuzungsbauwerk|ueberwerfungsbauwerk|durchlass|durchlaess|stuetzwand"
    ),
    "level_crossing": re.compile(r"bahnuebergang|bahnuebergaenge"),
    "interlocking": re.compile(r"\b(?:estw|dstw)\b|stellwerk"),
    "tunnel": re.compile(r"tunnel"),
    # Not "Umschlagbahnhof"/"Rangierbahnhof": those are freight facilities.
    "station": re.compile(r"\bbahnhof|\bbahnhoefe|hauptbahnhof|\bhbf\b|\bbf\b|station\b"),
    "maintenance": re.compile(
        r"felssicherung|laermsanierung|komplexe arbeiten|gebuendelte|neues werk"
        r"|digitalisierungsprojekte"
    ),
}

# Words that name no place.
_GENERIC = frozenset(
    """
    abs nbs vde pfa abschnitt teilmassnahme massnahme baustufe stufe projekt
    ausbau neubau ausbaustrecke neubaustrecke strecke linie linien knoten ausbaustufe
    bahnhof bahnhoefe hbf hauptbahnhof station gueterbahnhof bf
    eisenbahnueberfuehrung eisenbahnueberfuehrungen eisenbahnbruecke bruecke
    bruecken bahnuebergang bahnuebergaenge estw dstw stellwerk tunnel durchlass
    durchlaesse kreuzungsbauwerk ueberwerfungsbauwerk stuetzwand
    personenunterfuehrung zugaenge
    s bahn sbahn und oder der die das von bis in im am an auf bei fuer den zum
    zur mit ad grenze d a b cz pl dk nl ch f az
    """.split()
)


def _fold(text: str) -> str:
    return text.lower().translate(_UMLAUTS)


def _clean(text: str) -> str:
    text = text.split("|")[0]
    text = _QUOTED.sub(" ", _PARENTHESES.sub(" ", text))
    return " ".join(text.split())


def _words(text: str) -> frozenset[str]:
    return frozenset(w for w in _WORD.findall(_fold(text)) if w not in _GENERIC)


def _assets(text: str) -> set[str]:
    folded = _fold(text)
    return {kind for kind, pattern in _ASSETS.items() if pattern.search(folded)}


def _segments(title: str) -> list[frozenset[str]]:
    """Places of a route title; border remarks ("Grenze D/PL") are dropped."""
    parts = [p for p in _ROUTE_SPLIT.split(_clean(title)) if not _BORDER.match(_fold(p))]
    return [w for w in (_words(p) for p in parts) if w]


@dataclass(frozen=True)
class _Name:
    text: str  # folded and cleaned, to recognise an identical title
    words: frozenset[str]
    ends: tuple[frozenset[str], ...]
    assets: frozenset[str]


@dataclass(frozen=True)
class _Candidate:
    id: int
    is_subproject: bool
    name_length: int
    names: tuple[_Name, ...]


@dataclass(frozen=True)
class Match:
    kind: str
    project_ids: list[int] = field(default_factory=list)

    @property
    def sure_project_id(self) -> int | None:
        return self.project_ids[0] if self.kind == SURE else None


def _name(text: str) -> _Name:
    return _Name(
        _fold(_clean(text)),
        _words(_clean(text)),
        tuple(_segments(text)),
        frozenset(_assets(text)),
    )


def candidate_projects(db: Session) -> list:
    """The columns the matcher needs of every project that may be suggested."""
    return (
        db.query(Project.id, Project.name, Project.aliases, Project.superior_project_id)
        .filter(Project.is_archived.is_(False))
        .all()
    )


class BauportalMatcher:
    """Index over the candidate projects, built once per run or request.

    ``projects`` need ``id`` and ``name``; ``aliases`` and
    ``superior_project_id`` are used when present. Archived projects have to be
    left out by the caller.
    """

    def __init__(self, projects: Iterable) -> None:
        self._candidates: list[_Candidate] = []
        for project in projects:
            if not project.name:
                continue
            texts = [project.name, *(getattr(project, "aliases", None) or [])]
            self._candidates.append(
                _Candidate(
                    id=project.id,
                    is_subproject=getattr(project, "superior_project_id", None) is not None,
                    name_length=len(project.name),
                    names=tuple(_name(t) for t in texts if isinstance(t, str)),
                )
            )

    def match(self, title: str | None) -> Match:
        if not title or not title.strip():
            return Match(NONE)
        identical = _fold(_clean(title))
        exact = self._rank(lambda n: float(n.text == identical))
        if exact:
            return _verdict(exact)
        assets = _assets(title)
        ends = _segments(title)
        words = _words(_clean(title))
        if not words:
            return Match(NONE)
        if assets:
            scored = self._rank(lambda n: _score_asset(words, assets, n))
            if not scored and len(ends) >= 2:
                # "Weißenfels – Zeitz Bahnhöfe": stations along a route project.
                scored = [(s * 0.7, c) for s, c in self._rank(lambda n: _score_route(ends, n))]
            return _verdict(scored, lines_only=True)
        if len(ends) >= 2:
            scored = self._rank(lambda n: _score_route(ends, n))
        else:
            scored = self._rank(lambda n: _score_proper_name(words, n))
        return _verdict(scored)

    def _rank(self, score) -> list[tuple[float, _Candidate]]:
        ranked = []
        for candidate in self._candidates:
            best = max(score(n) for n in candidate.names)
            if best > 0:
                ranked.append((best, candidate))
        # Best score first; among equals the line project before its parts.
        ranked.sort(key=lambda x: (-x[0], x[1].is_subproject, x[1].name_length, x[1].id))
        return ranked


def _overlap(a: frozenset[str], b: frozenset[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def _score_asset(words: frozenset[str], assets: set[str], name: _Name) -> float:
    # A station named inside a route ("… Duisburg Hbf – Dortmund") is no station project.
    if len(name.ends) >= 2 and "station" in assets:
        return 0.0
    if not assets & name.assets or not words <= name.words:
        return 0.0
    return 0.5 + 0.5 * _overlap(words, name.words)


def _score_route(ends: list[frozenset[str]], name: _Name) -> float:
    first, last = ends[0], ends[-1]
    if name.assets or not (first <= name.words and last <= name.words):
        return 0.0
    if len(name.ends) >= 2:
        outer = {name.ends[0], name.ends[-1]}
        if outer == {first, last}:
            return 1.0
    every = frozenset().union(*ends)
    return 0.4 + 0.5 * _overlap(every, name.words)


def _score_proper_name(words: frozenset[str], name: _Name) -> float:
    if not words <= name.words:
        return 0.0
    return 0.4 + 0.6 * _overlap(words, name.words)


def _verdict(scored: list[tuple[float, _Candidate]], *, lines_only: bool = False) -> Match:
    if not scored:
        return Match(NONE)
    ids = [c.id for _, c in scored[:_MAX_CANDIDATES]]
    best_score, best = scored[0]
    rivals = [
        c for s, c in scored[1:] if best_score - s < 0.1 and c.is_subproject == best.is_subproject
    ]
    # A single station or bridge is never confirmed in bulk onto a part of a
    # larger project: "Hannover Hauptbahnhof" is not one of its "Teilmaßnahmen".
    if best_score >= 0.85 and not rivals and not (lines_only and best.is_subproject):
        return Match(SURE, ids)
    return Match(CHECK, ids)
