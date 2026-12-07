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
        "import {INB4_DESCRIPTORS as descriptors,INB4_SKILL as skill} from './home/app/core_inbox_media_evidence_inb4.mjs';console.log(JSON.stringify({descriptors,skill}));"],cwd=ROOT,text=True))
class Schemas(unittest.TestCase):
    def test_schemas(self):
        from jsonschema import Draft202012Validator
        d=source()
        self.assertEqual(len(d["descriptors"]),3)
        for x in d["descriptors"]:Draft202012Validator.check_schema(x["inputSchema"])
@unittest.skipUnless(REF,"pinned A74 fixture required")
class Router(unittest.TestCase):
    def test_existing_profile(self):
        root=Path(REF);spec=importlib.util.spec_from_file_location("router",root/"router.py")
        router=importlib.util.module_from_spec(spec);spec.loader.exec_module(router)
        s=source()["skill"]
        for fid,tool in zip(s["requirements"],s["tools"]):
            r=router.prepare_context(fid,[tool],requirement_ids=[fid],max_suggested=0,root=root,ordinary=True)
            self.assertEqual(r["skills"][0]["id"],s["id"])
            self.assertEqual(r["skills"][0]["related_visible_tools"],[tool])
            self.assertEqual(router.prepare_context(fid,[],requirement_ids=[fid],max_suggested=0,root=root,ordinary=True)["skills"][0]["related_visible_tools"],[])
if __name__=="__main__":unittest.main()
