"""End-to-end tests of the factory scripts against a real git remote and a fake GitHub."""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "factory"
BASH = os.environ.get("FACTORY_BASH") or shutil.which("bash")
PASSING = "#!/usr/bin/env bash\necho 'checks ✓'\n"


class FakeGitHub:
    def __init__(self, test):
        self.test = test
        self.issues, self.comments, self.merged = {}, [], []
        self.ci = "SUCCESS"

    def issue(self, n, title, labels, body="Please → build it", state="OPEN", reason=None):
        self.issues[n] = {"number": n, "title": title, "body": body, "state": state, "stateReason": reason,
                          "author": {"login": "me"}, "labels": [{"name": l} for l in labels],
                          "url": f"https://example.test/{n}", "comments": []}

    def names(self, n):
        return {l["name"] for l in self.issues[n]["labels"]}

    def __call__(self, *args, stdin=""):
        opt = lambda name: args[args.index(name) + 1] if name in args else None
        match args[:2]:
            case ("api", "user"):
                return "me\n"
            case ("issue", "view"):
                return json.dumps(self.issues[int(args[2])])
            case ("issue", "list"):
                return json.dumps([i for i in self.issues.values()
                                   if i["state"] == "OPEN" and opt("--label") in self.names(i["number"])])
            case ("issue", "edit"):
                names = self.names(int(args[2])) | set(filter(None, [opt("--add-label")]))
                names -= set((opt("--remove-label") or "").split(","))
                self.issues[int(args[2])]["labels"] = [{"name": n} for n in names]
            case ("issue" | "pr", "comment"):
                self.comments.append(stdin)
            case ("pr", "list"):
                return json.dumps([{"number": 50, "url": "https://example.test/pr/50"}])
            case ("pr", "view"):
                head = self.test.git("rev-parse", "origin/factory/001-dark-mode").strip() if not self.merged else ""
                return json.dumps({"state": "MERGED" if self.merged else "OPEN", "isDraft": False, "headRefOid": head,
                                   "statusCheckRollup": [{"name": "checks", "conclusion": self.ci}]})
            case ("pr", "merge"):
                self.merged.append(args)
        return ""


class FactoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="factory test ")).resolve()  # a space, on purpose
        self.repo = self.tmp / "repo"
        shutil.copytree(SOURCE, self.repo / "factory", ignore=shutil.ignore_patterns("jobs", "__pycache__"))
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.tmp / "origin.git")], check=True)
        self.git("init", "-q", "-b", "main")
        for k, v in {"user.name": "t", "user.email": "t@example.test", "core.autocrlf": "false"}.items():
            self.git("config", k, v)
        self.git("remote", "add", "origin", str(self.tmp / "origin.git"))
        (self.repo / ".gitignore").write_text("/factory/jobs/\n/.worktrees/\n__pycache__/\n")
        self.checks(PASSING)
        self.git("add", ".")
        self.git("commit", "-qm", "init")
        self.git("push", "-q", "origin", "main")
        self.config(ci_checks=["checks"], auto_merge=False, concurrency=1)
        self.git("update-index", "--assume-unchanged", "factory/config.json", "factory/checks.sh")

    def tearDown(self):
        if hasattr(self, "job"):
            self.unlock()
        def writable(func, name, _):
            os.chmod(name, 0o700)
            func(name)
        shutil.rmtree(self.tmp, **{"onexc" if sys.version_info >= (3, 12) else "onerror": writable})

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.repo, check=True, capture_output=True, text=True).stdout

    def checks(self, text):
        (self.repo / "factory" / "checks.sh").write_text(text, encoding="utf-8", newline="\n")

    def config(self, **changes):
        path = self.repo / "factory" / "config.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), **changes}))

    def load(self):
        spec = importlib.util.spec_from_file_location("job_under_test", self.repo / "factory" / "lib" / "job.py")
        self.job = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.job)
        self.gh = self.job.gh = FakeGitHub(self)
        return self.job

    def unlock(self):
        """What process exit does between commands."""
        for f in self.job._locks.values():
            f.close()
        self.job._locks.clear()

    def cmd(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.job.main(list(args))
        self.unlock()
        return out.getvalue()

    def script(self, name, *args, **kw):
        return subprocess.run([BASH, (self.repo / "factory" / "bin" / name).as_posix(), *args],
                              capture_output=True, text=True, encoding="utf-8", timeout=60, **kw)

    def state(self):
        return json.loads((self.repo / "factory/jobs/001-dark-mode/job.json").read_text())

    def to_gate(self, filename="feature.txt"):
        """Drive a job through the real launchers up to the gate."""
        self.gh.issue(12, "Dark mode", ["factory"])
        self.assertEqual(self.cmd("create", "12").strip(), "001-dark-mode")
        folder = self.repo / "factory/jobs/001-dark-mode"
        (folder / "intake.md").write_text("DECISION: ACCEPT\nRISK: low\nSURFACES: ui\nRESCOPED: no\n\n## Summary\n- ok → go\n",
                                          encoding="utf-8")
        routed = self.script("route", "001-dark-mode")
        self.assertEqual(routed.returncode, 0, routed.stderr)
        self.cmd("advance", "001-dark-mode", "spec")
        (folder / "spec.md").write_text("# Spec\n")
        self.cmd("advance", "12", "build")
        tree = Path(self.state()["worktree"])
        (tree / filename).write_text("hello\n")
        self.git("add", ".", cwd=tree)
        self.git("commit", "-qm", "Add feature", cwd=tree)
        self.git("push", "-q", "-u", "origin", "factory/001-dark-mode", cwd=tree)
        (folder / "build.md").write_text("STATUS: READY\n")
        self.cmd("advance", "12", "gate")
        return folder, tree

    def to_approved(self):
        folder, tree = self.to_gate()
        gate = self.script("gate", "001-dark-mode")
        self.assertEqual(gate.returncode, 0, gate.stdout + gate.stderr)
        self.assertIn("checks ✓", (folder / "round-1/checks.md").read_text(encoding="utf-8"))
        self.cmd("advance", "12", "review")
        for r in ("code", "ux", "ui"):
            (folder / f"round-1/review-{r}.md").write_text("VERDICT: PASS\n")
        self.cmd("advance", "12", "approve")
        (folder / "decision.md").write_text("APPROVE\n\n## Summary\n- fine\n")
        return folder, tree

    def test_full_job_stops_for_a_human_when_auto_merge_is_off(self):
        self.load()
        folder, tree = self.to_approved()
        self.cmd("merge", "12")
        self.assertEqual(self.state()["stage"], "needs-human")
        self.assertEqual(self.gh.merged, [])
        self.assertIn("Merge the PR if you agree", self.gh.comments[-1])
        self.gh.merged.append("by hand")
        self.gh.issues[12]["state"] = "CLOSED"
        self.cmd("queue")
        self.assertEqual(self.state()["stage"], "merged")
        self.assertFalse(tree.exists())

    def test_auto_merge_merges_the_gated_commit(self):
        self.config(auto_merge=True)
        self.load()
        self.to_approved()
        self.cmd("merge", "12")
        self.assertEqual(self.state()["stage"], "merged")
        self.assertIn("--match-head-commit", self.gh.merged[0])

    def test_failed_ci_blocks_the_merge(self):
        self.config(auto_merge=True)
        self.load()
        folder, _ = self.to_approved()
        self.gh.ci = "FAILURE"
        self.cmd("merge", "12")
        self.assertEqual((self.state()["stage"], self.gh.merged), ("needs-human", []))
        self.assertIn("CI failed", (folder / "decision.md").read_text())

    def test_gate_fails_on_failing_checks(self):
        self.load()
        folder, _ = self.to_gate()
        self.checks("echo broken; exit 3\n")
        self.assertEqual(self.script("gate", "001-dark-mode").returncode, 1)
        self.assertIn("GATE: FAIL", (folder / "round-1/checks.md").read_text())

    def test_gate_fails_when_a_job_edits_the_factory(self):
        self.load()
        self.to_gate("factory/README.md")
        gate = self.script("gate", "001-dark-mode")
        self.assertEqual(gate.returncode, 1)
        self.assertIn("factory/README.md", gate.stdout)

    def test_gate_stops_checks_that_hang(self):
        self.load()
        self.to_gate()
        self.checks("sleep 45\n")
        self.config(gate_timeout_minutes=0.05)
        start = time.monotonic()
        self.assertEqual(self.script("gate", "001-dark-mode").returncode, 1)
        self.assertLess(time.monotonic() - start, 25)

    def test_builder_stop_hook(self):
        self.load()
        folder, _ = self.to_gate()
        transcript = self.tmp / "agent.jsonl"
        rows = [{"type": "attachment"}, {"type": "user", "message": {"content": "Job: 001-dark-mode. Job folder: x"}}]
        transcript.write_text("\n".join(map(json.dumps, rows)))
        event = json.dumps({"agent_transcript_path": str(transcript)})
        self.assertEqual(self.script("gate", "--hook", input=event).returncode, 0)
        self.checks("exit 1\n")
        self.assertEqual(self.script("gate", "--hook", input=event).returncode, 2)

    def test_planned_issue_waits_for_its_dependency(self):
        self.load()
        self.gh.issue(1, "Setup", ["factory"])
        self.gh.issue(2, "Feature", ["factory:planned"], body="Goal\n\nDepends on: #1\n")
        self.assertNotIn("Feature", self.cmd("queue"))
        self.gh.issues[1].update(state="CLOSED", stateReason="NOT_PLANNED")
        self.assertNotIn("Feature", self.cmd("queue"))
        self.gh.issues[1].update(stateReason="COMPLETED")
        self.assertIn("Feature", self.cmd("queue"))
        self.assertEqual(self.gh.names(2), {"factory"})

    def test_queue_fast_forwards_the_main_checkout(self):
        self.load()
        other = self.tmp / "other"
        self.git("clone", "-q", str(self.tmp / "origin.git"), str(other), cwd=self.tmp)
        (other / "merged.txt").write_text("x")
        self.git("add", ".", cwd=other)
        self.git("-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-qm", "merged", cwd=other)
        self.git("push", "-q", "origin", "main", cwd=other)
        self.cmd("queue")
        self.assertTrue((self.repo / "merged.txt").exists())

    def test_cost_matches_both_slash_styles_and_skips_unknown_models(self):
        self.load()
        folder = self.repo / "factory/jobs/001-x"
        agents = self.tmp / "projects"
        self.job.transcripts_dir = lambda: agents
        (agents / "s/subagents").mkdir(parents=True)
        for i, path in enumerate((folder.as_posix(), str(folder))):
            rows = [{"type": "attachment"},
                    {"type": "user", "message": {"content": f"Job: 001-x. Job folder: {path}/. Rest"}}]
            for j, model in enumerate(("claude-opus-5-6", "claude-future-9")):
                rows.append({"type": "assistant", "message": {"id": f"m{j}", "model": model, "usage": {"output_tokens": 1000000}}})
            (agents / f"s/subagents/agent-{i}.jsonl").write_text("\n".join(map(json.dumps, rows)))
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.job.cost_usd({"id": "001-x"}), 40.0)
        self.assertIn("claude-future-9", err.getvalue())

    def test_job_lock_excludes_another_process(self):
        self.load()
        self.gh.issue(12, "Dark mode", ["factory"])
        self.cmd("create", "12")
        self.job.load("001-dark-mode")
        waiter = subprocess.Popen([sys.executable, "-X", "utf8", str(self.repo / "factory/lib/job.py"), "sync", "001-dark-mode"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            with self.assertRaises(subprocess.TimeoutExpired):
                waiter.wait(timeout=2)
            self.unlock()
            _, err = waiter.communicate(timeout=20)
            self.assertEqual(waiter.returncode, 0, err)
        finally:
            waiter.kill()
            waiter.communicate()

    def test_stop_port_stops_only_factory_ports(self):
        port = next(p for p in range(9100, 9200) if self.free(p))
        server = subprocess.Popen([sys.executable, "-m", "http.server", str(port), "--bind", "127.0.0.1"],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 15
            while self.free(port) and time.monotonic() < deadline:
                time.sleep(0.1)
            self.assertNotEqual(self.script("stop-port", "80").returncode, 0)
            self.assertIn("stopped", self.script("stop-port", str(port)).stdout)
            server.wait(timeout=10)
        finally:
            server.kill()
            server.wait()

    @staticmethod
    def free(port):
        with socket.socket() as s:
            return s.connect_ex(("127.0.0.1", port)) != 0


class ChecksTest(unittest.TestCase):
    def run_checks(self, branch, files=()):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", "-b", branch, tmp], check=True)
            for name, text in dict(files).items():
                (Path(tmp) / name).write_text(text)
            env = {k: v for k, v in os.environ.items() if k != "GITHUB_HEAD_REF"}
            res = subprocess.run([BASH, (SOURCE / "checks.sh").as_posix()], cwd=tmp, env=env, timeout=60,
                                 capture_output=True, text=True, errors="replace")
            return res.returncode, res.stdout + res.stderr

    def test_empty_repo_passes_on_main_but_not_on_a_job(self):
        self.assertEqual(self.run_checks("main")[0], 0)
        self.assertEqual(self.run_checks("factory/001-setup")[0], 1)

    @unittest.skipUnless(shutil.which("npm"), "npm not installed")
    def test_node_project(self):
        def project(**scripts):
            pkg = {"name": "x", "version": "1.0.0", "scripts": scripts}
            lock = {"name": "x", "version": "1.0.0", "lockfileVersion": 3, "packages": {"": {"name": "x", "version": "1.0.0"}}}
            return {"package.json": json.dumps(pkg), "package-lock.json": json.dumps(lock)}
        code, log = self.run_checks("main", project(test="node -e 0", build="node -e 0"))
        self.assertEqual(code, 0, log)
        self.assertIn("npm run build", log)
        self.assertNotEqual(self.run_checks("main", project(test="node -e process.exit(1)"))[0], 0)
        self.assertIn('no "test" script', self.run_checks("main", project(build="node -e 0"))[1])


if __name__ == "__main__":
    unittest.main()
