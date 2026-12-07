"""Verify A74 reuse for F360–364 and exact draft schemas."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
REF = os.environ.get("LUCH_A74_SKILLS_REFERENCE")


def module_data():
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e",
         "import {GETCOURSE_CAMPAIGN_REVIEW_DESCRIPTORS as descriptors,GETCOURSE_CAMPAIGN_REVIEW_SKILL as skill,"
         "GETCOURSE_CAMPAIGN_REVIEW_INTENT_HINTS as hints,GETCOURSE_CAMPAIGN_REVIEW_REQUIREMENTS as requirements} from './home/app/core_getcourse_campaign_checkout_review.mjs';"
         "console.log(JSON.stringify({descriptors,skill,hints,requirements}));"], cwd=ROOT, text=True)
    return json.loads(raw)


class CampaignSchemas(unittest.TestCase):
    def test_exact_fids_and_json_schemas(self):
        data = module_data()
        names = [d["name"] for d in data["descriptors"]]
        self.assertEqual(len(names), 5)
        self.assertEqual(len(set(names)), 5)
        self.assertEqual(set(data["skill"]["requirements"]), {f"F{i}" for i in range(360, 365)})
        self.assertEqual(set(data["requirements"]), set(names))
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional local jsonschema verifier unavailable")
        for d in data["descriptors"]:
            Draft202012Validator.check_schema(d["inputSchema"])


@unittest.skipUnless(REF, "set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class CampaignRouter(unittest.TestCase):
    def setUp(self):
        self.source = Path(REF)
        spec = importlib.util.spec_from_file_location("existing_a74_router", self.source / "router.py")
        self.router = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.router)
        self.data = module_data()
        self.skill = self.data["skill"]["id"]
        self.names = [d["name"] for d in self.data["descriptors"]]

    def test_existing_profile_prefix_and_scoped_catalog(self):
        visible = [{"name": name, "_meta": {"luch/enabled": i % 2 == 0, "luch/availability": "AVAILABLE"}}
                   for i, name in enumerate(self.names)]
        for fid in self.data["skill"]["requirements"]:
            result = self.router.prepare_context(fid, visible, requirement_ids=[fid], max_suggested=0,
                                                 root=self.source, ordinary=True)
            self.assertEqual(result["skills"][0]["id"], self.skill)
            self.assertEqual(result["skills"][0]["related_visible_tools"], sorted(self.names[::2]))
            self.assertEqual(result["functions"][0]["read_scope"], "UNMAPPED")
        denied = self.router.prepare_context("F363", [], root=self.source, ordinary=True)
        self.assertEqual(denied["skills"][0]["related_visible_tools"], [])

    def test_append_missing_hints_only(self):
        registry = json.loads((self.source / "registry.json").read_text())
        profile = next(p for p in registry["profiles"] if p["id"] == self.skill)
        hints = self.data["hints"]
        self.assertEqual(len(set(hints)), len(hints))
        for task in hints:
            self.assertNotIn(self.skill, [p["id"] for p in self.router.select(task, self.names, root=self.source, ordinary=True)])
        for task in ["возврат за курс", "paid course access gap"]:
            self.assertIn(self.skill, [p["id"] for p in self.router.select(task, self.names, root=self.source, ordinary=True)])
            self.assertNotIn(task, hints)
        profile["triggers"].extend(h for h in hints if h not in profile["triggers"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "registry.json").write_text(json.dumps(registry, ensure_ascii=False))
            for task in hints:
                result = next(p for p in self.router.select(task, self.names, root=root, ordinary=True) if p["id"] == self.skill)
                self.assertEqual(result["related_visible_tools"], sorted(self.names))
                denied = next(p for p in self.router.select(task, [], root=root, ordinary=True) if p["id"] == self.skill)
                self.assertEqual(denied["related_visible_tools"], [])


if __name__ == "__main__":
    unittest.main()
