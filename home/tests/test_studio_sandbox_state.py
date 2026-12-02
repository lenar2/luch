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
        self.body={"id":self.app,"intent_key":"b"*32,"synthetic_consent":True}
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
    def test_deletion_cascades(self):
        self.start()
        with self.c:self.c.execute("DELETE FROM users WHERE id='a'")
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM studio_sandbox_jobs").fetchone()[0],0)
if __name__=="__main__":unittest.main(verbosity=2)
