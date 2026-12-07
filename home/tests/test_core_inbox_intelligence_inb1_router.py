"""Verify exact INB1 schemas and existing A74 Inbox hint, without registry expansion."""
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
        "import {INB1_DESCRIPTORS as descriptors,INB1_SKILL as skill,INB1_EXISTING_TOOL_HINT as hint} from './home/app/core_inbox_intelligence_inb1.mjs';console.log(JSON.stringify({descriptors,skill,hint}));"],cwd=ROOT,text=True))
class InboxINB1Schemas(unittest.TestCase):
    def test_schemas(self):
        from jsonschema import Draft202012Validator
        d=source()
        self.assertEqual(len(d["descriptors"]),5)
        self.assertEqual([x["name"] for x in d["descriptors"]],d["skill"]["tools"])
        for x in d["descriptors"]:Draft202012Validator.check_schema(x["inputSchema"])
@unittest.skipUnless(REF,"set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class InboxINB1Router(unittest.TestCase):
    def test_existing_profile_no_delta(self):
        root=Path(REF);spec=importlib.util.spec_from_file_location("a74_router",root/"router.py")
        router=importlib.util.module_from_spec(spec);spec.loader.exec_module(router)
        d=source();s=d["skill"]
        p=next(x for x in json.loads((root/"registry.json").read_text())["profiles"] if x["id"]==s["id"])
        self.assertIn(d["hint"],p["tools"])
        self.assertTrue(set(s["requirements"]).issubset(p["requirements"]))
        self.assertFalse(any(n in p["tools"] for n in s["tools"]))
        for fid in s["requirements"]:
            r=router.prepare_context(fid,s["tools"],requirement_ids=[fid],max_suggested=0,root=root,ordinary=True)
            self.assertEqual(r["skills"][0]["id"],s["id"])
            self.assertEqual(r["skills"][0]["related_visible_tools"],sorted(s["tools"]))
            self.assertEqual(r["functions"][0]["read_scope"],"UNMAPPED")
        r=router.prepare_context("F305",[],root=root,ordinary=True)
        self.assertEqual(r["skills"][0]["related_visible_tools"],[])
if __name__=="__main__":unittest.main()
