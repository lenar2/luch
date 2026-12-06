"""Isolated transaction tests using the existing two-gateway process/mount fixture."""
import copy
import io
import json
import tarfile
import unittest
from unittest.mock import patch

import activate_app as app
import test_r7

class F315Transaction(unittest.TestCase):
    def setUp(self):
        fx = test_r7.Release('test_install_all_fifteen_then_idempotent_retry')
        self.fixture = fx
        fx.setUp()
        self.addCleanup(fx.doCleanups)
        self.files = {k: v for k,v in fx.files.items() if k in app.F315_KEYS}
        self.assertEqual(len(self.files), 3)
        self.unrelated = {k: app.read_source(app.path_for(k)) for k in fx.files if k not in self.files}
        def verify_unrelated():
            self.assertEqual(self.unrelated, {k: app.read_source(app.path_for(k)) for k in self.unrelated})
        self.addCleanup(verify_unrelated)
        for key,value in [('F315',True),('R7_ARCHIVE',app.ARCHIVE)]:
            change = patch.object(app,key,value)
            change.start()
            self.addCleanup(change.stop)

    def parse(self, data):
        records = {}
        entries = {}
        for key,pair in data.items():
            for side,field in [('prior','preimage'),('next','candidate')]:
                b = pair[side]
                records.setdefault(key,{})[field] = app.sha(b) if b is not None else None
                if b is not None:
                    entries[side+'/'+key] = b
        manifest = entries['manifest.json'] = json.dumps({'files':records}).encode()
        with tarfile.open(app.ARCHIVE, 'w:gz') as archive:
            for key,b in entries.items():
                item = tarfile.TarInfo(key)
                item.size = len(b)
                archive.addfile(item, io.BytesIO(b))
        app.ARCHIVE_PIN = app.sha(app.ARCHIVE.read_bytes())
        with patch.object(app, 'MANIFEST_PIN', app.sha(manifest)):
            return app.pinned_package()

    def test_f315_exact_three_forward_retry_and_explicit_inverse(self):
        for side in ('next','prior'):
            data = self.files if side == 'next' else {k:dict(prior=v['next'],next=v['prior']) for k,v in self.files.items()}
            self.assertEqual(app.transact(self.parse(data)), 'application_release_verified')
            self.assertEqual(app.transact(data),'already_live')
            app.verify(self.files,side)
        self.assertEqual(self.fixture.count,2)

    def test_all_other_worker_targets_and_missing_preimages_are_excluded(self):
        for key in app.R7_KEYS - app.F315_KEYS:
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError,'shared Inbox only'):
                self.parse({**self.files,key:self.fixture.files[key]})
        for key in self.files:
            with self.subTest(key=key), self.assertRaisesRegex(RuntimeError,'shared Inbox only'):
                self.parse({k:v for k,v in self.files.items() if k!=key})
            with self.subTest(prior=key), self.assertRaisesRegex(RuntimeError,'preimage missing'):
                data=copy.deepcopy(self.files)
                data[key]['prior']=None
                self.parse(data)

    def test_partial_only_in_explicit_profile(self):
        with patch.object(app, 'F315',False), self.assertRaisesRegex(RuntimeError,'exact worker closure'):
            self.parse(self.files)

    def test_failed_ordinary_restart_restores_all_three(self):
        self.fixture.fail_start=True
        with self.assertRaises(RuntimeError):
            app.transact(self.parse(self.files))
        app.verify(self.files,'prior')

if __name__ == '__main__':
    unittest.main()
