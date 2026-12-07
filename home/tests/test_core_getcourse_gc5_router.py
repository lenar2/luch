"""Verify exact existing A74 profile wiring and all ten supplied-data schemas."""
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
         "import {GETCOURSE_GC5_DESCRIPTORS as descriptors,GETCOURSE_GC5_SKILL as skill,"
         "GETCOURSE_GC5_INTENT_HINTS as hints,GETCOURSE_GC5_REQUIREMENTS as requirements} from './home/app/core_getcourse_gc5.mjs';"
         "console.log(JSON.stringify({descriptors,skill,hints,requirements}));"], cwd=ROOT, text=True)
    return json.loads(raw)


def router_at(source):
    spec = importlib.util.spec_from_file_location("existing_a74_router", source / "router.py")
    router = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(router)
    return router


class GC5Schema(unittest.TestCase):
    def test_exact_requirements_and_json_schemas(self):
        data = module_data()
        names = [d["name"] for d in data["descriptors"]]
        self.assertEqual(len(names), 10)
        self.assertEqual(len(set(names)), 10)
        self.assertEqual(set(data["skill"]["requirements"]), {
            "F351","F352","F353","F354","F375","F376","F377","F378","F379"})
        self.assertEqual(set(data["requirements"]), set(names))
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional local jsonschema verifier unavailable")
        for d in data["descriptors"]:
            Draft202012Validator.check_schema(d["inputSchema"])


@unittest.skipUnless(REF, "set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class GC5Router(unittest.TestCase):
    def test_existing_profile_prefix_and_scoped_catalog(self):
        source = Path(REF)
        data = module_data()
        router = router_at(source)
        skill = data["skill"]["id"]
        names = [d["name"] for d in data["descriptors"]]
        marked = [
            {"name": name, "_meta": {"luch/enabled": i % 2 == 0, "luch/availability": "AVAILABLE"}}
            for i, name in enumerate(names)
        ]
        for fid in data["skill"]["requirements"]:
            result = router.prepare_context(fid, marked, requirement_ids=[fid], max_suggested=0,
                                            root=source, ordinary=True)
            self.assertEqual(result["skills"][0]["id"], skill)
            self.assertEqual(result["skills"][0]["related_visible_tools"], sorted(names[::2]))
            self.assertEqual(result["functions"][0]["read_scope"], "UNMAPPED")
        denied = router.prepare_context("F377", [], max_suggested=0, root=source, ordinary=True)
        self.assertEqual(denied["skills"][0]["related_visible_tools"], [])

    def test_only_missing_intent_hints_append_to_existing_profile(self):
        source = Path(REF)
        data = module_data()
        router = router_at(source)
        skill_id = data["skill"]["id"]
        names = [d["name"] for d in data["descriptors"]]
        registry = json.loads((source / "registry.json").read_text())
        profile = next(p for p in registry["profiles"] if p["id"] == skill_id)
        self.assertEqual(len(set(data["hints"])),len(data["hints"]))
        for task in data["hints"]:
            self.assertNotIn(skill_id, [p["id"] for p in router.select(task, names, root=source, ordinary=True)])
        profile["triggers"].extend(h for h in data["hints"] if h not in profile["triggers"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "registry.json").write_text(json.dumps(registry, ensure_ascii=False))
            for task in data["hints"]:
                chosen = next(p for p in router.select(task, names, root=root, ordinary=True) if p["id"] == skill_id)
                self.assertEqual(chosen["related_visible_tools"], sorted(names))
                denied = next(p for p in router.select(task, [], root=root, ordinary=True) if p["id"] == skill_id)
                self.assertEqual(denied["related_visible_tools"], [])


if __name__ == "__main__":
    unittest.main()
