import os
from pathlib import Path
import sys
import unittest
import subprocess

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"dist"/os.getenv("PC_STAGE","JumpMaster")/"runtime"))
from bridge import configure, control_script


class DesktopPolicy(unittest.TestCase):
    req = dict(task="Example", vendor="ollama", mode="dry-run", approved=True, model="vision")

    def test_offline_startup_skips_http_stack(self):
        subprocess.run(
            [sys.executable, "-I", "-B", "-c",
             "import bridge, sys; assert 'httpx' not in sys.modules"],
            check=True, timeout=15, creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def reject(self, **change):
        with self.assertRaises(ValueError):
            configure(self.req | change)

    def test_job_preserves_child_exit_code(self):
        for code in (0, 37):
            child = subprocess.run([sys.executable, "-I", "-B", "-c",
                f"import bridge; bridge.job_guard().Detach(); raise SystemExit({code})"],
                cwd=Path(sys.executable).parent, timeout=12, creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(child.returncode, code)

    def test_consent(self):
        self.reject(approved=False)
        self.reject(approved="true")

    def test_actions(self):
        self.reject(mode="drive")
        self.reject(mode="background", gesture=42, desktop=True, app="notepad", identity="123-456")
        self.reject(mode="background", gesture=42, app="freefall-fixture", identity="123-456")
        self.reject(mode="background")
        self.reject(mode="background",app="notepad")
        cfg=configure(self.req | dict(mode="background",app="notepad",identity="123-456"))
        self.assertTrue(cfg.confirmations)
        self.assertFalse(cfg.drive_allowed)

    def test_demo(self):
        self.reject(vendor="fake",app="notepad")
        self.reject(vendor="fake",mode="background")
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


if __name__=="__main__":
    unittest.main()
