"""SQLite-only launch state tests. No HTTP, OAuth, Docker or real resource access."""
import os,pathlib,sqlite3,sys,unittest
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"app"))
import developer_studio as studio
import studio_sandbox as jobs
class LaunchState(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:")
        self.c.row_factory=sqlite3.Row
        self.c.execute("PRAGMA foreign_keys=ON")
        self.c.execute("CREATE TABLE users(id TEXT PRIMARY KEY)")
        self.c.executemany("INSERT INTO users VALUES(?)",[("a",),("b",)])
        studio.initialize(self.c);self.c.commit()
        self.data={"name":"Test","redirect_uri":"https://app.invalid/callback","requested_scope":"files_read","description":"Example","intent_key":"a"*32}
        self.app=studio.post(self.c,"a","/api/studio/register",self.data)[1]["id"]
        self.body={"id":self.app,"intent_key":"b"*32,"synthetic_consent":True,"configuration_digest":studio.configuration_digest(studio.sdk_config(self.c,"a",self.app))}
        self.env=patch.dict(os.environ,{"LUCH_STUDIO_ISOLATED_SANDBOX":"1"})
        self.env.start()
    def tearDown(self):
        self.env.stop();self.c.close()
    def start(self,body=None,uid="a"):
        return studio.post(self.c,uid,"/api/studio/sandbox/start",body or self.body)
    def test_disabled_default(self):
        with patch.dict(os.environ,{"LUCH_STUDIO_ISOLATED_SANDBOX":""}):
            self.assertEqual(self.start()[0],503)
            self.assertIsNone(jobs.claim(self.c))
    def test_consent_and_owner(self):
        self.assertEqual(self.start({**self.body,"synthetic_consent":False})[0],400)
        self.assertEqual(self.start({**self.body,"grant":True})[0],400)
        self.assertEqual(self.start(uid="b")[0],404)
        self.assertIsNone(jobs.view(self.c,"b",self.app))
    def test_idempotent_claim_failure(self):
        st,r=self.start();self.assertEqual(st,202)
        self.assertEqual(self.start(),(200,r))
        self.assertEqual(self.start({**self.body,"intent_key":"c"*32})[0],409)
        job,uid,m=jobs.claim(self.c)
        self.assertEqual((job,uid,m["app_id"]),(self.body["intent_key"],"a",self.app))
        self.assertIsNone(jobs.claim(self.c))
        self.assertFalse(jobs.finish(self.c,job,"b",m,None))
        self.assertFalse(jobs.finish(self.c,job,uid,m,None))
        self.assertEqual(jobs.view(self.c,uid,self.app)["status"],"failed")
        self.assertIsNone(studio.sandbox_receipt(self.c,uid,self.app))
        self.assertEqual(self.start()[1]["status"],"failed")
        self.assertEqual(self.start({**self.body,"intent_key":"c"*32})[0],202)
    def test_config_change_cancels_queued(self):
        self.start()
        x={k:v for k,v in self.data.items() if k!="intent_key"}
        studio.post(self.c,"a","/api/studio/configure",{**x,"id":self.app,"name":"Changed"})
        self.assertIsNone(jobs.claim(self.c))
        self.assertEqual(jobs.view(self.c,"a",self.app)["status"],"stale")
        self.assertEqual(self.start()[0],409)
    def test_consent_exact_saved_configuration(self):
        old=self.body.copy()
        self.assertEqual(studio.view(self.c,"a")["apps"][0]["configuration_digest"],old["configuration_digest"])
        x={k:v for k,v in self.data.items() if k!="intent_key"}
        studio.post(self.c,"a","/api/studio/configure",{**x,"id":self.app,"redirect_uri":"https://app.invalid/new"})
        self.assertEqual(self.start(old)[0],409)
        self.assertIsNone(jobs.claim(self.c))
        new={**old,"configuration_digest":studio.configuration_digest(studio.sdk_config(self.c,"a",self.app))}
        self.assertEqual(self.start({k:v for k,v in new.items() if k!="configuration_digest"})[0],400)
        self.assertEqual(self.start({**new,"configuration_digest":"bad"})[0],400)
        self.assertEqual(self.start(new)[0],202)
        self.assertEqual(self.start(new)[0],200)
        self.assertEqual(jobs.claim(self.c)[2]["redirect_uri"],"https://app.invalid/new")
    def test_edit_revision_guards_all_form_fields_without_changing_sandbox_identity(self):
        path = "/api/studio/configure"
        original = studio.view(self.c, "a")["apps"][0]
        body = {key: self.data[key] for key in ("name", "redirect_uri", "requested_scope", "description")}
        draft = {**body, "id": self.app, "draft_revision": original["draft_revision"]}
        edited = {**draft, "description": "New description"}
        self.assertEqual(studio.post(self.c, "b", path, edited)[0], 404)
        self.assertEqual(studio.post(self.c, "a", path, {**edited, "draft_revision": None})[0], 400)
        self.assertEqual(studio.post(self.c, "a", path, edited)[0], 200)
        saved = studio.view(self.c, "a")["apps"][0]
        self.assertNotEqual(saved["draft_revision"], original["draft_revision"])
        self.assertEqual(saved["configuration_digest"], original["configuration_digest"])
        stale = {**draft, "redirect_uri": "https://app.invalid/new"}
        self.assertEqual(studio.post(self.c, "a", path, stale), (409, {"ok": False, "error": "draft_changed"}))
        self.assertEqual(studio.view(self.c, "a")["apps"][0], saved)
        stale.pop("draft_revision")
        self.assertEqual(studio.post(self.c, "a", path, stale)[0], 200)
    def test_preview_preserves_existing_transaction(self):
        self.c.execute("UPDATE studio_apps SET name='Uncommitted' WHERE id=?",(self.app,))
        self.assertEqual(studio.view(self.c,"a")["apps"][0]["name"],"Uncommitted")
        self.assertTrue(self.c.in_transaction)
        self.c.rollback()
        self.assertEqual(studio.view(self.c,"a")["apps"][0]["name"],self.data["name"])
    def test_interrupted_no_automatic_replay(self):
        self.assertEqual(self.start()[0],202)
        job,uid,m=jobs.claim(self.c)
        self.assertEqual(jobs.recover_interrupted(self.c),1)
        self.assertEqual(jobs.recover_interrupted(self.c),0)
        self.assertEqual(jobs.view(self.c,uid,self.app)["status"],"interrupted")
        self.assertIsNone(jobs.claim(self.c))
        self.assertFalse(jobs.finish(self.c,job,uid,m,None))
        self.assertIsNone(studio.sandbox_receipt(self.c,uid,self.app))
        self.assertEqual(self.start()[1]["status"],"interrupted")
        self.assertEqual(self.start({**self.body,"intent_key":"c"*32})[0],202)
        self.assertEqual(jobs.claim(self.c)[0],"c"*32)
    def test_recovery_leaves_queued_untouched(self):
        self.assertEqual(self.start()[0],202)
        self.assertEqual(jobs.recover_interrupted(self.c),0)
        self.assertEqual(jobs.view(self.c,"a",self.app)["status"],"queued")
        self.assertEqual(jobs.claim(self.c)[0],self.body["intent_key"])
        with patch.dict(os.environ,{"LUCH_STUDIO_ISOLATED_SANDBOX":""}):
            self.assertEqual(jobs.recover_interrupted(self.c),0)
        self.assertEqual(jobs.view(self.c,"a",self.app)["status"],"running")
    def test_deletion_cascades(self):
        self.start()
        with self.c:self.c.execute("DELETE FROM users WHERE id='a'")
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM studio_sandbox_jobs").fetchone()[0],0)
class WorkerLifecycle(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp=tempfile.TemporaryDirectory()
        self.db=pathlib.Path(self.tmp.name)/"home.sqlite"
        self.env=patch.dict(os.environ,{"LUCH_STUDIO_ISOLATED_SANDBOX":"1"})
        self.env.start()
        self.c=sqlite3.connect(self.db)
        self.c.row_factory=sqlite3.Row
        self.c.execute("PRAGMA foreign_keys=ON")
        self.c.execute("CREATE TABLE users(id TEXT PRIMARY KEY)")
        self.c.execute("INSERT INTO users VALUES('a')")
        studio.initialize(self.c);self.c.commit()
    def tearDown(self):
        self.c.close();self.env.stop();self.tmp.cleanup()
    def queue(self,key):
        data={"name":"Test","redirect_uri":"https://app.invalid/callback","requested_scope":"files_read","description":"Example","intent_key":key*32}
        app=studio.post(self.c,"a","/api/studio/register",data)[1]["id"]
        self.assertEqual(studio.post(self.c,"a","/api/studio/sandbox/start",{"id":app,"intent_key":key*32,"synthetic_consent":True,"configuration_digest":studio.configuration_digest(studio.sdk_config(self.c,"a",app))})[0],202)
        return app
    def test_consent_preview_uses_one_database_snapshot(self):
        self.assertEqual(self.c.execute("PRAGMA journal_mode=WAL").fetchone()[0], "wal")
        config = {
            "name": "Reader A", "redirect_uri": "https://app.invalid/original",
            "requested_scope": "files_read", "description": "Example",
        }
        status, registered = studio.post(self.c, "a", "/api/studio/register", {
            **config, "intent_key": "a" * 32,
        })
        self.assertEqual(status, 201)
        app_id = registered["id"]
        original_digest = studio.configuration_digest(studio.sdk_config(self.c, "a", app_id))
        read_config = studio.sdk_config
        edited = {**config, "id": app_id, "redirect_uri": "https://app.invalid/edited"}

        def commit_edit_then_read(*args):
            writer = sqlite3.connect(self.db, timeout=1)
            writer.row_factory = sqlite3.Row
            try:
                self.assertEqual(studio.post(writer, "a", "/api/studio/configure", edited)[0], 200)
            finally:
                writer.close()
            return read_config(*args)

        with patch.object(studio, "sdk_config", side_effect=commit_edit_then_read):
            preview = studio.view(self.c, "a")["apps"][0]
        self.assertFalse(self.c.in_transaction)
        self.assertEqual(preview["redirect_uri"], config["redirect_uri"])
        launch = {
            "id": app_id, "intent_key": "b" * 32, "synthetic_consent": True,
            "configuration_digest": preview["configuration_digest"],
        }
        self.assertEqual(studio.post(self.c, "a", "/api/studio/sandbox/start", launch),
                         (409, {"ok": False, "error": "configuration_changed"}))
        self.assertEqual(preview["configuration_digest"], original_digest)
        self.assertIsNone(jobs.claim(self.c))

        fresh = studio.view(self.c, "a")["apps"][0]
        self.assertEqual(fresh["redirect_uri"], edited["redirect_uri"])
        launch["configuration_digest"] = fresh["configuration_digest"]
        self.assertEqual(studio.post(self.c, "a", "/api/studio/sandbox/start", launch)[0], 202)
        self.assertEqual(jobs.claim(self.c)[2]["redirect_uri"], edited["redirect_uri"])
    def test_exclusive_lock_refuses_second_worker(self):
        import studio_sandbox_worker as worker
        app=self.queue("a")
        with worker.worker_lock(self.db):
            self.assertIsNotNone(jobs.claim(self.c))
            with self.assertRaisesRegex(RuntimeError,"already active"):
                worker.run(self.db,self.db,self.db)
            self.assertEqual(jobs.view(self.c,"a",app)["status"],"running")
        self.assertEqual(worker.run(self.db,self.db,self.db),0)
        self.assertEqual(jobs.view(self.c,"a",app)["status"],"interrupted")
        self.assertEqual(worker.run(self.db,self.db,self.db),0)
    def test_watch_drains_queue_without_retry(self):
        import studio_sandbox_worker as worker
        a=self.queue("a")
        b=self.queue("b")
        calls=[]
        def fixture(stage,sdk,manifest):
            calls.append(manifest["app_id"])
            raise SystemExit(2)
        original=worker.process_one
        with patch.object(worker,"process_one",side_effect=lambda c,stage,sdk:original(c,stage,sdk,runner=fixture)):
            with patch.object(worker.time,"sleep",side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    worker.run(self.db,self.db,self.db,watch=True)
        self.assertEqual(calls,[a,b])
        self.assertEqual(jobs.view(self.c,"a",a)["status"],"failed")
        self.assertEqual(jobs.view(self.c,"a",b)["status"],"failed")
        self.assertIsNone(studio.sandbox_receipt(self.c,"a",a))
        self.assertIsNone(studio.sandbox_receipt(self.c,"a",b))
        self.assertEqual(worker.run(self.db,self.db,self.db),0)
if __name__=="__main__":unittest.main(verbosity=2)
