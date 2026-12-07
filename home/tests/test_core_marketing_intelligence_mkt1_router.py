"""A74 existing marketing profile bindings and five MKT1 draft schemas."""
import importlib.util,json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
REF=os.environ.get("LUCH_A74_SKILLS_REFERENCE")

def data():
    raw=subprocess.check_output(["node","--input-type=module","-e",
      "import {MARKETING_MKT1_DESCRIPTORS as descriptors,MARKETING_MKT1_SKILL as skill,MARKETING_MKT1_INTENT_HINTS as hints,MARKETING_MKT1_REQUIREMENTS as requirements} from './home/app/core_marketing_intelligence_mkt1.mjs';console.log(JSON.stringify({descriptors,skill,hints,requirements}));"],cwd=ROOT,text=True)
    return json.loads(raw)

class MarketingSchemas(unittest.TestCase):
    def test_exact_fids_and_schemas(self):
        d=data();names=[x["name"] for x in d["descriptors"]]
        self.assertEqual(len(names),5);self.assertEqual(len(names),len(set(names)))
        self.assertEqual(d["skill"]["tools"],names)
        self.assertEqual(set(d["skill"]["requirements"]),{"F243","F254","F255"})
        self.assertEqual(set(d["requirements"]),set(names))
        try:
            from jsonschema import Draft202012Validator
        except ImportError:self.skipTest("optional verifier unavailable")
        for item in d["descriptors"]:Draft202012Validator.check_schema(item["inputSchema"])

@unittest.skipUnless(REF,"set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class MarketingRouter(unittest.TestCase):
    def setUp(self):
        self.root=Path(REF);spec=importlib.util.spec_from_file_location("existing_a74_router",self.root/"router.py")
        self.router=importlib.util.module_from_spec(spec);spec.loader.exec_module(self.router)
        self.d=data();self.skill=self.d["skill"]["id"];self.names=self.d["skill"]["tools"]
        self.registry=json.loads((self.root/"registry.json").read_text())
        self.profile=next(p for p in self.registry["profiles"] if p["id"]==self.skill)
    def test_existing_profile_exact_append_only(self):
        self.assertEqual(set(self.d["skill"]["requirements"]),set(self.profile["requirements"]))
        self.assertFalse(any(n in self.profile["tools"] for n in self.names))
        visible=[{"name":n,"_meta":{"luch/enabled":True,"luch/availability":"AVAILABLE"}} for n in self.names]
        self.profile["tools"].extend(self.names)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"registry.json").write_text(json.dumps(self.registry,ensure_ascii=False))
            shutil.copyfile(self.root/"provider-reads.json",root/"provider-reads.json")
            dest=root/"profiles"/self.skill/"SKILL.md";dest.parent.mkdir(parents=True)
            shutil.copyfile(self.root/"profiles"/self.skill/"SKILL.md",dest)
            for fid in self.d["skill"]["requirements"]:
                result=self.router.prepare_context(fid,visible,requirement_ids=[fid],max_suggested=0,root=root,ordinary=True)
                self.assertEqual(result["skills"][0]["id"],self.skill)
                self.assertEqual(result["skills"][0]["related_visible_tools"],sorted(self.names))
                self.assertEqual(result["functions"][0]["read_scope"],"UNMAPPED")
    def test_only_missing_hints_append(self):
        for hint in self.d["hints"]:self.assertNotIn(self.skill,[p["id"] for p in self.router.select(hint,self.names,root=self.root,ordinary=True)])
        self.profile["tools"].extend(self.names);self.profile["triggers"].extend(self.d["hints"])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"registry.json").write_text(json.dumps(self.registry,ensure_ascii=False))
            for hint in self.d["hints"]:
                row=next(p for p in self.router.select(hint,self.names,root=root,ordinary=True) if p["id"]==self.skill)
                self.assertEqual(row["related_visible_tools"],sorted(self.names))

if __name__=="__main__":unittest.main()
