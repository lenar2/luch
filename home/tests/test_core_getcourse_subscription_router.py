"""Validate the existing A74 profile wiring and five exact subscription schemas."""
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
         "import {GETCOURSE_SUBSCRIPTION_DESCRIPTORS as descriptors,GETCOURSE_SUBSCRIPTION_SKILL as skill,"
         "GETCOURSE_SUBSCRIPTION_INTENT_HINTS as hints,GETCOURSE_SUBSCRIPTION_REQUIREMENTS as requirements} from './home/app/core_getcourse_subscription_review.mjs';"
         "console.log(JSON.stringify({descriptors,skill,hints,requirements}));"], cwd=ROOT, text=True)
    return json.loads(raw)


def router_at(source):
    spec = importlib.util.spec_from_file_location("existing_a74_router", source / "router.py")
    router = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(router)
    return router


class SubscriptionSchema(unittest.TestCase):
    def test_exact_fids_and_json_schemas(self):
        data = module_data()
        names = [d["name"] for d in data["descriptors"]]
        self.assertEqual(len(names), 5)
        self.assertEqual(len(set(names)), 5)
        self.assertEqual(set(data["skill"]["requirements"]), {f"F{i}" for i in range(355, 360)})
        self.assertEqual(set(data["requirements"]), set(names))
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional local jsonschema verifier unavailable")
        for d in data["descriptors"]:
            Draft202012Validator.check_schema(d["inputSchema"])


@unittest.skipUnless(REF, "set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class SubscriptionRouter(unittest.TestCase):
    def test_existing_profile_prefix_and_scoped_catalog(self):
        source = Path(REF)
        router = router_at(source)
        data = module_data()
        skill = data["skill"]["id"]
        names = [d["name"] for d in data["descriptors"]]
        visible = [{"name": name, "_meta": {"luch/enabled": i % 2 == 0, "luch/availability": "AVAILABLE"}}
                   for i, name in enumerate(names)]
        for fid in data["skill"]["requirements"]:
            result = router.prepare_context(fid, visible, requirement_ids=[fid], max_suggested=0,
                                            root=source, ordinary=True)
            self.assertEqual(result["skills"][0]["id"], skill)
            self.assertEqual(result["skills"][0]["related_visible_tools"], sorted(names[::2]))
            self.assertEqual(result["functions"][0]["read_scope"], "UNMAPPED")
        denied = router.prepare_context("F358", [], max_suggested=0, root=source, ordinary=True)
        self.assertEqual(denied["skills"][0]["related_visible_tools"], [])

    def test_append_only_missing_hints_preserves_existing_subscription_trigger(self):
        source = Path(REF)
        router = router_at(source)
        data = module_data()
        skill = data["skill"]["id"]
        names = [d["name"] for d in data["descriptors"]]
        registry = json.loads((source / "registry.json").read_text())
        profile = next(p for p in registry["profiles"] if p["id"] == skill)
        self.assertEqual(len(set(data["hints"])), len(data["hints"]))
        for task in data["hints"]:
            self.assertNotIn(skill, [p["id"] for p in router.select(task, names, root=source, ordinary=True)])
        for task in ["subscription renewal", "subscription continuity", "pause subscription", "cancel subscription"]:
            self.assertIn(skill, [p["id"] for p in router.select(task, names, root=source, ordinary=True)])
            self.assertNotIn(task, data["hints"])
        profile["triggers"].extend(h for h in data["hints"] if h not in profile["triggers"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "registry.json").write_text(json.dumps(registry, ensure_ascii=False))
            for task in data["hints"]:
                result = next(p for p in router.select(task, names, root=root, ordinary=True) if p["id"] == skill)
                self.assertEqual(result["related_visible_tools"], sorted(names))
                denied = next(p for p in router.select(task, [], root=root, ordinary=True) if p["id"] == skill)
                self.assertEqual(denied["related_visible_tools"], [])


if __name__ == "__main__":
    unittest.main()
