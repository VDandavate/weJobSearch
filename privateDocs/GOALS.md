# Goal Baseline

Baselined 2026-12-13 (clean-slate protocol amended same day; G5 amended 2026-12-13 for engine/data repo roles and traceability mechanics). This file is the owner-approved statement of what this
system is for. It outranks convenience: when a feature request conflicts with
a goal below, the goal wins until the owner amends this file first.

## The five goals

- **G1 — Resume versioning.** Keep one approved baseline; tailor per
  application on its own branch; promote a new baseline only by explicit
  owner approval and integration into `main`; archive finished applications
  recoverably (tag before delete).
- **G2 — Consistent formatting, as today.** Every package looks like the
  approved master: same typography, spacing, date format, and bullets,
  enforced by `scripts/checkPackage.py`, not by memory.
- **G3 — Smart search and tracking.** Find openings the way
  `docs/JobSearch.md` describes, a little smarter than manual browsing:
  tracker-check-first, deduplicate by requisition, rank by recountable
  match %, name what needs verification, and keep the tracker authoritative.
- **G4 — Simple and manageable.** Few files, few scripts, docs an agent can
  read in one sitting. Every added mechanism must pay for its complexity
  against G1–G3 or it does not ship.
- **G5 — Code and data in independent repos.** The engine repo (this repo,
  weJobSearch) holds tooling code only — no personal data in scripts, tests,
  or commits. The user-data repo (a separate private repo, Resume-style)
  holds profile, tracker, applications, and approved resumes. Scripts run
  from inside the data-repo working tree. The script allowlist grows only
  per-spec, each addition with a traceability-row update.

**Priority rule:** Simplicity and accessibility are the top priority.
When goals conflict, G4 wins ties and gates scope: a feature that makes
the system harder to understand or use must prove it is required by
G1–G3/G5 **and** that no simpler form exists. Simple for everyone beats
clever for someone.

## Alignment rule

Every feature, script, workflow step, and document in this system must trace
to at least one goal above. No goal, no build: if a change cannot name its
goal(s), stop and ask the owner instead of adding it. When a change serves a
goal, say which one(s) in the commit message (for example `goals: G3`).
Traceability table updates land with the unit locally (`privateDocs/` is
gitignored in the engine repo) and are shown to the owner at unit review,
until this file is tracked in the engine repo.

## Traceability

| Goal | Capability | Where it lives today | Enforced by |
|---|---|---|---|
| G1 | Baseline snapshot + pin compare | `scripts/resolveBaseline.py`, `master/ApprovedBaselines.json` | Snapshot mismatch refuses drafting |
| G1 | Branch per application, tag-before-delete archive | Git branches, `.worktrees/<branch>`, `applied/<id>` tags | `docs/ApplicationWorkflow.md` |
| G2 | Formatting guardrails (dates, bullets, role style, spacing, pages) | `AGENTS.md`, `scripts/checkPackage.py` (10 checks); expected look values from seeker settings (PerSeekerSettingsSpec Unit 3) | `checkPackage.py` exit code + gate in the workflow |
| G3 | Tracker-first check, match %, customization verdict, needs-verification, coverage | `docs/JobSearch.md`, `userProfile/JobApplicationTracker.md`; tracker columns/status/fit words from seeker settings (PerSeekerSettingsSpec Unit 2) | Agent workflow; tracker on `main` is authoritative |
| G3 | Answers + JD captures linked from the tracker | `userProfile/answers/`, `userProfile/jobDescriptions/` | Workflow steps 2 and 6 |
| G4 | Small script allowlist, one test command | `scripts/` (allowlist grows per spec; Unit 1: 4 copied scripts), `tests/`; per-seeker settings reader `scripts/seekerSettings.py`, folder/tracker and look wiring, and worked example `docs/jobSearchSettings.example.yaml` (PerSeekerSettingsSpec Units 1–3 and 5) | `python3 -m unittest discover -s tests`; `tests/testSeekerSettings.py`; buried-literal audit `tests/testSeekerSettingsAudit.py` (PerSeekerSettingsSpec Unit 4) |
| G5 | Engine/data repo separation | This repo = code only; user-data repo separate (Resume-style) | Owner review; no personal data in engine repo |

## Clean-slate protocol (owner decision, 2026-12-13)

The weJobSearch codebase will not be used moving ahead and will be deleted.
This Resume workspace is the reference implementation. The planned grafts
below are **reimplemented from their behavioral descriptions**, never ported
from weJobSearch code. weJobSearch survives only as documents in
`/Users/vdandavate/tools/backups/weJobSearchFutureDocs/`, kept as historical
record only. New work must not depend on it in any way — no code, no runtime,
no requirement traced to legacy documents as authority. The Resume workspace
(docs + scripts) is the reference implementation, preserved so what we have
there is not lost.

## Planned grafts from weJobSearch (not yet in this system)

Approved direction, recorded so deletion of weJobSearch does not lose them.
Each graft is a clean reimplementation against the behavior, not a code port:

1. **Dedup by requisition identity in code** — same requisition under a changed
   title/URL is one posting; different requisitions stay distinct. (G3)
2. **Config-driven fit filtering** — salary floor, clearance, location, and
   staffing rules evaluated from a structured preferences file, stored on the
   record. (G3)
3. **Stored match % / counted / uncounted / verdict numbers** on tracker or
   run records, so ranking is recountable next session. (G3)
4. **Claim grounding for tailored text** — generated resume claims verified
   against the approved profile before a package is presented. (G1, G2)

Each graft lands only with a test and a traceability-row update (G4).

## Amending this baseline

Only the owner amends these goals. An amendment is its own commit
(`goals: amend G<n> — <reason>`), updates the traceability table, and
re-dates the baseline line above. Features never amend goals implicitly:
if work drifts from this file, fix the work or amend the file — never both
silently.
