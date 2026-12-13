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

TRACKER_REL = "userProfile/JobApplicationTracker.md"
JD_DIR = "userProfile/jobDescriptions"
REUSABLE_REL = "userProfile/answers/reusable.md"


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True)


def slug(employer, title):
    words = re.findall(r"[A-Za-z0-9]+", f"{employer} {title}")
    if not words:
        raise ValueError("cannot derive application slug from employer/title")
    return words[0].lower() + "".join(word.capitalize() for word in words[1:])


def appendTrackerRow(trackerPath, rowLine):
    lines = Path(trackerPath).read_text().splitlines()
    tableRows = [i for i, line in enumerate(lines) if line.strip().startswith("|")]
    dataRows = [i for i in tableRows
                if not set(lines[i].replace("|", "").replace("-", "").strip()) <= {""}
                and "Employer" not in lines[i]]
    if not dataRows:
        raise ValueError(f"tracker at {trackerPath} has no data rows to append after")
    lines.insert(max(dataRows) + 1, rowLine)
    Path(trackerPath).write_text("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="JSON handoff input (employer/title/roleUrl/requisition/captureDate/jd)")
    parser.add_argument("--commit", action="store_true",
                        help="create the commit (owner approval already given)")
    args = parser.parse_args()
    try:
        with open(args.input) as handle:
            payload = json.load(handle)
        for field in ("employer", "title", "roleUrl", "captureDate", "jd"):
            if not payload.get(field):
                raise ValueError(f"handoff input missing field: {field}")
        baseline = resolve()
        jdText = renderCapture(payload["jd"])

        jdRel = f"{JD_DIR}/{slug(payload['employer'], payload['title'])}.md"
        jdPath = Path(jdRel)

        requisition = payload.get("requisition") or "Unverified"
        rowLine = (f"| {payload['employer']} | [{payload['title']}]"
                   f"({payload['roleUrl']}) | {requisition} "
                   f"| Lead | {payload['captureDate']} | None | Unverified |")
        trackerOriginal = Path(TRACKER_REL).read_text()
        appendTrackerRow(TRACKER_REL, rowLine)
        try:
            jdPath.parent.mkdir(parents=True, exist_ok=True)
            jdPath.write_text(jdText)
        except OSError:
            Path(TRACKER_REL).write_text(trackerOriginal)
            raise
        git("add", "--", jdRel, TRACKER_REL)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Handoff refused: {error}", file=sys.stderr)
        return 2

    diff = git("diff", "--cached").stdout
    print(diff, file=sys.stderr)
    committed = False
    if args.commit:
        try:
            git("commit", "-m", f"handoff: Lead row + JD capture ({payload['employer']})")
            committed = True
        except subprocess.CalledProcessError as error:
            print(f"Handoff commit failed: {error.stderr}", file=sys.stderr)
            return 2

    reusablePath = Path(REUSABLE_REL)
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
