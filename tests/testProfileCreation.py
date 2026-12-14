import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

repository = Path(__file__).resolve().parents[1]
helper = repository / "scripts" / "createProfile.py"


class ProfileMaintenanceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.git("init", "-qb", "main")
        sources = {key: f"fixture/{key}.txt" for key in
                   ("word", "pdf", "careerNarrative", "changeHistory")}
        (self.root / "fixture").mkdir()
        for path in sources.values():
            (self.root / path).write_text("Fictional evidence")
        (self.root / "master").mkdir()
        (self.root / "master/ApprovedBaselines.json").write_text(json.dumps({
            "reference": "fixture", "sources": sources,
        }))
        shutil.copy(repository / ".gitignore", self.root)
        self.commit()
        self.revision = self.git("rev-parse", "main").stdout.strip()
        self.target = self.root / "userProfile/JobSearchProfile.md"
        self.draft = self.root / "userProfile/drafts/profile.json"

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True, check=True)

    def commit(self):
        self.git("add", "--", "fixture", "master", ".gitignore")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid",
                 "commit", "--allow-empty", "-qm", "Fictional baseline")

    def runHelper(self, command, *args, body="", settings=None):
        prefix = []
        if settings is not None:
            prefix = ["--settings", str(settings)]
        return subprocess.run([sys.executable, str(helper), *prefix, command, *args],
                              cwd=self.root, input=body, capture_output=True, text=True)

    def markdown(self, preference="Remote"):
        return (
            "# Job Search Profile\n\n## Baseline\n"
            f"- Reference: fixture\n- Revision: {self.revision}\n\n"
            "## Target work and title variants\n- Program lead\n\n"
            "## Evidence of fit\n- Fictional delivery, source: careerNarrative\n\n"
            "## Firm filters\n- None\n\n"
            f"## Preferences\n- {preference}\n"
        )

    def checkpoint(self, mode="create"):
        result = self.runHelper("start", mode, body='{"nextQuestion": "work model"}')
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)["version"]

    def publish(self, version, markdown, confirmation=None):
        digest = confirmation or hashlib.sha256(markdown.encode()).hexdigest()
        return self.runHelper("publish", version, self.revision, digest, body=markdown)

    def testResumeCheckpointAndPublishAfterUnrelatedCommit(self):
        first = self.checkpoint()
        self.git("check-ignore", "--", str(self.draft))
        self.assertEqual(json.loads(self.runHelper("resume").stdout)["version"], first)
        saved = self.runHelper("checkpoint", first, body='{"nextQuestion": "preferences"}')
        self.assertEqual(saved.returncode, 0, saved.stderr)
        second = json.loads(saved.stdout)["version"]
        self.assertNotEqual(self.runHelper("checkpoint", first, body="{}").returncode, 0)
        self.assertNotEqual(self.runHelper("start", "create", body="{}").returncode, 0)
        self.commit()
        result = self.publish(second, self.markdown())
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.target.read_text(), self.markdown())
        self.assertNotEqual(self.runHelper("resume").returncode, 0)
        self.assertNotEqual(self.runHelper("start", "create", body="{}").returncode, 0)

    def testSyntheticProfileDirFileAndDrafts(self):
        settings = self.root / "settings.yaml"
        settings.write_text(
            "profileDir: myProfile\n"
            "profileFileName: MyProfile.md\n"
            "profileDraftsDir: myProfile/drafts\n")
        started = self.runHelper("start", "create", settings=settings,
                                 body='{"nextQuestion": "work model"}')
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertTrue((self.root / "myProfile/drafts/profile.json").is_file())
        version = json.loads(started.stdout)["version"]
        self.assertFalse((self.root / "userProfile").exists())
        digest = hashlib.sha256(self.markdown().encode()).hexdigest()
        saved = self.runHelper("publish", version, self.revision, digest,
                               settings=settings, body=self.markdown())
        self.assertEqual(saved.returncode, 0, saved.stderr)
        self.assertIn("myProfile/MyProfile.md", saved.stdout)
        self.assertEqual((self.root / "myProfile/MyProfile.md").read_text(),
                         self.markdown())

    def testPreservesDirectEditAndDraftOnStaleSave(self):
        self.assertEqual(self.publish(self.checkpoint(), self.markdown()).returncode, 0)
        version = self.checkpoint("update")
        edited = self.markdown("Hybrid")
        self.target.write_text(edited)
        failure = self.publish(version, self.markdown("On-site"))
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn("reconcile", failure.stderr.lower())
        self.assertEqual(self.target.read_text(), edited)
        self.assertEqual(json.loads(self.runHelper("resume").stdout)["version"], version)

    def testRejectsChangedEvidenceConfirmationAndMalformedProfile(self):
        version = self.checkpoint()
        self.assertNotEqual(self.publish(version, self.markdown(), "0" * 64).returncode, 0)
        invalid = self.markdown().replace("- None", "")
        self.assertIn("Firm filters", self.publish(version, invalid).stderr)
        (self.root / "fixture/word.txt").write_text("Changed fictional evidence")
        self.commit()
        result = self.publish(version, self.markdown())
        self.assertIn("evidence", result.stderr.lower())
        self.assertFalse(self.target.exists())
        self.assertEqual(json.loads(self.runHelper("resume").stdout)["version"], version)

    def interruptPublication(self, version, markdown, boundary):
        fault = """
import os
from pathlib import Path
import sys
sys.path.insert(0, sys.argv.pop(1))
import createProfile as profile

boundary = sys.argv.pop(1)
write = profile.atomicWrite
unlink = Path.unlink

def interruptedWrite(path, data, scratch):
    if path.name == "JobSearchProfile.md" and boundary == "before":
        os._exit(71)
    write(path, data, scratch)
    if path.name == "JobSearchProfile.md" and boundary == "after":
        os._exit(71)

def interruptedCleanup(path, *args, **kwargs):
    if path.name == "profile.json" and boundary == "cleanup":
        os._exit(71)
    return unlink(path, *args, **kwargs)

profile.atomicWrite = interruptedWrite
Path.unlink = interruptedCleanup
profile.main()
"""
        confirmed = hashlib.sha256(markdown.encode()).hexdigest()
        result = subprocess.run(
            [sys.executable, "-B", "-c", fault, str(helper.parent), boundary,
             "publish", version, self.revision, confirmed],
            cwd=self.root, input=markdown, capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 71, result.stderr)

    def testRecoveryAfterPublicationBoundaries(self):
        version = self.checkpoint()
        markdown = self.markdown()
        confirmed = hashlib.sha256(markdown.encode()).hexdigest()
        self.interruptPublication(version, markdown, "before")
        self.assertEqual(self.runHelper("resume").returncode, 0)
        self.assertEqual(json.loads(self.draft.read_text())["status"], "pending")
        self.target.write_text(self.markdown("Direct edit"))
        self.assertEqual(self.runHelper("resume").returncode, 0)
        self.assertIn("Reconcile", self.publish(version, markdown).stderr)
        self.target.unlink()

        self.interruptPublication(version, markdown, "after")
        self.assertEqual(self.target.read_text(), markdown)
        self.assertIn("no unfinished draft", self.runHelper("resume").stderr)

        version = self.checkpoint("update")
        self.interruptPublication(version, self.markdown("Hybrid"), "cleanup")
        self.target.write_text(self.markdown("Later edit"))
        self.assertIn("no unfinished draft", self.runHelper("resume").stderr)

        # An interrupted identical-byte attempt remains pending; other bytes conflict.
        version = self.checkpoint("update")
        draft = json.loads(self.draft.read_text())
        journal = {**draft, "status": "publishing", "confirmed": draft["base"]}
        self.draft.write_text(json.dumps(journal))
        self.assertEqual(self.runHelper("resume").returncode, 0)
        self.draft.write_text(json.dumps({**journal, "confirmed": confirmed}))
        unexpected = self.markdown("Unexpected edit")
        self.target.write_text(unexpected)
        self.assertIn("Reconcile", self.runHelper("resume").stderr)
        self.assertEqual(self.target.read_text(), unexpected)
        self.assertEqual(json.loads(self.draft.read_text())["version"], version)
        self.assertIn("changed again", self.runHelper(
            "rebase", version, confirmed, body="{}").stderr)
        reviewed = hashlib.sha256(unexpected.encode()).hexdigest()
        result = self.runHelper("rebase", version, reviewed, body='{"nextQuestion": "confirm reconciliation"}')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "pending")
        self.assertEqual(self.target.read_text(), unexpected)

    def testPreferenceOnlyUpdatePreservesEvidence(self):
        initial = self.markdown()
        self.assertEqual(self.publish(self.checkpoint(), initial).returncode, 0)
        self.target.write_bytes(initial.replace("\n", "\r\n").encode())
        version = self.checkpoint("update")
        self.assertIn("evidence refresh", self.publish(
            version, initial.replace("Fictional delivery", "Unreviewed claim")).stderr)
        self.commit()
        updated = self.markdown("Hybrid")
        result = self.publish(version, updated)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.target.read_text(), initial.replace("Remote", "Hybrid"))

    def testRejectsLinkedPath(self):
        outside = self.root / "outside"
        outside.mkdir()
        self.target.parent.symlink_to(outside, target_is_directory=True)
        self.assertNotEqual(self.runHelper("start", "create", body="{}").returncode, 0)
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
