"""Verify schemas and binding into the actual pinned existing A74 router."""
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
        "import {INB3_DESCRIPTORS as descriptors,INB3_SKILL as skill,INB3_EXISTING_TOOL_HINT as hint} from './home/app/core_inbox_policy_inb3.mjs';console.log(JSON.stringify({descriptors,skill,hint}));"],cwd=ROOT,text=True))
class InboxINB3Schemas(unittest.TestCase):
    def test_schemas(self):
        from jsonschema import Draft202012Validator
        d=source()
        self.assertEqual(len(d["descriptors"]),4)
        self.assertEqual([x["name"] for x in d["descriptors"]],d["skill"]["tools"])
        for x in d["descriptors"]:Draft202012Validator.check_schema(x["inputSchema"])
@unittest.skipUnless(REF,"set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class InboxINB3Router(unittest.TestCase):
    def test_existing_profile_no_delta(self):
        root=Path(REF);spec=importlib.util.spec_from_file_location("a74_router",root/"router.py")
        router=importlib.util.module_from_spec(spec);spec.loader.exec_module(router)
        d=source();s=d["skill"]
        p=next(x for x in json.loads((root/"registry.json").read_text())["profiles"] if x["id"]==s["id"])
        self.assertIn(d["hint"],p["tools"])
        self.assertTrue(set(s["requirements"]).issubset(p["requirements"]))
        for fid,tool in zip(s["requirements"],s["tools"]):
            r=router.prepare_context(fid,[tool],requirement_ids=[fid],max_suggested=0,root=root,ordinary=True)
            self.assertEqual(r["skills"][0]["id"],s["id"])
            self.assertEqual(r["skills"][0]["related_visible_tools"],[tool])
            r=router.prepare_context(fid,[],requirement_ids=[fid],max_suggested=0,root=root,ordinary=True)
            self.assertEqual(r["skills"][0]["related_visible_tools"],[])
if __name__=="__main__":unittest.main()
