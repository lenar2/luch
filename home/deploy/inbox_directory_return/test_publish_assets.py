import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import publish_assets as release


class StaticRelease(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.base = root/"home"
        for name in release.PINS:
            dest = self.base/name
            dest.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(Path("/opt/luch-home-aws-r1-20261206")/name,dest)
        self.enterContext(patch.object(release,"BASE",self.base))
        self.versions = release.outputs()
        release.replace(self.versions,release.FRONTEND,0)
        self.enterContext(patch.object(release,"STATE",root/"journal"))
        self.enterContext(patch.object(release,"LOCKS",[root/"home.lock"]))
        self.enterContext(patch.object(release.os,"geteuid",return_value=0))
        self.enterContext(patch.object(release,"assert_service_source"))
        self.enterContext(patch.object(release,"read_pid",return_value=123))
        self.enterContext(patch.object(release,"run",side_effect=AssertionError("Unexpected service operation")))
        self.proof = self.enterContext(patch.object(release,"proof",side_effect=self.verify))

    def verify(self,versions,side):
        self.assertEqual(list(release.PINS),["frontend/app.js","frontend/core-settings-panel.js"])
        for name in release.PINS:
            self.assertEqual((self.base/name).read_bytes(),versions[name][side])

    def test_publish_repeat_rollback_repeat(self):
        for mode,status in (("apply","published"),("apply","published"),("rollback","rolled_back"),("rollback","rolled_back")):
            self.assertEqual(release.execute(mode),{"status":status,"pid_before":123,"pid":123,"files":2})

    def test_pristine_undo_creates_no_journal(self):
        self.assertEqual(release.execute("rollback"),{"status":"already_original"})
        self.assertFalse(release.STATE.exists())

    def test_partial_application_recovers(self):
        release.STATE.mkdir()
        release.write_state({"pending":"apply","pid_before":123})
        release.replace(self.versions,release.FRONTEND[:1],1)
        self.assertEqual(release.execute("apply")["status"],"published")
        self.verify(self.versions,1)

    def test_partial_application_can_be_undone(self):
        release.STATE.mkdir()
        release.write_state({"pending":"apply","pid_before":123})
        release.replace(self.versions,release.FRONTEND[:1],1)
        self.assertEqual(release.execute("rollback")["status"],"rolled_back")
        self.verify(self.versions,0)

    def test_drift_preserves_another_release(self):
        p=self.base/release.FRONTEND[1]
        p.write_bytes(b"newer generation")
        with self.assertRaisesRegex(RuntimeError,"Source drift"):
            release.execute("apply")
        self.assertEqual(p.read_bytes(),b"newer generation")

    def test_failed_public_readback_restores_both_files(self):
        def check(versions,side):
            if side:
                raise IOError("simulated public read failure")
            self.verify(versions,side)
        self.proof.side_effect=check
        with self.assertRaises(IOError):
            release.execute("apply")
        self.assertEqual(json.loads((release.STATE/"state.json").read_bytes())["status"],"rolled_back")
        self.verify(self.versions,0)

    def test_interrupted_second_write_restores_first(self):
        write=release.atomic
        bad=self.base/release.FRONTEND[1]
        def injected(p,data,*args):
            if p==bad and data==self.versions[release.FRONTEND[1]][1]:
                raise OSError("simulated write failure")
            write(p,data,*args)
        with patch.object(release,"atomic",side_effect=injected),self.assertRaises(OSError):
            release.execute("apply")
        self.verify(self.versions,0)


if __name__=="__main__":
    unittest.main()
