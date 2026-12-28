"""install.py against throwaway copies of this repo and a project."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class InstallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="install test ")).resolve()
        self.source, self.project = self.tmp / "source", self.tmp / "shop"
        shutil.copytree(ROOT, self.source, ignore=shutil.ignore_patterns(".git", "jobs", "__pycache__", ".worktrees"))
        self.project.mkdir()
        (self.project / ".gitignore").write_text("node_modules/\n")
        (self.project / "AGENTS.md").write_text("# Shop\n\nSells things.\n")
        for repo in (self.source, self.project):
            self.git(repo, "init", "-q", "-b", "main")
            self.commit(repo)

    def tearDown(self):
        def writable(func, name, _):
            os.chmod(name, 0o700)
            func(name)
        shutil.rmtree(self.tmp, **{"onexc" if sys.version_info >= (3, 12) else "onerror": writable})

    def git(self, repo, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args], cwd=repo,
                              check=True, capture_output=True, text=True).stdout

    def commit(self, repo):
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", "x")

    def install(self):
        return subprocess.run([sys.executable, "-X", "utf8", str(self.source / "install.py"), str(self.project)],
                              capture_output=True, text=True, encoding="utf-8", timeout=60)

    def installed(self):
        res = self.install()
        self.assertEqual(res.returncode, 0, res.stderr)
        self.commit(self.project)

    def test_install_keeps_what_the_project_has(self):
        self.installed()
        guide = (self.project / "AGENTS.md").read_text(encoding="utf-8")
        self.assertTrue(guide.startswith("# Shop\n\nSells things.\n"))
        self.assertIn("## Software factory", guide)
        ignore = (self.project / ".gitignore").read_text().splitlines()
        self.assertEqual(ignore.count("node_modules/"), 1)
        self.assertIn("/factory/jobs/", ignore)
        self.assertIn("100755", self.git(self.project, "ls-files", "-s", "factory/bin/job"))
        self.assertFalse((self.project / "install.py").exists())
        self.assertIn("0 files", self.install().stdout)

    def test_update_changes_files_and_keeps_settings(self):
        self.installed()
        path = self.project / "factory/config.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "concurrency": 7}))
        (self.project / "factory/checks.sh").write_text("make test\n")
        self.commit(self.project)
        (self.source / "factory/lib/route.py").unlink()
        (self.source / "factory/lib/new.py").write_text("new\n")
        (self.source / "factory/checks.sh").write_text("changed\n")
        default = json.loads((self.source / "factory/config.json").read_text())
        (self.source / "factory/config.json").write_text(json.dumps({**default, "added": 1}))
        self.commit(self.source)
        self.installed()
        config = json.loads(path.read_text())
        self.assertEqual((config["concurrency"], config["added"]), (7, 1))
        self.assertEqual((self.project / "factory/checks.sh").read_text(), "make test\n")
        self.assertTrue((self.project / "factory/lib/new.py").exists())
        self.assertFalse((self.project / "factory/lib/route.py").exists())

    def test_stops_on_files_edited_in_the_project(self):
        self.installed()
        (self.project / ".claude/agents/intake.md").write_text("mine\n")
        self.commit(self.project)
        res = self.install()
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("intake.md", res.stderr)
        self.assertEqual(self.git(self.project, "status", "--porcelain"), "")

    def test_first_install_never_overwrites(self):
        (self.project / ".claude/agents").mkdir(parents=True)
        (self.project / ".claude/agents/builder.md").write_text("their builder\n")
        self.commit(self.project)
        self.assertIn("builder.md", self.install().stderr)
        self.assertFalse((self.project / "factory").exists())


if __name__ == "__main__":
    unittest.main()
