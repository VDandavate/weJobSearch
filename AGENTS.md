# weJobSearch (clean slate)

Read `privateDocs/GOALS.md` and `privateDocs/FEATURES.md` before any work.
These files live in the main (primary) checkout and are not tracked, so a
fresh work copy may not have `FEATURES.md`: run `git worktree list` and
read the missing file from the first (primary) checkout's `privateDocs/`
instead. If it is not there either, stop and ask — do not improvise rules.

- **Goal alignment:** every change traces to a numbered goal (G1–G5) and
  says so in its commit message (`goals: G<n>`). No goal, no build.
  Simplicity/accessibility is the top priority and wins ties (see
  GOALS.md).
- **GOALS.md changes only when goals change:** `privateDocs/GOALS.md`
  is a high-level goals document. Never edit it for implementation
  details — where numbers are shown, file layout, workflow mechanics,
  or a presentation change are not goals changes, even when a goal
  traces the work. Edit it only for a goals amendment (a goal added,
  changed, or removed, with the traceability table updated then), as
  its own commit per GOALS.md "Amending this baseline". If a change
  seems to need a GOALS.md edit and no goal itself is changing, stop
  and ask instead of editing it.
- **Ask, don't assume locations:** if a location the owner has not
  explicitly confirmed is needed — above all the documents repo —
  stop and ask. Never guess from old folder names or earlier
  tentative suggestions. Engine and documents are separate repos; the
  documents repo path is the owner's to name. Check
  `privateDocs/localPaths.md` (local-only, gitignored) before asking;
  if it is missing or stale, ask, then record the confirmed path there.
- **No outside foundation:** behavior lives in `scripts/` and `docs/` here.
  Do not use, refer to, or depend on any external old copy or earlier
  workspace as a location or authority — no code, no
  runtime, no requirement traced to them as authority).
- **Naming:** follow the global agent naming rules
  (`~/.config/opencode/AGENTS.md`, Naming section) — not duplicated here.
  This repo has no naming checker yet; the grill decides if/when one is
  added. Never claim naming compliance without running the repo's checker
  when one exists.
- **Plain words for the owner:** anything shown to the owner — chat
  replies, summaries, run notes — is plain, simple English. No internal
  jargon, ever: no fit "band", no status names like manualReview, no
  "precheck" or "provisional" without plain words. Say "needs your check",
  "already applied, so removed", "match about 75%". Code and on-disk JSON
  may keep their internal names; translate them in everything the owner
  reads. Script names inside commands are fine.
- **No code before spec:** write no production code until a
  grill-ideas-to-specs spec is owner-approved. Ask, don't assume; ask
  clarifications one at a time, with context and a recommendation. Keep
  answers short and simple — no blobs.
- **Gates:** none defined yet. Do not invent gate commands; the approved
  spec names them.
- **Running searches and assessments (not building the engine):** before
  assessing any posting or running any search in a session that starts in
  this repo, read `docs/AgentWorkflow.md` in full first and follow it
  without being reminded — tracker-first, fit filter, stored match, then
  the step-3 table and layer lines in that order. Run scripts from inside
  the documents repo (path in `privateDocs/localPaths.md`); never present
  a prose report instead of the table, never present a draft that has not
  passed `scripts/checkPackage.py`, and never save or commit search
  results (only owner-approved tracker actions are saved).
