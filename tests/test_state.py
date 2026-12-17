"""Exercise state round trips and concurrent-push refusal with a local bare remote."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/state.py"


class StateTests(unittest.TestCase):
    def test_state_roundtrip_and_stale_push_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            remote, clone = root / "remote.git", root / "clone"
            def git(*args, cwd=root):
                return subprocess.run(["git",*args],cwd=cwd,check=True,capture_output=True,text=True)
            git("init","--bare",str(remote))
            git("clone",str(remote),str(clone))
            git("config","user.name","Test",cwd=clone)
            git("config","user.email","test@example.invalid",cwd=clone)
            (clone/"README").write_text("synthetic test")
            git("add","README",cwd=clone)
            git("commit","-m","Initial",cwd=clone)
            git("push","origin","HEAD",cwd=clone)
            def state(action, folder="workspace", marker="head"):
                return subprocess.run([os.sys.executable,str(SCRIPT),action,"--workspace",folder,"--marker",marker],
                                      cwd=clone,capture_output=True,text=True)
            self.assertEqual(state("restore").returncode,0)
            work = clone/"workspace"
            (work/"reports").mkdir()
            (work/"reports/latest.json").write_text('{"run":1}')
            (work/".env").write_text("DO_NOT_PERSIST=test")
            saved = state("save")
            self.assertEqual(saved.returncode,0,saved.stderr)
            restored = state("restore","restored","head2")
            self.assertEqual(restored.returncode,0,restored.stderr)
            self.assertEqual((clone/"restored/reports/latest.json").read_text(),'{"run":1}')
            self.assertFalse((clone/"restored/.env").exists())
            (work/"reports/latest.json").write_text('{"run":2}')
            self.assertEqual(state("save").returncode,0)
            (clone/"restored/reports/latest.json").write_text('{"run":3}')
            stale = state("save","restored","head2")
            self.assertNotEqual(stale.returncode,0)
            self.assertIn("failed: push",stale.stderr)
