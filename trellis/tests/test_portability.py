"""Exercise installed skill commands with an isolated home, without either agent."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class PortabilityTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        # Match locate's canonical paths (macOS temp directories may use /var aliases).
        self.home = Path(self.temp.name).resolve()
        self.repo = self.home / "personal context"
        (self.repo / "tasks").mkdir(parents=True)
        (self.repo / "references").mkdir()
        (self.repo / "AGENTS.md").write_text("# Personal context\n- knowledge: wiki\n", encoding="utf-8")
        (self.repo / "wiki/sources").mkdir(parents=True)
        (self.repo / "wiki/index.md").write_text("# Wiki\n", encoding="utf-8")
        (self.repo / "tasks/active.md").write_text("- test-task\n", encoding="utf-8")
        (self.repo / "tasks/test-task.md").write_text("# test-task\n## Next\nKeep going\n", encoding="utf-8")
        (self.repo / "references/lessons.md").write_text(
            "- Check the staged diff. (repo: *; seen: 3; last: 2026-11-29; from: test-task)\n",
            encoding="utf-8")
        self.cwd = self.home / "work/test-task"
        self.cwd.mkdir(parents=True)
        self.skill = self.home / ".agents/skills/home-repo"
        shutil.copytree(Path(__file__).resolve().parents[1] / "skills/home-repo", self.skill)
        self.env = {k: v for k, v in os.environ.items() if k not in ("HOME_REPO", "CODEX_HOME")}
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home))

    def config(self, relative, path):
        p = self.home / relative
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"path": str(path)}), encoding="utf-8")

    def run_helper(self, *args):
        return subprocess.run([sys.executable, str(self.skill / "scripts/home_repo.py"), *args],
                              cwd=self.cwd, env=self.env, input="", text=True,
                              encoding="utf-8", capture_output=True, timeout=15)

    def test_codex_install_and_context_without_claude_files(self):
        self.config(".config/trellis/home-repo.json", self.repo)
        for command in ("locate", "status", "lessons", "wiki-status", "context"):
            result = self.run_helper(command, "--agent", "codex")
            self.assertEqual(result.returncode, 0, (command, result.stdout, result.stderr))
        result = self.run_helper("context", "--agent", "codex")
        self.assertIn("tasks/test-task.md", result.stdout)
        self.assertIn("Check the staged diff", result.stdout)
        self.assertFalse((self.home / ".claude").exists())

    def test_shared_config_wins_and_legacy_remains_supported(self):
        self.config(".claude/home-repo.json", self.repo)
        self.assertEqual(self.run_helper("locate").stdout.strip(), str(self.repo.resolve()))
        other = self.home / "other"
        other.mkdir()
        (other / "AGENTS.md").write_text("# Other\n", encoding="utf-8")
        self.config(".config/trellis/home-repo.json", other)
        self.assertEqual(self.run_helper("locate").stdout.strip(), str(other.resolve()))
        self.env["HOME_REPO"] = str(self.repo)
        self.assertEqual(self.run_helper("locate").stdout.strip(), str(self.repo.resolve()))

    def test_invalid_shared_config_does_not_select_legacy_repo(self):
        self.config(".claude/home-repo.json", self.repo)
        self.config(".config/trellis/home-repo.json", self.home / "missing")
        self.assertEqual(self.run_helper("locate").returncode, 1)
        (self.home / ".config/trellis/home-repo.json").write_text("broken", encoding="utf-8")
        self.assertEqual(self.run_helper("locate").returncode, 1)

    def test_invalid_setting_does_not_select_current_repo(self):
        self.cwd = self.repo
        self.config(".config/trellis/home-repo.json", self.home / "missing")
        self.assertEqual(self.run_helper("locate").returncode, 1)
        (self.home / ".config/trellis/home-repo.json").write_text("broken", encoding="utf-8")
        self.assertEqual(self.run_helper("locate").returncode, 1)

    def test_invalid_environment_does_not_select_configured_repo(self):
        self.config(".config/trellis/home-repo.json", self.repo)
        self.env["HOME_REPO"] = str(self.home / "missing")
        self.assertEqual(self.run_helper("locate").returncode, 1)

    def test_claude_usage_tracks_shell_reads_of_agents_map(self):
        self.config(".config/trellis/home-repo.json", self.repo)
        transcript = self.home / ".claude/projects/example/session.jsonl"
        transcript.parent.mkdir(parents=True)
        transcript.write_text(json.dumps({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "name": "Bash", "input": {
                "command": 'cat "' + (self.repo / "AGENTS.md").as_posix() + '"'}}
        ]}}) + "\n", encoding="utf-8")
        result = self.run_helper("usage")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"(?m)^agents\.md\s+1\s+0$")
        self.assertIn("other agents (Codex, Gemini CLI, ...) are not measured", result.stdout)
        self.assertNotIn("never read in window", result.stdout)

    def test_non_claude_metrics_are_unavailable_not_zero(self):
        for agent in ("codex", "gemini", "other"):
            for command in ("usage", "rules"):
                result = self.run_helper(command, "30", "--agent", agent)
                self.assertEqual(result.returncode, 0, (agent, result.stderr))
                self.assertIn("unavailable", result.stdout)
                self.assertNotIn("never read", result.stdout)
                self.assertNotIn("0 candidate", result.stdout)

    def test_gemini_and_generic_context_without_claude_files(self):
        self.config(".config/trellis/home-repo.json", self.repo)
        for agent in ("gemini", "other"):
            result = self.run_helper("context", "--agent", agent)
            self.assertEqual(result.returncode, 0, (agent, result.stderr))
            self.assertIn("tasks/test-task.md", result.stdout)
            self.assertIn("Check the staged diff", result.stdout)
        self.assertFalse((self.home / ".claude").exists())

    def test_doctor_passes_for_complete_install(self):
        self.config(".config/trellis/home-repo.json", self.repo)
        for agent in ("codex", "gemini"):
            result = self.run_helper("doctor", "--agent", agent)
            self.assertEqual(result.returncode, 0, (agent, result.stdout))
            self.assertIn(f"ok: in a {agent} user skill location", result.stdout)
            self.assertIn("home repo at", result.stdout)
            self.assertNotIn("FAIL", result.stdout)

    def test_doctor_flags_broken_installs(self):
        (self.skill / "routines/close-task.md").unlink()
        result = self.run_helper("doctor", "--agent", "codex")
        self.assertEqual(result.returncode, 1)
        self.assertIn("routines/close-task.md", result.stdout)
        shutil.rmtree(self.skill)
        nested = self.skill / "home-repo"
        shutil.copytree(Path(__file__).resolve().parents[1] / "skills/home-repo", nested)
        (self.skill / "scripts").mkdir()
        shutil.copy(nested / "scripts/home_repo.py", self.skill / "scripts/home_repo.py")
        result = self.run_helper("doctor", "--agent", "other")
        self.assertEqual(result.returncode, 1)
        self.assertIn("SKILL.md missing", result.stdout)
        self.assertIn("nested copy", result.stdout)
        self.assertIn("routines/ missing", result.stdout)

    def settings(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_doctor_checks_sandbox_write_access(self):
        self.config(".config/trellis/home-repo.json", self.repo)
        result = self.run_helper("doctor")
        self.assertIn("ok: this process can write to the home repo", result.stdout)
        self.assertNotIn("sandbox", result.stdout)
        self.assertEqual(list(self.repo.glob(".trellis-doctor-*")), [])
        user = self.home / ".claude/settings.json"
        self.settings(user, {"sandbox": {"enabled": True}})
        result = self.run_helper("doctor")
        self.assertIn("isn't in its writable paths", result.stdout)
        self.assertIn('"allowWrite"', result.stdout)
        self.assertNotIn("FAIL", result.stdout)  # a note: this process itself isn't sandboxed
        if os.name != "nt":  # the sandbox runs on macOS, Linux and WSL2, where absolute paths start with "/"
            # "/x" in an Edit rule is under the project folder, not an absolute path: still not covered
            self.settings(self.cwd / ".claude/settings.json", {"permissions": {"allow": [f"Edit({self.repo.as_posix()}/**)"]}})
            self.assertIn("isn't in its writable paths", self.run_helper("doctor").stdout)
            self.settings(self.cwd / ".claude/settings.json", {"permissions": {"allow": [f"Edit(/{self.repo.as_posix()}/**)"]}})
            self.assertIn("writable through `/", self.run_helper("doctor").stdout)
        self.settings(self.cwd / ".claude/settings.json", {})
        self.settings(user, {"sandbox": {"enabled": True, "filesystem": {"allowWrite": ["~/personal context"]}}})
        self.assertIn("writable through `~/personal context`", self.run_helper("doctor").stdout)
        # the project-local file turns it off again; other agents never read Claude settings
        self.settings(self.cwd / ".claude/settings.local.json", {"sandbox": {"enabled": False}})
        self.settings(user, {"sandbox": {"enabled": True}})
        self.assertNotIn("sandbox", self.run_helper("doctor").stdout)
        self.assertNotIn("sandbox", self.run_helper("doctor", "--agent", "codex").stdout)

    @unittest.skipIf(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                     "needs POSIX permissions and a non-root user")
    def test_doctor_fails_when_home_repo_is_not_writable(self):
        self.config(".config/trellis/home-repo.json", self.repo)
        self.repo.chmod(0o555)
        self.addCleanup(self.repo.chmod, 0o755)
        result = self.run_helper("doctor", "--agent", "codex")
        self.assertEqual(result.returncode, 1)
        self.assertIn("can't write to the home repo", result.stdout)

    def test_status_flags_emptied_files_but_not_fresh_ones(self):
        self.config(".config/trellis/home-repo.json", self.repo)
        g = ["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@example.com"]
        (self.repo / "CLAUDE.md").write_text("@AGENTS.md\n", encoding="utf-8")
        (self.repo / "tasks/backlog.md").write_text("# Backlog\n", encoding="utf-8")
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        subprocess.run(g + ["add", "-A"], check=True)
        subprocess.run(g + ["commit", "-qm", "init"], check=True)
        result = self.run_helper("status")
        self.assertNotIn("possibly emptied", result.stdout)
        (self.repo / "tasks/test-task.md").write_text("# test-task\n", encoding="utf-8")
        result = self.run_helper("status")
        self.assertIn("possibly emptied files: tasks/test-task.md", result.stdout)

    def test_no_repo_messages_say_how_to_start(self):
        result = self.run_helper("locate")
        self.assertEqual(result.returncode, 1)
        self.assertIn("set up my home repo", result.stderr)
        result = self.run_helper("context", "--agent", "codex")
        self.assertEqual(result.returncode, 0)
        self.assertIn("No home repo yet", result.stdout)
        result = self.run_helper("hook-session-start")
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_context_says_where_task_decisions_go(self):
        self.config(".config/trellis/home-repo.json", self.repo)
        result = self.run_helper("context", "--agent", "codex")
        self.assertIn("Record its decisions and gotchas there", result.stdout)
        self.cwd = self.home / "work"  # no task matches: no instruction
        self.assertNotIn("Record its decisions", self.run_helper("context", "--agent", "codex").stdout)

    def test_auto_memory_lists_decisions_for_open_task_repos(self):
        self.config(".config/trellis/home-repo.json", self.repo)
        (self.repo / "tasks/test-task.md").write_text(
            "# test-task\n\nTicket: none | Backend: none | Repos: orders-api (base main)\n", encoding="utf-8")
        projects = self.home / ".claude/projects"

        def memory(folder, name, kind):
            d = projects / folder / "memory"
            d.mkdir(parents=True, exist_ok=True)
            (d / "MEMORY.md").write_text(f"- [{name}]({name}.md)\n", encoding="utf-8")
            (d / f"{name}.md").write_text(
                f"---\nname: {name}\ndescription: about {name}\nmetadata:\n  type: {kind}\n---\n\nbody\n",
                encoding="utf-8")

        memory("C--work-orders-api", "retry-decision", "project")  # no transcript: guessed from the name
        memory("C--work-x", "cache-decision", "project")  # its transcript says it's the task's workspace
        (projects / "C--work-x/s.jsonl").write_text(
            json.dumps({"type": "user", "cwd": str(self.home / "work/acme-test-task-review")}) + "\n", encoding="utf-8")
        memory("C--work-orders-api", "terse-replies", "feedback")
        memory("C--work-unrelated", "other-plan", "project")
        memory("C--work-orders-api-gateway", "gateway-plan", "project")  # "-api" isn't the last component
        result = self.run_helper("auto-memory")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("open tasks: test-task, guessed from the folder name", result.stdout)
        self.assertRegex(result.stdout, r"C--work-x[\\/]memory  \(open tasks: test-task\)")
        self.assertIn("retry-decision: about retry-decision", result.stdout)
        self.assertNotIn("terse-replies", result.stdout)
        self.assertNotIn("other-plan", result.stdout)
        self.assertNotIn("gateway-plan", result.stdout)
        self.assertIn("2 more in 2 folder(s) with no open task", result.stdout)
        result = self.run_helper("auto-memory", "--all").stdout
        self.assertIn("[project] other-plan", result)
        self.assertIn("[feedback] terse-replies", result)
        result = self.run_helper("auto-memory", "--agent", "codex")
        self.assertIn("no Claude auto-memory", result.stdout)

    def test_invalid_agent_is_rejected(self):
        for args in (("status", "--agent"), ("status", "--agent", "unknown")):
            self.assertEqual(self.run_helper(*args).returncode, 64)


if __name__ == "__main__":
    unittest.main()
