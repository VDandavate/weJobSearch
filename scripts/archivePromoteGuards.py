"""Archive and baseline-promotion guards for the data repo (cwd inside it).

archive: push tag applied/<applicationId> before any branch deletion;
refuses while a worktree has the branch checked out or the push fails,
leaving the branch untouched. promote-check is guard-only: it verifies a
clean tree, a resolvable baseline, a non-self proposed revision, and a
dry-run merge with no conflicts, then reports ready. It performs no merge;
merge and push stay separate owner-approved workflow steps.
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from resolveBaseline import resolve


def git(*args, cwd=None, check=True):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True,
                          text=True, check=check)


def refTip(ref):
    result = git("rev-parse", "--verify", ref, check=False)
    return result.stdout.strip() if result.returncode == 0 else None


def archive(applicationId):
    branchRef = f"refs/heads/{applicationId}"
    tip = refTip(branchRef)
    if tip is None:
        print(json.dumps({"archived": False, "nothingToDelete": True,
                          "applicationId": applicationId}))
        return 0
    worktrees = git("worktree", "list", "--porcelain").stdout
    if f"branch {branchRef}" in worktrees:
        raise ValueError(f"branch {applicationId} is checked out in a worktree; "
                         "remove that worktree first")
    tag = f"applied/{applicationId}"
    tagRef = f"refs/tags/{tag}"
    existingTag = refTip(tagRef)
    if existingTag is not None and existingTag != tip:
        raise ValueError(f"tag {tag} already exists at a different commit")
    if existingTag is None:
        git("tag", tag, tip)
    git("push", "origin", tagRef)
    remoteBranch = git("ls-remote", "--exit-code", "origin", branchRef, check=False)
    if remoteBranch.returncode == 0:
        git("push", "origin", f":{branchRef}")
    git("branch", "-D", applicationId)
    print(json.dumps({"archived": True, "tag": tag, "applicationId": applicationId}))
    return 0


def promoteCheck(applicationId, proposedRev):
    if git("status", "--porcelain").stdout.strip():
        raise ValueError("working tree is dirty; commit or stash before promotion")
    try:
        baseline = resolve()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        raise ValueError(f"unknown baseline: {error}")
    currentBaselineRev = baseline["revision"]
    proposed = proposedRev or refTip(f"refs/heads/{applicationId}")
    if proposed is None:
        raise ValueError(f"unknown proposed revision for {applicationId}")
    if proposed == currentBaselineRev:
        raise ValueError("proposed revision is already the main baseline revision (self/no-op)")

    tmp = Path(tempfile.mkdtemp())
    try:
        git("worktree", "add", "--detach", "-q", str(tmp), "main")
        try:
            merge = git("-C", str(tmp), "merge", "--no-commit", "--no-ff",
                        proposed, check=False)
        finally:
            git("worktree", "remove", "--force", str(tmp), check=False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if merge.returncode != 0:
        raise ValueError("merge would conflict (dry-run check only; refs unchanged)")
    print(json.dumps({"ready": True, "applicationId": applicationId,
                      "proposedRevision": proposed,
                      "baselineRevision": currentBaselineRev}))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    archiveParser = sub.add_parser("archive")
    archiveParser.add_argument("applicationId")
    promoteParser = sub.add_parser("promote-check")
    promoteParser.add_argument("applicationId")
    promoteParser.add_argument("--proposed-rev")
    args = parser.parse_args()
    try:
        if args.command == "archive":
            return archive(args.applicationId)
        return promoteCheck(args.applicationId, args.proposed_rev)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", "") or str(error)
        print(f"Refused: {detail.strip()}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
