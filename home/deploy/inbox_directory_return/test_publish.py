from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import publish as release


class Release(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root/"home"
        for name in release.PINS:
            dst = self.base/name
            dst.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(Path("/opt/luch-home-aws-r1-20261206")/name,dst)
        # Reconstruct the exact pinned preimage if this fixture is run after activation.
        self.enterContext(patch.object(release,"BASE",self.base))
        self.versions = release.outputs()
        release.replace(self.versions,list(release.PINS),0)
        self.enterContext(patch.object(release,"STATE",self.root/"journal"))
        self.enterContext(patch.object(release,"LOCKS",[self.root/"home.lock"]))
        self.enterContext(patch.object(release.os,"geteuid",return_value=0))
        self.enterContext(patch.object(release,"assert_service_source"))
        self.enterContext(patch.object(release,"health"))
        self.pid = 81
        self.loaded = 0
        self.enterContext(patch.object(release,"read_pid",side_effect=lambda:self.pid))
        self.restart = self.enterContext(patch.object(release,"run",side_effect=self.run_command))
        self.check = self.enterContext(patch.object(release,"proof",side_effect=self.proof))

    def run_command(self,*args):
        self.assertEqual(args,("systemctl","restart",release.UNIT))
        sides={release.PINS[n].index(release.digest((self.base/n).read_bytes())) for n in release.BACKEND}
        self.assertEqual(len(sides),1)
        self.loaded=sides.pop()
        self.pid+=1

    def proof(self,versions,side):
        self.assertEqual(self.loaded,side)
        for name in release.PINS:
            self.assertEqual((self.base/name).read_bytes(),versions[name][side])
        return True

    def test_apply_and_undo_are_idempotent(self):
        for mode,expected in (("apply","published"),("apply","published"),("rollback","rolled_back"),("rollback","rolled_back")):
            self.assertEqual(release.execute(mode)["status"],expected)
        self.assertEqual(self.restart.call_count,2)

    def test_drift_no_overwrite(self):
        victim=self.base/release.BACKEND[1]
        victim.write_bytes(b"concurrent version")
        with self.assertRaisesRegex(RuntimeError,"Source drift"):
            release.execute("apply")
        self.assertEqual(victim.read_bytes(),b"concurrent version")
        self.restart.assert_not_called()

    def test_undo_on_failed_verification(self):
        def proof(versions,side):
            if side: raise IOError("simulated connection failure")
            return self.proof(versions,side)
        self.check.side_effect=proof
        with self.assertRaises(IOError):
            release.execute("apply")
        self.assertEqual(release.json.loads((release.STATE/"state.json").read_bytes())["status"],"rolled_back")
        self.assertEqual(self.restart.call_count,2)

    def test_exception_during_backend_copy_restores_every_file(self):
        write=release.atomic
        failed=False
        def injected(path,data,*args):
            nonlocal failed
            if path==self.base/release.BACKEND[1] and not failed:
                failed=True
                raise OSError("simulated write failure")
            return write(path,data,*args)
        with patch.object(release,"atomic",side_effect=injected),self.assertRaises(OSError):
            release.execute("apply")
        self.proof(self.versions,0)

    def test_resume_service_changed_before_writing_both_modules(self):
        release.STATE.mkdir()
        release.write_state({"pending":"apply","pid_before":79,"backend_was_changed":True})
        self.assertEqual(release.execute("apply")["status"],"published")
        self.assertEqual(self.restart.call_count,1)

    def test_resume_after_restart_without_restarting_again(self):
        release.STATE.mkdir()
        release.write_state({"pending":"apply","pid_before":80,"restart_from_pid":80,"backend_was_changed":True})
        release.replace(self.versions,release.BACKEND,1)
        self.loaded=1
        self.assertEqual(release.execute("apply")["status"],"published")
        self.restart.assert_not_called()

    def test_undo_after_only_one_file_was_published(self):
        release.STATE.mkdir()
        release.write_state({"pending":"apply","pid_before":81,"backend_was_changed":True})
        release.replace(self.versions,release.BACKEND[:1],1)
        self.assertEqual(release.execute("rollback")["status"],"rolled_back")
        self.proof(self.versions,0)

    def test_undo_on_pristine_source_leaves_no_journal(self):
        self.assertEqual(release.execute("rollback"),{"status":"already_original"})
        self.assertFalse(release.STATE.exists())
        self.restart.assert_not_called()


if __name__=="__main__":
    unittest.main()
