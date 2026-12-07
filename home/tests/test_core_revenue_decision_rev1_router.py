"""A74 exact existing revenue/execution bindings and six REV1 schemas."""
import importlib.util,json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];REF=os.environ.get("LUCH_A74_SKILLS_REFERENCE")
def data():
    raw=subprocess.check_output(["node","--input-type=module","-e","import {REVENUE_REV1_DESCRIPTORS as descriptors,REVENUE_REV1_SKILLS as skills,REVENUE_REV1_INTENT_HINTS as hints,REVENUE_REV1_REQUIREMENTS as requirements} from './home/app/core_revenue_decision_rev1.mjs';console.log(JSON.stringify({descriptors,skills,hints,requirements}));"],cwd=ROOT,text=True)
    return json.loads(raw)
class RevenueSchemas(unittest.TestCase):
    def test_exact_fids_and_schemas(self):
        d=data();names=[x["name"] for x in d["descriptors"]]
        self.assertEqual(len(names),6);self.assertEqual(len(set(names)),6);self.assertEqual(set(d["requirements"]),set(names))
        self.assertEqual({fid for s in d["skills"] for fid in s["requirements"]},{"F418","F421","F422","F423","F428","F433"})
        self.assertEqual({name for s in d["skills"] for name in s["tools"]},set(names))
        try:
            from jsonschema import Draft202012Validator
        except ImportError:self.skipTest("optional verifier unavailable")
        for item in d["descriptors"]:Draft202012Validator.check_schema(item["inputSchema"])
@unittest.skipUnless(REF,"set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class RevenueRouter(unittest.TestCase):
    def setUp(self):
        self.root=Path(REF);spec=importlib.util.spec_from_file_location("existing_a74_router",self.root/"router.py")
        self.router=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.router);self.d=data()
        self.registry=json.loads((self.root/"registry.json").read_text())
    def fixture(self,profiles):
        tmp=tempfile.TemporaryDirectory();root=Path(tmp.name);(root/"registry.json").write_text(json.dumps(self.registry,ensure_ascii=False));shutil.copyfile(self.root/"provider-reads.json",root/"provider-reads.json")
        for p in profiles:
            dest=root/"profiles"/p["id"]/"SKILL.md";dest.parent.mkdir(parents=True);shutil.copyfile(self.root/"profiles"/p["id"]/"SKILL.md",dest)
        return tmp,root
    def test_existing_profiles_exact_append_only(self):
        profiles=[];visible=[]
        for skill in self.d["skills"]:
            p=next(x for x in self.registry["profiles"] if x["id"]==skill["id"]);profiles.append(p)
            self.assertTrue(set(skill["requirements"]).issubset(p["requirements"]));self.assertFalse(any(n in p["tools"] for n in skill["tools"]))
            p["tools"].extend(skill["tools"]);visible.extend({"name":n,"_meta":{"luch/enabled":True,"luch/availability":"AVAILABLE"}} for n in skill["tools"])
        tmp,root=self.fixture(profiles)
        try:
            for skill in self.d["skills"]:
                for fid in skill["requirements"]:
                    result=self.router.prepare_context(fid,visible,requirement_ids=[fid],max_suggested=0,root=root,ordinary=True)
                    row=next(x for x in result["skills"] if x["id"]==skill["id"]);self.assertEqual(row["related_visible_tools"],sorted(skill["tools"]))
                    self.assertEqual(result["functions"][0]["read_scope"],"UNMAPPED")
        finally:tmp.cleanup()
    def test_only_missing_hints_append(self):
        for skill in self.d["skills"]:
            p=next(x for x in self.registry["profiles"] if x["id"]==skill["id"])
            for hint in self.d["hints"][skill["id"]]:self.assertNotIn(skill["id"],[x["id"] for x in self.router.select(hint,skill["tools"],root=self.root,ordinary=True)])
            p["tools"].extend(skill["tools"]);p["triggers"].extend(self.d["hints"][skill["id"]])
        tmp,root=self.fixture([next(x for x in self.registry["profiles"] if x["id"]==s["id"]) for s in self.d["skills"]])
        try:
            for skill in self.d["skills"]:
                for hint in self.d["hints"][skill["id"]]:
                    row=next(x for x in self.router.select(hint,skill["tools"],root=root,ordinary=True) if x["id"]==skill["id"]);self.assertEqual(row["related_visible_tools"],sorted(skill["tools"]))
        finally:tmp.cleanup()
if __name__=="__main__":unittest.main()

