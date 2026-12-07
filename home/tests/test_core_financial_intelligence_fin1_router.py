"""A74 exact existing financial profile bindings and six draft schemas."""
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


def data():
    raw = subprocess.check_output(["node", "--input-type=module", "-e",
        "import {FINANCIAL_FIN1_DESCRIPTORS as descriptors,FINANCIAL_FIN1_SKILL as skill,FINANCIAL_FIN1_INTENT_HINTS as hints,FINANCIAL_FIN1_REQUIREMENTS as requirements} from './home/app/core_financial_intelligence_fin1.mjs';"
        "console.log(JSON.stringify({descriptors,skill,hints,requirements}));"], cwd=ROOT, text=True)
    return json.loads(raw)


class FinancialSchemas(unittest.TestCase):
    def test_exact_fids_and_schemas(self):
        d = data()
        names = [x["name"] for x in d["descriptors"]]
        self.assertEqual(len(names), 6)
        self.assertEqual(len(set(names)), 6)
        self.assertEqual(d["skill"]["tools"], names)
        self.assertEqual(set(d["skill"]["requirements"]), {"F240", "F241", "F242", "F253"})
        self.assertEqual(set(d["requirements"]), set(names))
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional verifier unavailable")
        for item in d["descriptors"]:
            Draft202012Validator.check_schema(item["inputSchema"])


@unittest.skipUnless(REF, "set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class FinancialRouter(unittest.TestCase):
    def setUp(self):
        self.root = Path(REF)
        spec = importlib.util.spec_from_file_location("existing_a74_router", self.root / "router.py")
        self.router = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.router)
        self.d = data()
        self.skill = self.d["skill"]["id"]
        self.names = self.d["skill"]["tools"]
        self.registry = json.loads((self.root / "registry.json").read_text())
        self.profile = next(p for p in self.registry["profiles"] if p["id"] == self.skill)

    def test_existing_profile_then_exact_visible_tool_append(self):
        self.assertTrue(set(self.d["skill"]["requirements"]).issubset(self.profile["requirements"]))
        self.assertFalse(any(n in self.profile["tools"] for n in self.names))
        old = "files_read"
        visible = [{"name": n, "_meta": {"luch/enabled": i % 2 == 0, "luch/availability": "AVAILABLE"}} for i, n in enumerate(self.names)] + [old, "financial_unregistered_operation"]
        for fid in self.d["skill"]["requirements"]:
            base = self.router.prepare_context(fid, visible, requirement_ids=[fid], max_suggested=0, root=self.root, ordinary=True)
            self.assertEqual(base["skills"][0]["id"], self.skill)
            self.assertEqual(base["skills"][0]["related_visible_tools"], [old])
        self.profile["tools"].extend(self.names)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "registry.json").write_text(json.dumps(self.registry, ensure_ascii=False))
            shutil.copyfile(self.root / "provider-reads.json", root / "provider-reads.json")
            dest = root / "profiles" / self.skill / "SKILL.md"
            dest.parent.mkdir(parents=True)
            shutil.copyfile(self.root / "profiles" / self.skill / "SKILL.md", dest)
            for fid in self.d["skill"]["requirements"]:
                result = self.router.prepare_context(fid, visible, requirement_ids=[fid], max_suggested=0, root=root, ordinary=True)
                self.assertEqual(result["skills"][0]["related_visible_tools"], sorted(self.names[::2] + [old]))
                self.assertEqual(result["functions"][0]["read_scope"], "UNMAPPED")
            self.assertEqual(self.router.prepare_context("F240", [], root=root, ordinary=True)["skills"][0]["related_visible_tools"], [])

    def test_only_missing_intent_hints_append(self):
        hints = self.d["hints"]
        self.assertEqual(len(set(hints)), len(hints))
        for task in hints:
            self.assertNotIn(self.skill, [p["id"] for p in self.router.select(task, self.names, root=self.root, ordinary=True)])
        for task in ["бюджет", "cash flow", "financial"]:
            self.assertIn(self.skill, [p["id"] for p in self.router.select(task, self.names, root=self.root, ordinary=True)])
        self.profile["tools"].extend(self.names)
        self.profile["triggers"].extend(hints)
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
