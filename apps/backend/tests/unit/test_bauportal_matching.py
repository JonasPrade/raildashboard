"""Verdicts of the Bauportal matcher (feature-bauportal-matching.md), DB-free."""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from dashboard_backend.services.bauportal_matching import CHECK, NONE, SURE, BauportalMatcher


@dataclass
class P:
    id: int
    name: str
    aliases: list | None = None
    superior_project_id: int | None = None


PROJECTS = [
    P(1, "ABS Berlin – Dresden"),
    P(2, "1. Baustufe ABS Berlin – Dresden", superior_project_id=1),
    P(3, "Bahnhof Haste"),
    P(4, "Bahnhof Fangschleuse"),
    P(5, "ABS/NBS Karlsruhe - Basel"),
    P(6, "Hochrheinbahn Elektrifizierung (und Ausbau)"),
    P(7, "Hannover Teilmaßnahme Hannover Hbf", superior_project_id=8),
    P(9, "Umschlagbahnhof Duisburg‐Ruhrort Hafen"),
    P(10, "Knoten Falkenberg (1. Teilmaßnahme)"),
]


@pytest.fixture(scope="module")
def matcher():
    return BauportalMatcher(PROJECTS)


@pytest.mark.parametrize(
    ("title", "project_id"),
    [
        ("Berlin – Dresden", 1),  # the line, not its building stage
        ("Karlsruhe – Basel", 5),
        ("Fangschleuse Bahnhof", 4),
    ],
)
def test_clear_matches(matcher, title, project_id):
    match = matcher.match(title)
    assert (match.kind, match.sure_project_id) == (SURE, project_id)


@pytest.mark.parametrize(
    "title",
    [
        "Görlitz Bahnhof",  # another station must not end up at "Bahnhof Haste"
        "Berlin – Rostock",  # one shared end is not the same route
        "Duisburg Hauptbahnhof",  # a freight terminal is not the station
        "Falkenberg (Elster) Durchlässe",  # a culvert is not the junction
        "Uelzen „Bahnhofstraße“ Eisenbahnbrücke",
        "",
    ],
)
def test_no_project(matcher, title):
    assert matcher.match(title).kind == NONE


@pytest.mark.parametrize(
    ("title", "project_id"),
    [("Hochrheinbahn", 6), ("Hannover Hauptbahnhof", 7)],
)
def test_partial_matches_are_left_to_a_person(matcher, title, project_id):
    match = matcher.match(title)
    assert match.kind == CHECK
    assert match.sure_project_id is None
    assert project_id in match.project_ids


def test_aliases_count():
    matcher = BauportalMatcher([P(1, "Projekt 17", aliases=["Wallauer Spange"])])
    assert matcher.match("Wallauer Spange").sure_project_id == 1
