"""Contract tests on a patched staging tree. Never imports the running service."""
import ast
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
import tempfile
import threading
import time
from types import SimpleNamespace as NS
import unittest
import uuid

root = Path(sys.argv.pop(1)).resolve() / 'app'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"app"))
import workspace_revision as rev

def extract(name, functions, **bindings):
    source = ast.parse((root/(name+".py")).read_text())
    body = [node for node in source.body if isinstance(node,ast.FunctionDef) and node.name in functions]
    assert len(body) == len(functions)
    config = dict(globals(),**bindings)
    exec(compile(ast.Module(body=body,type_ignores=[]),name,"exec"),config)
    return NS(**{k:config[k] for k in functions})

def isolated_db(path):
    c=sqlite3.connect(path)
    c.executescript("""
      CREATE TABLE browser_agent_links(telegram_uid,account_id);
      CREATE TABLE inbox(uid,update_id,execution_subject,message,task_label,created,state,
          result,response_completed,outbound_outcome);
      CREATE TABLE tg_core_task(uid,update_id,account,phase,operation,verdict);
      CREATE TABLE tg_other_task(uid,id,subject,phase,kind,intent,binding,prior);
      CREATE TABLE tg_long_job(uid,update_id,subject,phase,detached,control_intent,origin);
      CREATE TABLE recoverable_results(uid,update_id,account);
      INSERT INTO browser_agent_links VALUES(1,'A'),(2,'B');
      INSERT INTO inbox VALUES(1,1,'A','one',NULL,1,'DELIVERED','one result',1,NULL),
         (2,1,'B','private',NULL,2,'DELIVERED','other',1,NULL),
         (1,3,'A','ongoing',NULL,3,'ACTIVE',NULL,0,NULL);
      INSERT INTO tg_core_task VALUES(1,1,'A','DONE','op1','VERIFIED'),(2,1,'B','DONE','op2','VERIFIED');
      INSERT INTO tg_other_task VALUES(1,3,'A','ACTIVE','other','run','test-link',NULL);
      INSERT INTO recoverable_results VALUES(1,1,'A'),(2,1,'B');
    """)
    c.close()

# Load only projection code. Replace the DB default before any call.
tg = NS()
exec(compile((root/'telegram_task_workspace.py').read_text(),'projection','exec'),tg.__dict__)
tg.read.__kwdefaults__.pop('db_path')
sys.modules['goal_continuity']=NS(actions=lambda *args: [])
def ident(n):
    return str(uuid.UUID(int=n))

class Workspace(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db=Path(self.temp.name)/"test.db"
        isolated_db(self.db)
        self.c=c=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        c.row_factory=sqlite3.Row
        c.executescript("""
            CREATE TABLE home_recovery_scopes(user_id,subject,client,resource,scope UNIQUE,
                                               UNIQUE(user_id,subject,client,resource));
            INSERT INTO home_recovery_scopes VALUES('U','A','client','public','scope');
            CREATE TABLE home_recovery_tasks(scope,id,intent,created,state,operation,result,next_try,surface,
                                              workflow,delivery,delivery_activity,PRIMARY KEY(scope,id));
            CREATE TABLE home_telegram_delivery(scope,id,operation,state,telegram_message_id);
        """)
        self.blocked={"tools":[{"name":n,"available":n not in ("task_submit","task_status","job_status")}
                        for n in ["task_submit","task_status","job_status"]+["fixture"+str(i) for i in range(74)]]}
        self.ready={"tools":[{"name":n,"available":True} for n in rev.REQUIRED]}
        self.binding={"subject":"A","catalog":self.blocked}
        self.core=NS(lock=threading.RLock(),CLIENT_ID="client",mcp=NS(ENDPOINTS={"public":"public"}),
            _binding=lambda *args:(None,self.binding),workspace_discovery=lambda b:self.ready)
        self.wake=threading.Event()
        self.sources=NS(belongs=lambda owner,i:tg.belongs(owner,i,db_path=self.db),
            read=lambda owner,**kw:tg.read(owner,db_path=self.db,**kw), merge=tg.merge)
        self.r=extract("recovery_tasks",["available","account_scope","source","history","submit"],
             telegram_task_workspace=self.sources,goal_continuity=NS(subject=lambda *args:"A"),
             revisions=rev,home_issue_workflow=NS(parse=lambda text:None),
             home_checklist=NS(checklist_plan=lambda text:(None,None)),
             extension_consent=NS(task_text=lambda text:True),home_goal_bridge=NS(project=lambda *args:None),
             UUID=re.compile(r"[0-9a-f-]{36}"),secrets=NS(token_hex=lambda n:'fixture'),
             wake=self.wake,OPEN_STATES=())
        self.args=(self.core,self.c,"U","sid")
        self.intent={"id":ident(1),"scope":"scope","text":"list"}
        self.query={"view":"workspace-history","source":"all","q":""}
        self.check={"view":"task-availability","scope":"scope"}

    def test_gate_and_duplicate_delivery(self):
        code,s=self.r.history(*self.args,{})
        self.assertEqual((code,s['available'],s["task_gate"]["connected"]),(200,False,True))
        self.assertEqual(set(s["task_gate"]["blocked"]),set(rev.REQUIRED))
        self.assertEqual(self.r.submit(*self.args,self.intent)[0],503)
        self.c.rollback()
        self.assertFalse(self.wake.is_set())
        self.assertTrue(self.r.history(*self.args,self.check)[1]["available"])
        self.assertFalse(self.wake.is_set())
        self.assertEqual(self.r.submit(*self.args,self.intent)[0],202)
        self.assertTrue(self.wake.is_set())
        self.wake.clear()
        ack=self.r.submit(*self.args,self.intent,panel_subject="A")
        self.assertTrue(ack[1]["replayed_receipt"])
        self.assertFalse(self.wake.is_set())
        self.assertEqual(self.r.submit(*self.args,dict(self.intent,text="changed"))[0],409)
        self.c.rollback()
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM home_recovery_tasks").fetchone()[0],1)

    def test_deleted_and_cross_channel_ids_cannot_be_submitted_as_new(self):
        self.binding["catalog"]=self.ready
        self.assertEqual(self.r.submit(*self.args,self.intent)[0],202)
        self.wake.clear()
        self.c.execute("UPDATE home_recovery_tasks SET state='DELETED'")
        self.c.commit()
        self.assertEqual(self.r.submit(*self.args,self.intent)[0],409)
        self.c.rollback()
        target=tg.stable_id("A",1,3)
        for cleared in (False,True):
            if cleared:
                with sqlite3.connect(self.db) as c:
                    c.execute("UPDATE tg_other_task SET phase='CLEARED' WHERE id=3")
            self.assertEqual(self.r.submit(*self.args,dict(self.intent,id=target))[0],409)
            self.c.rollback()
        self.assertFalse(self.wake.is_set())

    def test_recheck_fences_scope_and_late_auth(self):
        self.assertEqual(self.r.history(*self.args,dict(self.check,scope="other"))[0],403)
        self.assertEqual(self.r.history(*self.args,self.check,panel_subject="A")[0],400)
        def rotate(b):
            self.binding=dict(b,subject="B")
            return self.ready
        self.core.workspace_discovery=rotate
        self.assertEqual(self.r.history(*self.args,self.check)[0],403)
        self.assertFalse(self.r.available(self.binding))

    def test_catalogue_rejects_missing_ambiguous_disabled_and_unconfirmed(self):
        for meta,reason in [({},"unconfirmed"),({"luch/enabled":False},"disabled"),
                ({"luch/preferenceState":"USER_DISABLED"},"disabled"),
                ({"luch/availability":"PENDING","luch/enabled":True},"unavailable")]:
            row=rev.describe({"name":"task_submit","_meta":meta},set())
            self.assertEqual((row["available"],row["reason"]),(False,reason))
        self.assertFalse(rev.availability({"catalog":{"tools":self.ready["tools"]*2}})["available"])
        self.assertFalse(rev.availability(None)["available"])

    def test_history_cursor_deletion_filter_and_owner(self):
        rows=[("scope",ident(i),"row",i,"VERIFIED","answer","home") for i in range(10,55)]
        self.c.executemany("INSERT INTO home_recovery_tasks(scope,id,intent,created,state,result,surface) VALUES(?,?,?,?,?,?,?)",rows)
        self.c.execute("INSERT INTO home_recovery_tasks(scope,id,intent,created,state,result,surface) VALUES(?,?,?,?,?,?,?)",
                       ("scope",ident(60),"private",60,"VERIFIED","no","extension"))
        self.c.commit()
        first=self.r.history(*self.args,self.query)[1]
        second=self.r.history(*self.args,dict(self.query,cursor=first["next_cursor"]))[1]
        third=self.r.history(*self.args,dict(self.query,cursor=second["next_cursor"]))[1]
        allrows=first["tasks"]+second["tasks"]+third["tasks"]
        self.assertEqual(len(set(t["id"] for t in allrows)),47)
        self.assertIsNone(third["next_cursor"])
        self.assertFalse(any(t["intent"]=="private" for t in allrows))
        self.assertEqual(self.r.history(*self.args,dict(self.query,q="a",cursor=first["next_cursor"]))[0],409)
        self.assertEqual(self.r.history(*self.args,dict(self.query,source="extension"))[0],400)
        page=self.r.history(*self.args,dict(self.query,q="ONE RESULT",source="telegram"))[1]
        self.assertEqual([x['result'] for x in page['tasks']],['one result'])
        self.c.execute("UPDATE home_recovery_tasks SET state='DELETED' WHERE id=?",(ident(12),))
        self.c.commit()
        self.assertEqual(self.r.history(*self.args,dict(self.query,cursor=first["next_cursor"]))[0],409)
        self.assertIsNone(self.r.history(*self.args,{"view":"workspace-task","id":ident(12)})[1]["task"])

    def test_telegram_version_compare_and_set_in_original_transaction(self):
        target=tg.stable_id("A",1,3)
        call=self.r.history(*self.args,{"view":"workspace-task","id":target})[1]["task"]
        effects=[]
        def perform(*args):
            effects.append(1)
            return "edited",None
        ctrl=extract("goal_continuity",["apply","validate"],workspace=tg,DB=self.db,
            ACTIONS=["edit"],actions=lambda *args:["edit"],current_origin=lambda *args:"test-link",
            engine=lambda name:NS(apply=perform))
        req=dict(id=target,action="edit",text="updated",requestId=ident(18),base_revision=call["base_revision"])
        self.assertEqual(ctrl.apply("A",req)[0],200)
        self.assertTrue(ctrl.apply("A",req)[1]["replayed_receipt"])
        self.assertEqual(ctrl.apply("A",dict(req,text="other"))[0],409)
        self.assertEqual(ctrl.apply("A",dict(req,requestId=ident(19)))[0],409)
        self.assertEqual(ctrl.apply("B",req)[0],404)
        self.assertEqual(len(effects),1)
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE tg_other_task SET phase='CLEARED' WHERE id=3")
        self.assertIsNone(tg.read("A",exact=target,db_path=self.db))
        self.assertEqual(ctrl.apply("A",req)[0],404)
        self.assertEqual(len(effects),1)

    def test_no_alias_or_partial_history_fallback(self):
        self.sources.read=lambda *a,**kw: (_ for _ in ()).throw(sqlite3.OperationalError())
        self.assertEqual(self.r.history(*self.args,self.query)[0],503)
        self.assertFalse(self.r.history(*self.args,{})[1]['telegram_history_available'])
        self.assertEqual(self.r.history(*self.args,{},panel_subject="B")[0],403)

if __name__=="__main__":
    unittest.main()
