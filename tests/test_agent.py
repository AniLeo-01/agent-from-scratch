import os

os.environ["MODEL"] = "test-model"  # don't depend on .env for the required MODEL

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import agent


class WorkdirTestCase(unittest.TestCase):
    def setUp(self):
        self._old = Path.cwd()
        self._tmp = tempfile.TemporaryDirectory()
        os.chdir(self._tmp.name)

    def tearDown(self):
        os.chdir(self._old)
        self._tmp.cleanup()


class ApproveTests(unittest.TestCase):
    def test_single_allowed_command_is_auto_approved(self):
        self.assertEqual(agent.approve("ls -la", False), (True, ""))

    def test_deny_blocks_a_command_hidden_in_a_chain(self):
        ok, why = agent.approve("ls; rm -rf ~", False)
        self.assertFalse(ok)
        self.assertIn("deny list", why)

    def test_command_names_are_not_substrings(self):
        ok, why = agent.approve("echo alarm", False)
        self.assertFalse(ok)  # "rm" inside "alarm" must not match
        self.assertIn("needs approval", why)

    def test_pipe_needs_approval_even_when_each_side_is_allowed(self):
        self.assertFalse(agent.approve("cat file | grep x", False)[0])

    def test_redirect_needs_approval(self):
        self.assertFalse(agent.approve("ls > out.txt", False)[0])

    def test_interactive_accept_and_decline(self):
        with mock.patch("builtins.input", return_value="y"):
            self.assertEqual(agent.approve("python x.py", True), (True, ""))
        with mock.patch("builtins.input", return_value="n"):
            ok, why = agent.approve("python x.py", True)
            self.assertFalse(ok)
            self.assertEqual(why, "the user declined")


class ClipTests(unittest.TestCase):
    def test_short_text_is_unchanged(self):
        self.assertEqual(agent.clip("hello"), "hello")

    def test_long_text_is_cut_and_bounded(self):
        limit = agent.MAX_TOOL_OUTPUT
        out = agent.clip("x" * (limit * 2))
        self.assertIn("characters cut", out)
        self.assertLessEqual(len(out), limit + 200)


class InsideWorkdirTests(WorkdirTestCase):
    def test_relative_path_inside_cwd(self):
        (Path.cwd() / "note.txt").write_text("hi")
        self.assertEqual(agent.inside_workdir("note.txt"), (Path.cwd() / "note.txt").resolve())

    def test_escape_is_rejected(self):
        with self.assertRaises(PermissionError):
            agent.inside_workdir("../outside.txt")

    def test_absolute_path_outside_cwd_is_rejected(self):
        with self.assertRaises(PermissionError):
            agent.inside_workdir("/tmp")


class RunToolTests(WorkdirTestCase):
    def test_read_file(self):
        Path("a.txt").write_text("content")
        self.assertEqual(agent.run_tool("read_file", {"path": "a.txt"}, False), ("content", False))

    def test_write_file_creates_parents(self):
        out, err = agent.run_tool("write_file", {"path": "nested/b.txt", "content": "hi"}, False)
        self.assertFalse(err)
        self.assertEqual(Path("nested/b.txt").read_text(), "hi")
        self.assertIn("wrote 2 characters", out)

    def test_unknown_tool_is_an_error(self):
        out, err = agent.run_tool("nope", {}, False)
        self.assertTrue(err)
        self.assertIn("unknown tool", out)

    def test_denied_run_does_not_call_subprocess(self):
        with mock.patch.object(agent, "approve", return_value=(False, "blocked")), \
             mock.patch.object(agent.subprocess, "run") as run:
            out, err = agent.run_tool("run", {"command": "rm -rf /"}, False)
        self.assertTrue(err)
        self.assertTrue(out.startswith("not run:"))
        run.assert_not_called()

    def test_allowed_run_returns_exit_code_and_output(self):
        fake = SimpleNamespace(returncode=0, stdout="hi\n", stderr="")
        with mock.patch.object(agent, "approve", return_value=(True, "")), \
             mock.patch.object(agent.subprocess, "run", return_value=fake):
            out, err = agent.run_tool("run", {"command": "echo hi"}, False)
        self.assertEqual(out, "exit 0\nhi\n")
        self.assertFalse(err)


class TranscriptTests(unittest.TestCase):
    def test_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            state, transcript = Path(d, "state"), Path(d, "state", "t.jsonl")
            with mock.patch.object(agent, "STATE", state), \
                 mock.patch.object(agent, "TRANSCRIPT", transcript):
                messages = [{"role": "user", "content": "hi"}]
                agent.save(messages)
                self.assertEqual(agent.load(), messages)


class AgentLoopTests(unittest.TestCase):
    def test_tool_use_is_executed_and_result_returned(self):
        calls = []

        def model(system, messages):
            calls.append(messages)
            if len(calls) == 1:
                return SimpleNamespace(stop_reason="tool_use", content=[
                    {"type": "tool_use", "id": "t1", "name": "read_file", "input": {"path": "a.txt"}}])
            return SimpleNamespace(stop_reason="end_turn", content=[{"type": "text", "text": "done"}])

        with mock.patch.object(agent, "save"), \
             mock.patch.object(agent, "load_context", return_value="system"), \
             mock.patch.object(agent, "run_tool", return_value=("content", False)) as run:
            result = agent.agent_loop([{"role": "user", "content": "go"}], model=model, log=lambda *_: None)

        self.assertEqual(result, "done")
        run.assert_called_once_with("read_file", {"path": "a.txt"}, True)
        kinds = [b["type"] for m in calls[-1] for b in m["content"] if isinstance(m["content"], list)]
        self.assertIn("tool_result", kinds)


if __name__ == "__main__":
    unittest.main()
