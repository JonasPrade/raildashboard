#!/usr/bin/env python3
"""PostToolUse-Hook: nach dem Anlegen eines PRs den Auto-Merge-Auftrag einspeisen.

Dass dieses Skript in `.claude/settings.json` eines Repos eingetragen ist, ist die
Freischaltung: Nur Repos, in denen allein Jonas entwickelt, tragen es. Der Hook
handelt nicht selbst, er gibt Claude den Auftrag — CI abwarten, Fehler beheben,
mergen — als Kontext mit, sobald der PR existiert.
"""

import json
import re
import subprocess
import sys

AUFTRAG = """\
Auto-Merge ist in diesem Repository eingeschaltet (`.claude/settings.json`), \
PR {pr} ist gerade entstanden. Das ist Jonas' dauerhafter Auftrag, ohne Rückfrage:

1. `subscribe_pr_activity` für {owner}/{repo}#{nummer} aufrufen und auf die \
CI-Ereignisse warten — nicht mit `sleep` pollen.
2. Wird die CI rot: Ursache aus dem Job-Log finden — nur den Ausschnitt um den \
Fehler lesen, nicht das ganze Log. Nur wenn nötig lokal nachstellen, zuerst gezielt \
(einzelne pytest-/Vitest-Datei oder `make test-local`), das volle `make test` nur, \
wenn der Fehler sonst nicht auftritt; Ausgabe immer in eine Datei umleiten und nur \
das Ende lesen. Beheben, pushen. So lange \
wiederholen, bis die CI auf dem aktuellen Head grün ist. Nie einen Test \
überspringen oder abschalten.
3. Ist die CI grün, gibt es keinen Merge-Konflikt und keinen offenen \
Review-Thread: den PR mit `merge_pull_request` als Merge-Commit \
(`merge_method: merge`) zusammenführen, danach `unsubscribe_pr_activity`.

Nicht mergen, sondern grün melden und anhalten, wenn das Issue eine manuelle \
Verifikation braucht (Workflow-Status „Needs User Test").
"""

# Branch Protection gibt es hier nicht; der Hook ist die einzige Schranke vor dem
# Auto-Merge. Er vergibt den Auftrag deshalb nur für PRs aus dem eigenen Repo auf
# `claude/`-Branches, die nichts an Pipeline, Hooks, Deploy oder Agenten-Regeln ändern.
# Wer das trotzdem ändert, mergt von Hand. Kann der Hook den PR nicht prüfen, gibt es
# keinen Auftrag.
BRANCH_PREFIX = "claude/"
PROTECTED_PATHS = (
    ".github/",
    ".claude/",
    "deploy/",
    "CLAUDE.md",
    "AGENT.md",
    "DEPLOY.md",
    "Makefile",
    "docker-bake.hcl",
    "compose.yaml",
    "compose.override.yaml",
)

KEIN_AUFTRAG = """\
Auto-Merge gilt für PR {pr} nicht: {grund}. Das ist kein Fehler. Nicht selbst \
mergen; CI-Fehler dürfen behoben werden, den Merge macht Jonas von Hand.
"""


def gh_api(pfad: str) -> object:
    ausgabe = subprocess.run(
        ["gh", "api", pfad],
        check=True, capture_output=True, text=True, timeout=30,
    ).stdout
    return json.loads(ausgabe)


def pruefe_pr(owner: str, repo: str, nummer: str, api=gh_api) -> str | None:
    """None, wenn der PR für Auto-Merge zulässig ist, sonst der Grund."""
    try:
        pr = api(f"repos/{owner}/{repo}/pulls/{nummer}")
        if pr["head"]["repo"] is None or pr["head"]["repo"]["full_name"] != pr["base"]["repo"]["full_name"]:
            return "der Branch liegt nicht in diesem Repository (Fork)"
        if not pr["head"]["ref"].startswith(BRANCH_PREFIX):
            return f"der Branch beginnt nicht mit `{BRANCH_PREFIX}`"
        seite = 1
        while True:
            dateien = api(f"repos/{owner}/{repo}/pulls/{nummer}/files?per_page=100&page={seite}")
            for datei in dateien:
                for name in (datei["filename"], datei.get("previous_filename") or ""):
                    if name.startswith(PROTECTED_PATHS):
                        return f"der PR ändert eine geschützte Datei (`{name}`)"
            if len(dateien) < 100:
                return None
            seite += 1
    except Exception as fehler:  # fail closed: ohne Prüfung kein Auftrag
        return f"der PR ließ sich nicht prüfen ({type(fehler).__name__})"


def main() -> None:
    ereignis = json.load(sys.stdin)
    eingabe = json.dumps(ereignis.get("tool_input", {}))
    if ereignis.get("tool_name") == "Bash" and "gh pr create" not in eingabe:
        return
    if re.search(r'"draft": true|--draft', eingabe):
        return
    treffer = re.search(
        r"github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)",
        json.dumps(ereignis.get("tool_response", "")),
    )
    if not treffer:
        return
    owner, repo, nummer = treffer.groups()
    pr = f"https://github.com/{owner}/{repo}/pull/{nummer}"
    grund = pruefe_pr(owner, repo, nummer)
    if grund is None:
        kontext = AUFTRAG.format(pr=pr, owner=owner, repo=repo, nummer=nummer)
    else:
        kontext = KEIN_AUFTRAG.format(pr=pr, grund=grund)
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": kontext,
        }
    }))


if __name__ == "__main__":
    main()
