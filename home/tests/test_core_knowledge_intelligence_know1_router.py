"""Verify exact KNOW1 typed schemas and actual existing A74 profile bindings."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[2]
REF=os.environ.get("LUCH_A74_SKILLS_REFERENCE")
def source():
    return json.loads(subprocess.check_output(["node","--input-type=module","-e",
        "import {KNOW1_DESCRIPTORS as descriptors,KNOW1_SKILLS as skills,KNOW1_INTENT_HINTS as hints} from './home/app/core_knowledge_intelligence_know1.mjs';console.log(JSON.stringify({descriptors,skills,hints}));"],cwd=ROOT,text=True))
class KnowledgeSchemas(unittest.TestCase):
    def test_schemas(self):
        from jsonschema import Draft202012Validator
        d=source()
        self.assertEqual(len(d["descriptors"]),5)
        self.assertEqual({x["name"] for x in d["descriptors"]},{n for s in d["skills"] for n in s["tools"]})
        for x in d["descriptors"]:Draft202012Validator.check_schema(x["inputSchema"])
@unittest.skipUnless(REF,"set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class KnowledgeRouter(unittest.TestCase):
    def test_existing_profiles_append_only(self):
        root=Path(REF);spec=importlib.util.spec_from_file_location("a74_router",root/"router.py")
        router=importlib.util.module_from_spec(spec);spec.loader.exec_module(router)
        d=source();reg=json.loads((root/"registry.json").read_text())
        profiles={p["id"]:p for p in reg["profiles"]}
        for s in d["skills"]:
            p=profiles[s["id"]]
            self.assertTrue(set(s["requirements"]).issubset(p["requirements"]))
            self.assertFalse(any(n in p["tools"] for n in s["tools"]))
            p["tools"].extend(s["tools"])
            for h in d["hints"][s["id"]]:
                self.assertNotIn(s["id"],[x["id"] for x in router.select(h,s["tools"],root=root,ordinary=True)])
            p["triggers"].extend(d["hints"][s["id"]])
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp);(dest/"registry.json").write_text(json.dumps(reg,ensure_ascii=False));shutil.copyfile(root/"provider-reads.json",dest/"provider-reads.json")
            for s in d["skills"]:
                p=dest/"profiles"/s["id"]/"SKILL.md";p.parent.mkdir(parents=True)
                shutil.copyfile(root/"profiles"/s["id"]/"SKILL.md",p)
            for s in d["skills"]:
                for fid in s["requirements"]:
                    r=router.prepare_context(fid,s["tools"],requirement_ids=[fid],max_suggested=0,root=dest,ordinary=True)
                    self.assertEqual(r["skills"][0]["id"],s["id"])
                    self.assertEqual(r["skills"][0]["related_visible_tools"],sorted(s["tools"]))
                    self.assertEqual(r["functions"][0]["read_scope"],"UNMAPPED")
                for h in d["hints"][s["id"]]:
                    r=router.select(h,s["tools"],root=dest,ordinary=True)
                    self.assertEqual(next(x for x in r if x["id"]==s["id"])["related_visible_tools"],sorted(s["tools"]))
                r=router.prepare_context(s["requirements"][0],[],root=dest,ordinary=True)
                self.assertEqual(r["skills"][0]["related_visible_tools"],[])
if __name__=="__main__":unittest.main()
