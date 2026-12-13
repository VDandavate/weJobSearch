# weJobSearch (clean slate)

Read `privateDocs/GOALS.md` and `privateDocs/FEATURES.md` before any work.
If either is missing, stop and ask — do not improvise rules.

- **Goal alignment:** every change traces to a numbered goal (G1–G5) and
  says so in its commit message (`goals: G<n>`); update traceability in the
  same commit. No goal, no build. Simplicity/accessibility is the top
  priority and wins ties (see GOALS.md).
- **Ask, don't assume locations:** if a location the owner has not
  explicitly confirmed is needed — above all the documents (data) repo —
  stop and ask. Never guess from old folder names, backups, or earlier
  tentative suggestions. Engine and documents are separate repos; the
  documents repo path is the owner's to name.
- **Reference, not foundation:** the former Resume reference
  implementation's behavior is preserved in the scripts copied into
  `scripts/` here. That old workspace is being deleted by the owner: do
  not use it, refer to it as a location, or treat it as the documents
  repo. Legacy weJobSearch documents in
  `/Users/vdandavate/tools/backups/weJobSearchFutureDocs/` are historical
  record only — new work must not depend on them in any way (no code, no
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
