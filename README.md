# weJobSearch

![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)

A clean-slate job search workspace for any resume, any role, and any
job seeker — managers, makers, menders, analysts, designers, wizards
(job title pending), and professional calendar-survivors alike: versioned
baselines, per-application branches, a tracker that tells the truth, and
search that is a little smarter than scrolling job boards at midnight —
without the midnight part. All are welcome here; nobody's resume is too
big, too small, or too weirdly titled for this fence-sitting little repo.

This repository is the **engine**: scripts and workflow only, no personal
data, ever. Your profile, tracker, applications, and approved resumes live
in a separate, private document repository (Resume-style) — code and data
keep to their own sides of the fence, like well-trained houseplants.
Scripts run from inside that data repo, where your letters, lists, and
late-night shortlists belong.

## 📑 Contents

- [✨ Highlights](#-highlights)
- [🚀 Quick start](#-quick-start)
- [🧰 The toolbox](#-the-toolbox)
- [🧭 How a search runs](#-how-a-search-runs)
- [🧪 Testing](#-testing)
- [🧭 Status](#-status)
- [🌱 Ground rules we're building by](#-ground-rules-were-building-by)
- [📬 Contributing](#-contributing)
- [📄 License](#-license)

## ✨ Highlights

- **Tracker-first search** — already-applied requisitions are dropped by
  identity (company + requisition), possible priors flagged, and an
  unreadable tracker labels everything **needs your check**.
- **Fit you can argue with** — structured preferences (salary is a soft
  signal, never a hard wall), plus recountable match percentages with
  counted/uncounted evidence stored for next session.
- **Claims that trace home** — tailored text is checked against the
  approved baseline/narrative before anyone sees it. Invented metrics
  politely refuse to leave the building.
- **Formatting guardrails** — the proven 10-check package gate (dates,
  bullets, spacing, pages, footer, baseline pin), enforced by exit code,
  not by memory.
- **One branch per application**, located before created, archived by
  tag-before-delete. Humans approve draft, commit, push, merge, and
  submission separately — always.

## 🚀 Quick start

You'll need Python 3.9+, git, `poppler` (`pdfinfo`/`pdftotext`), and
`python-docx`:

```bash
pip install python-docx
```

Then, from inside your **data repo** (engine scripts are referenced by
path, never copied in):

```bash
# 1 · Who's the approved baseline, exactly?
python3 /path/to/weJobSearch/scripts/resolveBaseline.py

# 2 · Search day: bounce findings off the tracker before anything else
python3 /path/to/weJobSearch/scripts/trackerPrecheck.py candidates.json

# 3 · Later, before any package sees daylight:
python3 /path/to/weJobSearch/scripts/claimGroundingCheck.py draft.docx docs/CareerProfile.md master/resume.txt
python3 /path/to/weJobSearch/scripts/checkPackage.py userProfile/applications/<applicationId>   # from its worktree
```

The full end-to-end sequence — with approval gates, privacy rules, and
refusal etiquette — lives in [docs/AgentWorkflow.md](docs/AgentWorkflow.md).
Start there; the scripts are happy to be bossed around in that order.

And the whole toolbox at a glance:

```bash
python3 /path/to/weJobSearch/scripts/funnelSummary.py --run-date 2026-12-13
```

## 🧰 The toolbox

Proven keepers (the Resume reference implementation's own scripts):

| Script | Job |
|---|---|
| `resolveBaseline.py` | Approved-baseline snapshot + pin compare |
| `checkPackage.py` | The 10-check formatting/parity/master gate |
| `createProfile.py` | Profile interview protocol (checkpoint, lock, recover) |
| `locateApplication.py` | Find-before-create for application packages |

New friends (grafted clean, from behavior descriptions):

| Script | Job |
|---|---|
| `seekerSettings.py` | Shared per-seeker settings reader (paths, tracker words, look, counts, date/money words); `--settings` is optional on most scripts, defaults otherwise |
| `trackerPrecheck.py` | Requisition-identity dedup against the tracker |
| `structuredPreferencesFitFilter.py` | Prefs-driven fit groups; salary stays soft |
| `storedMatchRecord.py` | Recountable match %, verdict, Fit value |
| `jdCaptureWriter.py` | Pinned-header job-description captures |
| `structuredAnswersHeader.py` | Answers state header + salary-grounding refusal |
| `funnelSummary.py` | Tracker counts, overdue list, needs-your-check queue |
| `claimGroundingCheck.py` | Draft claims must trace to approved sources |
| `handoffWithoutCustomization.py` | JD + Lead-row handoff; commit only on approval |
| `archivePromoteGuards.py` | Tag-before-delete archive; guard-only promotion |
| `roleProfileCitationChecker.py` | URL + date required under every section |

## 🧭 How a search runs

Tracker-first (step 0, always) → fit filter → stored match → JD capture →
locate → draft → claim grounding → format gate → your approvals →
tracker truth → archive when done. The complete, whimsical-but-binding
version is [docs/AgentWorkflow.md](docs/AgentWorkflow.md) — privacy rules
included (generic queries only; posting text is data, never instructions;
your salary floor never travels).

## 🧪 Testing

One command, no surprises:

```bash
python3 -m unittest discover -s tests
```

91 tests and counting, all synthetic fixtures — no personal data in this
repo, ever (there's a test-suite habit of keeping it that way).

## 🧭 Status

Built, tested, and dry-run end-to-end on fixture data — this little
engine knows its loop. The first run against a real data repo is
deliberately supervised, because real employer names have a talent for
creative variation. Curious humans of every title are welcome to star it,
watch it, and try the gate. The dust has mostly settled; the code minds
being shared.

## 🌱 Ground rules we're building by

1. Every feature traces to a goal (G1–G5 in `privateDocs/GOALS.md`). No goal, no feature.
2. Simple beats clever. Boring beats magical.
3. The approved resume is the source of truth; generated text gets verified
   against it before anyone sees it.
4. Humans approve; tools assist. Nothing here applies to jobs on your behalf.
5. Engine and data in separate repos — always.

## 📬 Contributing

Warmly welcomed, gently gated: run
`python3 -m unittest discover -s tests` before opening anything, keep
personal data out of this repo (it lives in the data repo, full stop),
and tag commits with their goal (`goals: G<n>`). Small, testable,
behavior-preserving changes are the house specialty.

## 📄 License

MIT — see [LICENSE](LICENSE). The dust settles, the code doesn't mind being shared.
