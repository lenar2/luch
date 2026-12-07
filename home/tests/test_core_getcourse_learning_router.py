"""Reuses immutable A74 source; checks only append-only hints, never grants."""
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
         "import {GETCOURSE_LEARNING_DESCRIPTORS as descriptors,GETCOURSE_LEARNING_SKILL as skill,"
         " GETCOURSE_LEARNING_INTENT_HINTS as hints} from './home/app/core_getcourse_learning.mjs';"
         "console.log(JSON.stringify({descriptors,skill,hints}));"],
        cwd=ROOT, text=True)
    return json.loads(raw)


@unittest.skipUnless(REF, "set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class GetcourseLearningRouter(unittest.TestCase):
    def test_existing_profile_prefix_and_scoped_visibility(self):
        source = Path(REF)
        data = module_data()
        names = [d["name"] for d in data["descriptors"]]
        skill = data["skill"]
        spec = importlib.util.spec_from_file_location("existing_a74_router", source / "router.py")
        router = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(router)
        marked = [
            {"name": names[0], "_meta": {"luch/enabled": True, "luch/availability": "AVAILABLE"}},
            {"name": names[1], "_meta": {"luch/enabled": False, "luch/availability": "AVAILABLE"}},
        ]
        for fid, task in (("F371", "F371 GetCourse course progress"), ("F372", "F372 GetCourse inactivity")):
            result = router.prepare_context(task, marked, requirement_ids=[fid], max_suggested=0,
                                            root=source, ordinary=True)
            self.assertEqual(result["skills"][0]["id"], skill["id"])
            self.assertEqual(result["skills"][0]["related_visible_tools"], [names[0]])
            self.assertEqual(result["functions"][0]["read_scope"], "UNMAPPED")
        denied = router.prepare_context("F372", [], max_suggested=0, root=source, ordinary=True)
        self.assertEqual(denied["skills"][0]["related_visible_tools"], [])

    def test_two_missing_ordinary_intents_append_only(self):
        source = Path(REF)
        data = module_data()
        names = [d["name"] for d in data["descriptors"]]
        spec = importlib.util.spec_from_file_location("existing_a74_router", source / "router.py")
        router = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(router)
        skill_id = data["skill"]["id"]
        registry = json.loads((source / "registry.json").read_text())
        profile = next(p for p in registry["profiles"] if p["id"] == skill_id)
        tasks = ["Покажи прогресс ученика", "Найди неактивных учеников"]
        for task in tasks:
            self.assertNotIn(skill_id, [p["id"] for p in router.select(task, names, root=source, ordinary=True)])
        profile["triggers"].extend(h for h in data["hints"] if h not in profile["triggers"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "registry.json").write_text(json.dumps(registry, ensure_ascii=False))
            for task in tasks:
                result = router.select(task, names, root=root, ordinary=True)
                chosen = next(p for p in result if p["id"] == skill_id)
                self.assertEqual(chosen["related_visible_tools"], sorted(names))
                denied = router.select(task, [], root=root, ordinary=True)
                self.assertEqual(next(p for p in denied if p["id"] == skill_id)["related_visible_tools"], [])

    def test_json_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional local jsonschema verifier unavailable")
        for d in module_data()["descriptors"]:
            Draft202012Validator.check_schema(d["inputSchema"])


if __name__ == "__main__":
    unittest.main()
