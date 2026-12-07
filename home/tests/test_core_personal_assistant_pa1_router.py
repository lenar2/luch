"""Verify exact existing A74 profile wiring, no added permission, nine schemas."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
REF = os.environ.get("LUCH_A74_SKILLS_REFERENCE")


def module_data():
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e",
         "import {PERSONAL_PA1_DESCRIPTORS as descriptors,PERSONAL_PA1_SKILL as skill,"
         "PERSONAL_PA1_INTENT_HINTS as hints,PERSONAL_PA1_REQUIREMENTS as requirements} from './home/app/core_personal_assistant_pa1.mjs';"
         "console.log(JSON.stringify({descriptors,skill,hints,requirements}));"], cwd=ROOT, text=True)
    return json.loads(raw)


class PA1Schemas(unittest.TestCase):
    def test_exact_fids_and_schemas(self):
        data = module_data()
        names = [d["name"] for d in data["descriptors"]]
        self.assertEqual(len(names), 9)
        self.assertEqual(len(set(names)), 9)
        self.assertEqual(data["skill"]["tools"], names)
        self.assertEqual(set(data["skill"]["requirements"]), {"F208", "F209", "F210", "F211", "F238", "F239"})
        self.assertEqual(set(data["requirements"]), set(names))
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional verifier unavailable")
        for d in data["descriptors"]:
            Draft202012Validator.check_schema(d["inputSchema"])


@unittest.skipUnless(REF, "set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class PA1Router(unittest.TestCase):
    def setUp(self):
        self.source = Path(REF)
        spec = importlib.util.spec_from_file_location("existing_a74_router", self.source / "router.py")
        self.router = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.router)
        self.data = module_data()
        self.skill = self.data["skill"]["id"]
        self.names = self.data["skill"]["tools"]
        self.registry = json.loads((self.source / "registry.json").read_text())
        self.profile = next(p for p in self.registry["profiles"] if p["id"] == self.skill)

    def test_exact_existing_profile_then_append_only_tool_names(self):
        self.assertTrue(set(self.data["skill"]["requirements"]).issubset(self.profile["requirements"]))
        self.assertFalse(any(n in self.profile["tools"] for n in self.names))
        browser = "server_browser_read_text"
        visible = [{"name": n, "_meta": {"luch/enabled": i % 2 == 0, "luch/availability": "AVAILABLE"}}
                   for i, n in enumerate(self.names)] + [browser, "personal_unregistered_operation"]
        for fid in self.data["skill"]["requirements"]:
            base = self.router.prepare_context(fid, visible, requirement_ids=[fid], max_suggested=0,
                                               root=self.source, ordinary=True)
            self.assertEqual(base["skills"][0]["id"], self.skill)
            self.assertEqual(base["skills"][0]["related_visible_tools"], [browser])
        # Same profile and actual router, test-only append of exact names.
        self.profile["tools"].extend(self.names)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "registry.json").write_text(json.dumps(self.registry, ensure_ascii=False))
            shutil.copyfile(self.source / "provider-reads.json", root / "provider-reads.json")
            profile_path = Path(self.profile["id"])
            dest = root / "profiles" / profile_path / "SKILL.md"
            dest.parent.mkdir(parents=True)
            shutil.copyfile(self.source / "profiles" / profile_path / "SKILL.md", dest)
            for fid in self.data["skill"]["requirements"]:
                result = self.router.prepare_context(fid, visible, requirement_ids=[fid], max_suggested=0,
                                                     root=root, ordinary=True)
                self.assertEqual(result["skills"][0]["related_visible_tools"], sorted(self.names[::2] + [browser]))
                self.assertEqual(result["functions"][0]["read_scope"], "UNMAPPED")
            denied = self.router.prepare_context("F239", [], root=root, ordinary=True)
            self.assertEqual(denied["skills"][0]["related_visible_tools"], [])

    def test_append_missing_intent_hints_only(self):
        hints = self.data["hints"]
        self.assertEqual(len(set(hints)), len(hints))
        for task in hints:
            self.assertNotIn(self.skill, [p["id"] for p in self.router.select(task, self.names, root=self.source, ordinary=True)])
        for task in ["полная стоимость покупки", "оформление покупки", "travel", "booking"]:
            self.assertIn(self.skill, [p["id"] for p in self.router.select(task, self.names, root=self.source, ordinary=True)])
            self.assertNotIn(task, hints)
        self.profile["tools"].extend(self.names)
        self.profile["triggers"].extend(h for h in hints if h not in self.profile["triggers"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "registry.json").write_text(json.dumps(self.registry, ensure_ascii=False))
            for task in hints:
                row = next(p for p in self.router.select(task, self.names, root=root, ordinary=True) if p["id"] == self.skill)
                self.assertEqual(row["related_visible_tools"], sorted(self.names))
                row = next(p for p in self.router.select(task, [], root=root, ordinary=True) if p["id"] == self.skill)
                self.assertEqual(row["related_visible_tools"], [])


if __name__ == "__main__":
    unittest.main()
