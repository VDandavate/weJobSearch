"""Resolve baseline source paths from one committed snapshot of local main."""

import argparse
import json
from pathlib import PurePosixPath
import subprocess

from seekerSettings import loadSettings
sourceKeys = ("word", "pdf", "careerNarrative", "changeHistory")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def committedBlob(revision, path):
    if not isinstance(path, str) or not path or "\x00" in path:
        return None
    source = PurePosixPath(path)
    if source.is_absolute() or ".." in source.parts or source.as_posix() != path:
        return None
    entry = git("ls-tree", "--full-tree", "-z", revision, "--", f":(literal){path}")
    if entry.startswith(("100644 blob ", "100755 blob ")):
        return entry.split("\t", 1)[0].split()[2]
    return None


def resolve(revision=None, settings=None):
    settings = loadSettings() if settings is None else settings
    registryPath = settings["baselineRegistryPath"]
    if revision is None:
        try:
            revision = git("rev-parse", "--verify", "refs/heads/main^{commit}").strip()
        except subprocess.CalledProcessError as error:
            raise ValueError("Local main is unavailable. Restore it before resolving the baseline.") from error

    if not committedBlob(revision, registryPath):
        raise ValueError(f"Add the owner baseline definition at {registryPath} on local main.")
    try:
        registry = json.loads(git("show", f"{revision}:{registryPath}"))
        reference = registry["reference"]
        definition = registry["sources"]
        if not isinstance(reference, str) or not reference.strip() or not isinstance(definition, dict):
            raise ValueError
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Set one owner reference and its sources in {registryPath} on local main.") from error

    sources = {}
    sourceBlobs = {}
    for key in sourceKeys:
        path = definition.get(key)
        blob = committedBlob(revision, path)
        if blob is None:
            raise ValueError(f"Fix the {key} source {path!r} for {reference!r} on local main.")
        sources[key] = path
        sourceBlobs[key] = blob
    return {"reference": reference, "revision": revision,
            "sources": sources, "sourceBlobs": sourceBlobs}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", help="path to seeker settings file (default: today's values)")
    args = parser.parse_args()
    try:
        print(json.dumps(resolve(settings=loadSettings(args.settings))))
    except (ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Baseline resolution failed: {error}\n")
