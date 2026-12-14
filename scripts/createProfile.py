"""Maintain the single reviewed job-search profile and its ignored draft."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

from resolveBaseline import git, resolve
from seekerSettings import loadSettings

headings = ("Baseline", "Target work and title variants", "Evidence of fit",
            "Firm filters", "Preferences")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def syncDirectory(path):
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def atomicWrite(path, data, scratch):
    with tempfile.NamedTemporaryFile(dir=scratch, delete=False) as temporary:
        temporaryPath = Path(temporary.name)
        try:
            temporary.write(data)
            temporary.flush()
            os.fsync(temporary.fileno())
            temporary.close()
            os.replace(temporaryPath, path)
            syncDirectory(path.parent)
            if scratch != path.parent:
                syncDirectory(scratch)
        finally:
            temporaryPath.unlink(missing_ok=True)


def readRegular(path):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"{path.name} must be a regular file.")
    return path.read_bytes() if path.exists() else None


def parseProfile(data):
    sections = {}
    pieces = re.split(r"^## +([^\n]+)\n", data.decode().replace("\r\n", "\n"), flags=re.MULTILINE)
    for heading, body in zip(pieces[1::2], pieces[2::2]):
        if heading in sections:
            raise ValueError(f"Duplicate profile heading: {heading}.")
        sections[heading] = body.strip()
    for heading in headings:
        if not sections.get(heading):
            raise ValueError(f"Complete the required profile field {heading}.")
    baseline = re.fullmatch(r"- Reference: ([^\n]+)\n- Revision: ([a-f0-9]{40}|[a-f0-9]{64})",
                            sections["Baseline"])
    if baseline is None:
        raise ValueError("Baseline requires a reference and full revision.")
    return sections, baseline.groups()


@contextmanager
def profileLock(settings=None):
    settings = loadSettings() if settings is None else settings
    root = Path(git("rev-parse", "--show-toplevel").strip())
    folder = root / settings["profileDir"]
    scratch = root / settings["profileDraftsDir"]
    for directory in (folder, scratch):
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise ValueError(f"{directory.name} must be a regular directory.")
        try:
            directory.mkdir()
        except FileExistsError:
            if directory.is_symlink() or not directory.is_dir():
                raise ValueError(f"{directory.name} must be a regular directory.")
        else:
            syncDirectory(directory.parent)
    lock = scratch / "profile.lock"
    with os.fdopen(os.open(lock, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), "r+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield folder / settings["profileFileName"], scratch / "profile.json"


def fileDigest(target):
    contents = readRegular(target)
    return None if contents is None else digest(contents)


def writeDraft(path, state):
    atomicWrite(path, json.dumps(state).encode(), path.parent)


def retire(path, state):
    writeDraft(path, {"version": state["version"], "status": "consumed"})
    path.unlink()
    syncDirectory(path.parent)


def recover(target, path, reconcile=False):
    data = readRegular(path)
    if data is None:
        return None
    state = json.loads(data)
    status = state["status"]
    if status == "consumed":
        return None
    if status == "publishing":
        current = fileDigest(target)
        prior, confirmed = state["base"], state["confirmed"]
        if current == confirmed and prior != confirmed:
            # Establish replacement durability if a previous attempt stopped during sync.
            syncDirectory(target.parent)
            retire(path, state)
            return None
        if current != prior:
            if reconcile:
                return state
            raise ValueError("Reconcile the saved profile and draft before continuing.")
        state["status"] = "pending"
        del state["confirmed"]
        writeDraft(path, state)
    return state


def readAnswer():
    answer = json.load(sys.stdin)
    if not isinstance(answer, dict):
        raise ValueError("Send interview state as a JSON object.")
    return answer


def newDraft(target, state, mode):
    if state is not None:
        raise ValueError("Resume the existing draft.")
    current = readRegular(target)
    if mode in ("update", "refresh") and current is None:
        raise ValueError("Create a reviewed profile before updating it.")
    if mode == "create" and current is not None:
        raise ValueError("A reviewed profile already exists.")
    return {"status": "pending", "mode": mode, "version": uuid.uuid4().hex,
            "base": None if current is None else digest(current), "answer": readAnswer()}


def requireVersion(state, version):
    if state is None:
        raise ValueError("There is no unfinished draft.")
    if state["version"] != version:
        raise ValueError("The draft changed. Resume the latest version.")


def verifyBaseline(markdown, current, state, revision, settings=None):
    sections, (reference, recordedRevision) = parseProfile(markdown)
    if state["mode"] == "update":
        previous, _ = parseProfile(current)
        for heading in ("Baseline", "Evidence of fit"):
            if sections[heading] != previous[heading]:
                raise ValueError(f"Use an evidence refresh to update {heading}.")
        return
    if recordedRevision != revision:
        raise ValueError("The confirmed Markdown and reviewed baseline revision differ.")
    reviewed = resolve(recordedRevision, settings)
    latest = resolve(settings=settings)
    if (reference != reviewed["reference"] or reference != latest["reference"]
            or reviewed["sourceBlobs"] != latest["sourceBlobs"]):
        raise ValueError("Approved evidence sources changed. Revalidate and confirm the draft again.")


def publish(target, path, state, args, settings=None):
    markdown = sys.stdin.buffer.read()
    confirmed = digest(markdown)
    if confirmed != args.confirmed:
        raise ValueError("The Markdown changed after confirmation.")
    current = readRegular(target)
    if state["base"] != (None if current is None else digest(current)):
        raise ValueError("Reconcile the direct edit with the pending draft before saving.")
    verifyBaseline(markdown, current, state, args.revision, settings)
    if confirmed != state["base"]:
        writeDraft(path, {**state, "status": "publishing", "confirmed": confirmed})
        if fileDigest(target) != state["base"]:
            writeDraft(path, state)
            raise ValueError("Reconcile the direct edit with the pending draft before saving.")
        atomicWrite(target, markdown, path.parent)
    retire(path, state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--settings", help="path to seeker settings file (default: today's values)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("start").add_argument("mode", choices=("create", "update", "refresh"))
    commands.add_parser("resume")
    commands.add_parser("checkpoint").add_argument("version")
    reconciliation = commands.add_parser("rebase")
    reconciliation.add_argument("version")
    reconciliation.add_argument("reviewedBase")
    publication = commands.add_parser("publish")
    publication.add_argument("version")
    publication.add_argument("revision")
    publication.add_argument("confirmed")
    args = parser.parse_args()
    try:
        settings = loadSettings(args.settings)
        with profileLock(settings) as (target, path):
            state = recover(target, path, reconcile=args.command == "rebase")
            if args.command == "start":
                state = newDraft(target, state, args.mode)
                writeDraft(path, state)
            elif args.command == "resume":
                if state is None:
                    raise ValueError("There is no unfinished draft.")
            else:
                requireVersion(state, args.version)
                if args.command == "publish":
                    publish(target, path, state, args, settings)
                    print(f"Saved {settings['profileDir']}/{settings['profileFileName']}")
                    return
                state = {**state, "version": uuid.uuid4().hex, "answer": readAnswer()}
                if args.command == "rebase":
                    current = readRegular(target)
                    if state["mode"] == "create" or current is None:
                        raise ValueError("Only an update with a saved profile can be reconciled.")
                    parseProfile(current)
                    currentDigest = digest(current)
                    if currentDigest != args.reviewedBase:
                        raise ValueError("The saved profile changed again. Reconcile the latest edit.")
                    state["base"] = currentDigest
                    state["status"] = "pending"
                    state.pop("confirmed", None)
                writeDraft(path, state)
            print(json.dumps(state))
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Profile maintenance failed: {error}\n")


if __name__ == "__main__":
    main()
