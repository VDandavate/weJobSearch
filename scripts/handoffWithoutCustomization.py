"""No-customization handoff: JD capture + Lead tracker row, one staged pair.

Writes the JD capture (Unit 5 rendering) and appends a Lead tracker row,
stages exactly those two paths, and prints the diff. The commit is created
only with --commit, run after the owner has seen the diff and approved in
the same session. Returns baseline PDF path + revision (Unit 1) and reusable
answers. Creates no branch or package. Initial row Sent: None; Sent:
master@<rev> is set only on confirmed submission (owner workflow step).
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from jdCaptureWriter import renderCapture
from resolveBaseline import resolve
from seekerSettings import loadSettings


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True)


def slug(employer, title):
    words = re.findall(r"[A-Za-z0-9]+", f"{employer} {title}")
    if not words:
        raise ValueError("cannot derive application slug from employer/title")
    return words[0].lower() + "".join(word.capitalize() for word in words[1:])


def appendTrackerRow(trackerPath, rowLine, settings=None):
    settings = loadSettings() if settings is None else settings
    employerColumn = settings["employerColumn"]
    lines = Path(trackerPath).read_text().splitlines()
    headerIndex = next((i for i, line in enumerate(lines)
                        if line.strip().startswith("|") and employerColumn in line),
                       None)
    required = [settings[key] for key in (
        "employerColumn", "roleColumn", "requisitionColumn", "statusColumn",
        "lastUpdatedColumn", "fitColumn")]
    headerCells = [] if headerIndex is None else [
        cell.strip() for cell in lines[headerIndex].strip().strip("|").split("|")]
    missing = [column for column in required if column not in headerCells]
    if missing:
        raise ValueError(
            f"tracker missing required column(s): {', '.join(missing)}")
    tableRows = [i for i, line in enumerate(lines) if line.strip().startswith("|")]
    dataRows = [i for i in tableRows
                if not set(lines[i].replace("|", "").replace("-", "").strip()) <= {""}
                and employerColumn not in lines[i]]
    if not dataRows:
        raise ValueError(f"tracker at {trackerPath} has no data rows to append after")
    lines.insert(max(dataRows) + 1, rowLine)
    Path(trackerPath).write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON handoff input (employer/title/roleUrl/requisition/captureDate/jd)")
    parser.add_argument("--commit", action="store_true",
                        help="create the commit (owner approval already given)")
    parser.add_argument("--settings", help="path to seeker settings file (default: today's values)")
    args = parser.parse_args()
    try:
        settings = loadSettings(args.settings)
        trackerPath = settings["trackerPath"]
        with open(args.input) as handle:
            payload = json.load(handle)
        for field in ("employer", "title", "roleUrl", "captureDate", "jd"):
            if not payload.get(field):
                raise ValueError(f"handoff input missing field: {field}")
        baseline = resolve(settings=settings)
        jdText = renderCapture(payload["jd"], settings)

        jdRel = f"{settings['jobDescriptionsDir']}/{slug(payload['employer'], payload['title'])}.md"
        jdPath = Path(jdRel)

        requisition = payload.get("requisition") or settings["unverifiedWord"]
        rowLine = (f"| {payload['employer']} | [{payload['title']}]"
                   f"({payload['roleUrl']}) | {requisition} "
                   f"| {settings['leadStatus']} | {payload['captureDate']} "
                   f"| {settings['sentNoneWord']} | {settings['unverifiedWord']} |")
        trackerOriginal = Path(trackerPath).read_text()
        appendTrackerRow(trackerPath, rowLine, settings)
        try:
            jdPath.parent.mkdir(parents=True, exist_ok=True)
            jdPath.write_text(jdText)
        except OSError:
            Path(trackerPath).write_text(trackerOriginal)
            raise
        git("add", "--", jdRel, trackerPath)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Handoff refused: {error}", file=sys.stderr)
        return 2

    diff = git("diff", "--cached").stdout
    print(diff, file=sys.stderr)
    committed = False
    if args.commit:
        try:
            git("commit", "-m", f"handoff: {settings['leadStatus']} row + JD capture ({payload['employer']})")
            committed = True
        except subprocess.CalledProcessError as error:
            print(f"Handoff commit failed: {error.stderr}", file=sys.stderr)
            return 2

    reusablePath = Path(settings["reusableAnswersPath"])
    reusable = []
    if reusablePath.is_file():
        reusable = [line.strip() for line in reusablePath.read_text().splitlines() if line.strip()]

    print(json.dumps({
        "jdPath": jdRel,
        "baselinePdf": baseline["sources"]["pdf"],
        "baselineRevision": baseline["revision"],
        "reusableAnswers": reusable,
        "committed": committed,
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
