import importlib.util
import json
import os
from pathlib import Path
import subprocess
import unittest
ROOT=Path(__file__).resolve().parents[2]
REF=os.environ.get("LUCH_A74_SKILLS_REFERENCE")
def source():
    return json.loads(subprocess.check_output(["node","--input-type=module","-e",
        "import {IG5_DESCRIPTORS as descriptors,IG5_SKILL as skill} from './home/app/core_instagram_referral_ig5.mjs';console.log(JSON.stringify({descriptors,skill}));"],cwd=ROOT,text=True))
class Schemas(unittest.TestCase):
    def test_schemas(self):
        from jsonschema import Draft202012Validator
        d=source()
        self.assertEqual(len(d["descriptors"]),1)
        Draft202012Validator.check_schema(d["descriptors"][0]["inputSchema"])
@unittest.skipUnless(REF,"pinned A74 fixture required")
class Router(unittest.TestCase):
    def test_existing_profile(self):
        root=Path(REF);spec=importlib.util.spec_from_file_location("router",root/"router.py")
        router=importlib.util.module_from_spec(spec);spec.loader.exec_module(router)
        s=source()["skill"]
        row=next(p for p in router.read_registry(root) if p["id"]==s["id"])
        self.assertIn("F263",row["requirements"])
        self.assertIn("instagram_",row["tools"])
        tool=s["tools"][0]
        r=router.prepare_context("F263",[tool],requirement_ids=["F263"],max_suggested=0,root=root,ordinary=True)
        self.assertEqual(r["skills"][0]["id"],s["id"])
        self.assertEqual(r["skills"][0]["related_visible_tools"],[tool])
        self.assertEqual(router.prepare_context("F263",[],requirement_ids=["F263"],max_suggested=0,root=root,ordinary=True)["skills"][0]["related_visible_tools"],[])
if __name__=="__main__":unittest.main()
