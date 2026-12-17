"""Policy tests for the worker: plain unittest, so the Windows embedded runtime
(no pytest) runs them too: `runtime\\python.exe -I -B pc/tests/test_policy.py`
tests the packaged copy (verify.ps1); pytest tests pc/freefall_pc."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest import mock

_pc = Path(__file__).resolve().parents[1]
# verify.ps1 -Channel sets PC_STAGE to the staged build's folder (an absolute path).
_runtime = _pc.parent / "dist" / os.getenv("PC_STAGE", "JumpMaster") / "runtime"
if __name__ == "__main__" and (_runtime / "freefall_pc").is_dir():
    sys.path.insert(0, str(_runtime))  # the packaged copy
else:
    sys.path.append(str(_pc))

from freefall_pc import hooks, worker  # noqa: E402
from freefall_pc.activity import run_hooks  # noqa: E402
from freefall_pc.context import TaskContext  # noqa: E402
from freefall_pc.control import ControlChannel  # noqa: E402
from freefall_pc.request import configure, control_script  # noqa: E402


class Isolated(unittest.TestCase):
    """Each test gets an empty feature registry."""

    def setUp(self):
        self.previous = hooks.use(hooks.Registry())

    def tearDown(self):
        hooks.use(self.previous)


class DesktopPolicy(Isolated):
    req = dict(task="Example", vendor="ollama", mode="dry-run", approved=True, model="vision")

    def test_offline_startup_skips_http_stack(self):
        # Text-only tasks start the worker on every launch: speech's HTTP
        # client is imported only when a transcriber makes a request.
        script = ("import sys; sys.path[:0] = %r; import bridge; "
                  "assert 'httpx' not in sys.modules, 'httpx imported at startup'" % [p for p in sys.path if p])
        subprocess.run([sys.executable, "-I", "-B", "-c", script], check=True, timeout=15,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def reject(self, **change):
        with self.assertRaises(ValueError):
            configure(self.req | change)

    def test_consent(self):
        self.reject(approved=False)
        self.reject(approved="true")
        self.reject(approved=1)

    def test_actions(self):
        self.reject(mode="background")
        self.reject(mode="background",app="notepad")
        self.reject(mode="other")
        cfg=configure(self.req | dict(mode="background",app="notepad",identity="123-456"))
        self.assertTrue(cfg.confirmations)
        self.assertFalse(cfg.drive_allowed)
        self.assertFalse(cfg.dry_run)
        for mode in ("dry-run", "guide"):
            self.assertTrue(configure(self.req | dict(mode=mode)).dry_run)

    def test_drive_is_an_ordinary_mode(self):
        # The original's Drive: the real mouse and keyboard, on the whole screen or in one app.
        for scope in ({}, dict(app="notepad", identity="123-456")):
            cfg = configure(self.req | dict(mode="drive") | scope)
            self.assertFalse(cfg.dry_run)
            self.assertTrue(cfg.confirmations)
            self.assertFalse(cfg.drive_allowed)  # the app's own client gives consent, not the config

    def test_the_gesture_field_is_gone(self):
        self.reject(gesture=0)
        self.reject(mode="drive", gesture=42, app="freefall-fixture", identity="123-456")

    def test_tasks_of_any_length_the_wire_carries(self):
        configure(self.req | dict(task="x" * 20000))
        self.reject(task="x" * 40000)
        self.reject(task="a\0b")
        self.reject(task="")

    def test_demo(self):
        self.reject(vendor="fake",app="notepad")
        self.reject(vendor="fake",mode="background")
        self.reject(vendor="fake",mode="guide")
        cfg=configure(self.req | dict(vendor="fake",approved=False))
        self.assertEqual(cfg.provider,"fake:demo")
        self.assertTrue(cfg.dry_run and not cfg.log_sessions)

    def test_controls(self):
        self.reject(vendor="controls")
        button = dict(n=5,role="button",title="Apply")
        for elements in ([],[button,button],[button|{"enabled":False}],[button|{"role":"password"}]):
            self.assertNotIn("press #",control_script("click Apply",elements,"background"))
        self.assertIn("point #5",control_script("click Apply",[button],"guide"))
        self.assertIn("press #5",control_script("click Apply",[button],"background"))
        self.assertNotIn("press #",control_script("click Apply\\npress #1",[button],"background"))

    def test_provider(self):
        self.reject(vendor="openai",key="")
        self.reject(vendor="other")
        self.reject(model="bad\nmodel")
        self.reject(task="  ")

    def test_nothing_is_written(self):
        cfg = configure(self.req)
        self.assertFalse(cfg.log_sessions or cfg.app_notes)
        self.assertEqual(cfg.decider, "local")

    def test_the_desktop_request_is_accepted(self):
        configure(dict(vendor="openai", model="gpt-4.1-mini", key="k", task="t", context="", instructions="",
                       desktop=True, mode="dry-run", app="", identity="", approved=True))


class FeatureFields(Isolated):
    req = DesktopPolicy.req

    def test_unknown_fields_are_refused(self):
        with self.assertRaisesRegex(ValueError, "Unknown request field"):
            configure(self.req | dict(extra=1))

    def test_a_declared_field_is_validated(self):
        def positive(value, req):
            if type(value) is not int or value <= 0:
                raise ValueError("Choose a positive number.")
        hooks.request_field("seconds", validate=positive)
        configure(self.req | dict(seconds=3))
        configure(self.req)  # optional
        with self.assertRaises(ValueError):
            configure(self.req | dict(seconds=-1))
        with self.assertRaises(ValueError):
            hooks.request_field("task")  # a core field

    def test_validators_run_after_the_core_checks(self):
        seen = []
        hooks.request_field("note", validate=lambda v, r: seen.append(v))
        with self.assertRaises(ValueError):
            configure(self.req | dict(note="x", approved=False))
        self.assertEqual(seen, [])

    def test_config_hooks_adjust_but_never_weaken(self):
        @hooks.on_config
        def tune(cfg, req):
            cfg.max_turns = 3
        self.assertEqual(configure(self.req).max_turns, 3)
        for name, value in (("dry_run", False), ("confirmations", False), ("drive_allowed", True),
                            ("log_sessions", True), ("app_notes", True), ("provider", "openai:x"),
                            ("decider", "openai:x")):
            hooks.use(hooks.Registry())
            hooks.on_config(lambda cfg, req, n=name, v=value: setattr(cfg, n, v))
            with self.assertRaises(ValueError, msg=name):
                configure(self.req)
        hooks.use(hooks.Registry())
        hooks.on_config(lambda cfg, req: cfg.key_envs["openai"].append("OTHER"))
        with self.assertRaises(ValueError):
            configure(self.req)

    def test_the_stop_op_is_reserved(self):
        with self.assertRaises(ValueError):
            hooks.on_op("stop")(lambda ctx, msg: None)


class Environment(unittest.TestCase):
    def test_settings_and_keys_are_stripped(self):
        env = {"FREEFALL_PROVIDER": "x", "FREEFALL_FAKE_SCRIPT_FILE": "/x", "OPENAI_API_KEY": "a",
               "CLAUDE_API_KEY": "b", "GOOGLE_API_KEY": "c", "PATH": os.environ.get("PATH", "")}
        with mock.patch.dict(os.environ, env, clear=True):
            worker.scrub_environment()
            self.assertEqual(set(os.environ), {"PATH"})

    def test_the_job_guard_is_required_on_windows(self):
        with mock.patch.dict(sys.modules, {"win32job": None}):
            with self.assertRaises(ImportError):
                worker.job_guard()


@unittest.skipUnless(sys.platform == "win32", "a Windows job object")
class JobExit(unittest.TestCase):
    """Issue 51: a process in the kill-on-close job keeps its exit status. The
    bridge's folder is the runtime folder for the packaged copy (verify.ps1)."""

    def test_job_preserves_child_exit_code(self):
        import subprocess
        folder = Path(worker.__file__).resolve().parents[1]
        for code in (0, 37):
            child = subprocess.run([sys.executable, "-I", "-B", "-c",
                f"import sys; sys.path.insert(0, {str(folder)!r}); "
                f"import bridge; bridge.job_guard().Detach(); raise SystemExit({code})"],
                timeout=60, creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(child.returncode, code)


class Hooks(Isolated):
    def run_hooks(self, event):
        ctx = TaskContext({}, None)
        return asyncio.run(run_hooks(hooks.registry().brain_messages, ctx, event))

    def test_observe_replace_drop_inject(self):
        say = {"type": "say", "data": {"text": "hi"}}
        self.assertEqual(self.run_hooks(say), ([say], False))
        hooks.on_brain_message("other")(lambda ctx, e: hooks.DROP)
        self.assertEqual(self.run_hooks(say), ([say], False))
        hooks.on_brain_message("say")(lambda ctx, e: [e, {"type": "extra", "data": {}}])
        out, changed = self.run_hooks(say)
        self.assertTrue(changed)
        self.assertEqual([e["type"] for e in out], ["say", "extra"])

        async def drop(ctx, e):
            return hooks.DROP
        hooks.on_brain_message("extra")(drop)
        self.assertEqual([e["type"] for e in self.run_hooks(say)[0]], ["say"])

    def test_a_failing_hook_passes_the_message_on(self):
        hooks.on_brain_message(lambda ctx, e: 1 / 0)
        say = {"type": "say", "data": {"text": "hi"}}
        self.assertEqual(self.run_hooks(say)[0], [say])


class Control(Isolated):
    def test_unknown_and_malformed_lines_are_ignored(self):
        seen = []
        hooks.on_op("ping")(lambda ctx, msg: seen.append(msg["n"]))
        hooks.on_op("boom")(lambda ctx, msg: 1 / 0)
        channel = ControlChannel(None, None)
        ctx = TaskContext({}, None)
        channel.ctx = ctx
        for line in (b"not json\n", b"[1]\n", b'{"op": 5}\n', b'{"op": "nope"}\n', b'{"op": "boom"}\n',
                     json.dumps({"op": "ping", "n": 1}).encode() + b"\n"):
            channel.dispatch(line)
        self.assertEqual(seen, [1])
        self.assertFalse(ctx.stopping)
        channel.dispatch(b'{"op": "stop"}\n')
        self.assertTrue(ctx.stopping)


if __name__ == "__main__":
    unittest.main()
