"""Use the immutable existing skill router; no parallel routing implementation."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from home.deploy.content_skill_delta import merge_content_skill_bindings

ROOT = Path(__file__).resolve().parents[2]
REF = os.environ.get("LUCH_SKILLS_REFERENCE")


@unittest.skipUnless(REF, "set LUCH_SKILLS_REFERENCE to canonical luch-professional source")
class ContentSkillIntegration(unittest.TestCase):
    def test_exact_router_and_additive_hints(self):
        source = Path(REF)
        registry = json.loads((source / "registry.json").read_text(encoding="utf-8"))
        raw = subprocess.check_output(
            ["node", "--input-type=module", "-e",
             "import {CONTENT_NAMES,CONTENT_SKILL_BINDINGS} from './home/app/core_content_workflow.mjs';"
             "console.log(JSON.stringify({names:CONTENT_NAMES,bindings:CONTENT_SKILL_BINDINGS}));"],
            cwd=ROOT, text=True)
        data = json.loads(raw)
        names, bindings = data["names"], data["bindings"]
        spec = importlib.util.spec_from_file_location("existing_luch_router", source / "router.py")
        router = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(router)

        # Already compatible with immutable canonical router: exact F-IDs
        # force the existing Instagram playbook, and instagram_ is a prefix.
        original = router.prepare_context("План публикаций", names, requirement_ids=["F278"],
                                          max_suggested=0, root=source)
        self.assertEqual(original["skills"][0]["id"], "luch-instagram-intelligence")
        self.assertEqual(original["skills"][0]["related_visible_tools"], sorted(names))

        delta = merge_content_skill_bindings(registry, bindings)
        self.assertEqual(delta, merge_content_skill_bindings(delta, bindings))
        self.assertEqual(len(delta["profiles"]),30)
        for before, after in zip(registry["profiles"], delta["profiles"]):
            self.assertEqual({k:v for k,v in before.items() if k not in ("tools","triggers")},
                             {k:v for k,v in after.items() if k not in ("tools","triggers")})
            if before["id"] not in bindings:
                self.assertEqual(before, after)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(source / "profiles", root / "profiles")
            (root / "registry.json").write_text(json.dumps(delta, ensure_ascii=False), encoding="utf-8")
            for intent in ("контент-план и календарь публикаций", "content plan and content calendar"):
                selected = router.select(intent, names[:2], root=root)
                ig = next(p for p in selected if p["id"] == "luch-instagram-intelligence")
                self.assertEqual(ig["related_visible_tools"], sorted(names[:2]))
            chosen = router.prepare_context("content plan", names[:2],
                                            explicit_skills=["luch-content-intelligence"],
                                            max_suggested=0, root=root)
            self.assertEqual(chosen["skills"][0]["related_visible_tools"], sorted(names[:2]))
            none = router.prepare_context("content plan", [], requirement_ids=["F287"],
                                          max_suggested=0, root=root)
            self.assertEqual(none["skills"][0]["related_visible_tools"], [])
            self.assertEqual(none["mode"],"ADVISORY_ONLY")
        self.assertEqual(registry, json.loads((source/"registry.json").read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
