"""Find an application package in active worktrees or print its proposed path."""

import argparse
import json
from pathlib import Path
import subprocess

from resolveBaseline import git
from seekerSettings import loadSettings


def layoutSegments(settings):
    return Path(settings["applicationsDir"]).parts


def packagePath(worktree, applicationId, settings=None):
    settings = loadSettings() if settings is None else settings
    packageLayout = layoutSegments(settings)
    candidate = worktree
    for segment in (*packageLayout, applicationId):
        candidate /= segment
        if candidate.is_symlink() or (candidate.exists() and not candidate.is_dir()):
            raise ValueError(f"Package path contains a link or a non-directory entry: {candidate}")
        if not candidate.exists():
            break
    return worktree.joinpath(*packageLayout, applicationId)


def packageInfo(kind, path, root):
    return {"kind": kind, "path": str(path), "worktree": str(root)}


def branchName(ref):
    if ref.startswith("refs/heads/"):
        return ref[len("refs/heads/"):]
    if ref.startswith("refs/remotes/"):
        rest = ref[len("refs/remotes/"):]
        return rest.split("/", 1)[1] if "/" in rest else rest
    return None


def branchMatches(applicationId, settings=None):
    """Return packages that exist on a branch tip but in no worktree."""
    settings = loadSettings() if settings is None else settings
    matches = {}
    try:
        refs = git("for-each-ref", "--format=%(refname)", "refs/heads", "refs/remotes").split()
    except subprocess.CalledProcessError:
        return []
    path = "/".join((*layoutSegments(settings), applicationId))
    for ref in refs:
        name = branchName(ref)
        if not name or name == "HEAD":
            continue
        try:
            git("cat-file", "-e", f"{ref}:{path}")
        except subprocess.CalledProcessError:
            continue
        # A local branch and its remote mirror share a normalized name and
        # collapse; distinct branches with the same path stay separate keys.
        matches.setdefault((name, path), {"kind": "current", "path": path, "branch": ref})
    return list(matches.values())


def locate(applicationId, settings=None):
    settings = loadSettings() if settings is None else settings
    if applicationId == ".." or "\x00" in applicationId or Path(applicationId).parts != (applicationId,):
        raise ValueError("Use an application ID that is a single directory name.")
    root = Path(git("rev-parse", "--show-toplevel").rstrip("\n")).resolve()
    matches = []
    for record in git("worktree", "list", "--porcelain", "-z").split("\0\0"):
        fields = record.split("\0")
        if not fields[0].startswith("worktree ") or "bare" in fields:
            continue
        worktree = Path(fields[0][len("worktree "):]).resolve()
        if not worktree.is_dir():
            continue
        candidate = packagePath(worktree, applicationId, settings)
        if candidate.is_dir():
            matches.append(packageInfo("current", candidate, worktree))
    if len(matches) > 1:
        locations = ", ".join(match["path"] for match in matches)
        raise ValueError(f"Conflicting package paths. Resolve authoritative ownership: {locations}")
    if matches:
        return matches[0]
    branches = branchMatches(applicationId, settings)
    if len(branches) > 1:
        locations = ", ".join(f'{match["path"]} on {match["branch"]}' for match in branches)
        raise ValueError(f"Conflicting package paths. Resolve authoritative ownership: {locations}")
    if branches:
        return branches[0]
    return packageInfo("new", root.joinpath(*layoutSegments(settings), applicationId), root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", help="path to seeker settings file (default: today's values)")
    parser.add_argument("applicationId")
    args = parser.parse_args()
    try:
        print(json.dumps(locate(args.applicationId, loadSettings(args.settings))))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Application lookup failed: {error}\n")


if __name__ == "__main__":
    main()
