"""Compatibility with the existing A74 router, not a second registry or grant."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
REF = os.environ.get("LUCH_A74_SKILLS_REFERENCE")


def module_data():
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e",
         "import {GETCOURSE_DIAGNOSTICS_DESCRIPTORS as descriptors,"
         "GETCOURSE_DIAGNOSTICS_SKILL as skill} "
         "from './home/app/core_getcourse_diagnostics.mjs';"
         "console.log(JSON.stringify({descriptors,skill}));"],
        cwd=ROOT, text=True)
    return json.loads(raw)


@unittest.skipUnless(REF, "set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class GetcourseDiagnosticsRouter(unittest.TestCase):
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
        for fid, task in (("F368", "F368 GetCourse funnel"), ("F380", "F380 GetCourse рассылки")):
            result = router.prepare_context(task, marked, requirement_ids=[fid],
                                            max_suggested=0, root=source, ordinary=True)
            self.assertEqual(result["skills"][0]["id"], skill["id"])
            self.assertEqual(result["skills"][0]["related_visible_tools"], [names[0]])
            self.assertEqual(result["mode"], "ADVISORY_ONLY")
            # Supplied-data analysis must never be advertised as a provider read.
            self.assertEqual(result["functions"][0]["read_scope"], "UNMAPPED")
        result = router.prepare_context("Геткурс аналитика рассылок", names,
                                        root=source, ordinary=True)
        self.assertIn(sorted(names), [x["related_visible_tools"] for x in result["skills"]
                                    if x["id"] == skill["id"]])
        denied = router.prepare_context("F380", [], max_suggested=0, root=source, ordinary=True)
        self.assertEqual(denied["skills"][0]["related_visible_tools"], [])

    def test_json_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional local jsonschema verifier unavailable")
        for d in module_data()["descriptors"]:
            Draft202012Validator.check_schema(d["inputSchema"])


if __name__ == "__main__":
    unittest.main()
