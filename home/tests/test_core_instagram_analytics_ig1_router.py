"""Verify exact IG1 JSON schemas and existing A74 router/profile reuse."""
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
        "import {IG1_DESCRIPTORS as descriptors,IG1_SKILL as skill,IG1_EXISTING_TOOL_HINT as hint} from './home/app/core_instagram_analytics_ig1.mjs';console.log(JSON.stringify({descriptors,skill,hint}));"],cwd=ROOT,text=True))

class InstagramSchemas(unittest.TestCase):
    def test_schemas(self):
        from jsonschema import Draft202012Validator
        d=source()
        self.assertEqual(len(d["descriptors"]),8)
        self.assertEqual([x["name"] for x in d["descriptors"]],d["skill"]["tools"])
        for item in d["descriptors"]:Draft202012Validator.check_schema(item["inputSchema"])

@unittest.skipUnless(REF,"set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class InstagramRouter(unittest.TestCase):
    def test_original_profile_requires_no_delta(self):
        root=Path(REF)
        spec=importlib.util.spec_from_file_location("a74_router",root/"router.py")
        router=importlib.util.module_from_spec(spec);spec.loader.exec_module(router)
        d=source();s=d["skill"]
        reg=json.loads((root/"registry.json").read_text())
        profile=next(x for x in reg["profiles"] if x["id"]==s["id"])
        self.assertIn(d["hint"],profile["tools"])
        self.assertTrue(set(s["requirements"]).issubset(profile["requirements"]))
        self.assertFalse(any(x in profile["tools"] for x in s["tools"]))
        names=s["tools"];visible=names[:4]+[{"name":n,"_meta":{"luch/enabled":False,"luch/availability":"AVAILABLE"}} for n in names[4:]]
        for fid in s["requirements"]:
            r=router.prepare_context(fid,visible,requirement_ids=[fid],max_suggested=0,root=root,ordinary=True)
            self.assertEqual(r["skills"][0]["id"],s["id"])
            self.assertEqual(r["skills"][0]["related_visible_tools"],sorted(names[:4]))
            self.assertEqual(r["functions"][0]["read_scope"],"UNMAPPED")
        for q in ["Instagram analytics","reels retention","stories dropoff","аналитика инстаграм"]:
            r=router.select(q,names,root=root,ordinary=True)
            self.assertTrue(any(x["id"]==s["id"] for x in r))
        empty=router.prepare_context("F296",[],root=root,ordinary=True)
        self.assertEqual(empty["skills"][0]["related_visible_tools"],[])

if __name__=="__main__":unittest.main()
