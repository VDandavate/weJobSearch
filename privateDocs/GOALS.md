# Goal Baseline

Baselined 2026-12-13 (G5 amended 2026-12-13 for engine/documents repo roles and traceability mechanics; traceability corrected 2026-12-13 to match the built engine). This file is the owner-approved statement of what this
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
  `docs/AgentWorkflow.md` describes, a little smarter than manual browsing:
  tracker-check-first, deduplicate by requisition, rank by recountable
  match %, name what needs verification, and keep the tracker authoritative.
- **G4 — Simple and manageable.** Few files, few scripts, docs an agent can
  read in one sitting. Every added mechanism must pay for its complexity
  against G1–G3 or it does not ship.
- **G5 — Code and data in independent repos.** The engine repo (this repo,
  weJobSearch) holds tooling code only — no personal data in scripts, tests,
  or commits. The documents repo (a separate private repo, at a path
  local to each owner) holds profile, tracker, applications, and
  approved resumes. Scripts run
  from inside the documents-repo working tree. The script allowlist grows only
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
Traceability table updates land with the unit in this file, which is
tracked in the engine repo (`privateDocs/` stays gitignored for other
local files).

## Traceability

| Goal | Capability | Where it lives today | Enforced by |
|---|---|---|---|
| G1 | Baseline snapshot + pin compare | `scripts/resolveBaseline.py`, `master/ApprovedBaselines.json` | Snapshot mismatch refuses drafting |
| G1 | Branch per application, tag-before-delete archive | Git branches, `.worktrees/<branch>`, `applied/<id>` tags, `scripts/locateApplication.py`, `scripts/archivePromoteGuards.py` | Tag push before branch delete; locate-before-create; `docs/AgentWorkflow.md` steps 5, 8, 10 |
| G1, G2 | Claim grounding for tailored text | `scripts/claimGroundingCheck.py` | Invented numbers/employers/credentials refuse; owner visual review is the final gate |
| G2 | Formatting guardrails (dates, bullets, role style, spacing, pages) | `AGENTS.md`, `scripts/checkPackage.py` (10 checks); expected look values from seeker settings (PerSeekerSettingsSpec Unit 3) | `checkPackage.py` exit code + gate in the workflow |
| G3 | Already-applied check by requisition, fit filter, stored required-only match %, customization verdict, deterministic search response, needs-your-check | `scripts/trackerPrecheck.py`, `scripts/structuredPreferencesFitFilter.py`, `scripts/storedMatchRecord.py`, `scripts/formatSearchResponse.py`, `scripts/funnelSummary.py`; tracker in the documents repo (`userProfile/JobApplicationTracker.md`); tracker/search columns and status/fit words from seeker settings (`SearchResponseFormatSpec`) | `docs/AgentWorkflow.md` steps 1–3, 9; tracker on `main` is authoritative |
| G3 | Answers + JD captures linked from the tracker | `userProfile/answers/`, `userProfile/jobDescriptions/` in the documents repo; `scripts/structuredAnswersHeader.py`, `scripts/jdCaptureWriter.py` | Workflow steps 2, 4, 6 |
| G4 | Small script allowlist, one test command | `scripts/` (16 scripts: 4 keepers, 10 grafts, `scripts/seekerSettings.py`, `scripts/formatSearchResponse.py`; allowlist grows per spec), `tests/`; worked example `docs/jobSearchSettings.example.yaml` (PerSeekerSettingsSpec Units 1–3 and 5; SearchResponseFormatSpec) | `python3 -m unittest discover -s tests`; `tests/testSeekerSettings.py`; `tests/testFormatSearchResponse.py`; buried-literal audit `tests/testSeekerSettingsAudit.py` (PerSeekerSettingsSpec Unit 4) |
| G5 | Engine/documents repo separation | This repo = code only; documents repo separate (at a path local to each owner) | Owner review; no personal data in engine repo |

## Graft origin

The grafts below were clean reimplementations from behavioral
descriptions, never ported from prior code. Their behavior lives in the
scripts and tests named here; no outside copy is an authority.

## Grafts (built)

All four below are built, each with a test and a traceability-row update (G4):

1. **Dedup by requisition identity in code** — same requisition under a changed
   title/URL is one posting; different requisitions stay distinct. (G3)
   Built: `scripts/trackerPrecheck.py`.
2. **Config-driven fit filtering** — salary floor, clearance, location, and
   staffing rules evaluated from a structured preferences file, stored on the
   record. (G3) Built: `scripts/structuredPreferencesFitFilter.py`; salary is
   a soft signal (needs your check), never a hard rejection. Clearance
   treatment (soft/hard, default hard) is a per-seeker preference in the
   structured preferences file (PreferencesHarmonizationSpec, owner
   decision 2026-12-14).
3. **Stored required-only match % / tagged items / verdict numbers** on tracker or
   run records, so ranking is recountable next session. (G3)
   Built: `scripts/storedMatchRecord.py` — required-only Fit % from
   tagged items (kind, status, evidence), preferred/core reported
   separately, legacy blended % retained for comparison.
4. **Claim grounding for tailored text** — generated resume claims verified
   against the approved profile before a package is presented. (G1, G2)
   Built: `scripts/claimGroundingCheck.py`.

## Amending this baseline

Only the owner amends these goals. An amendment is its own commit
(`goals: amend G<n> — <reason>`), updates the traceability table, and
re-dates the baseline line above. Features never amend goals implicitly:
if work drifts from this file, fix the work or amend the file — never both
silently.
