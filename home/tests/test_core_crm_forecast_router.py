"""Compatibility smoke against the existing A74 ordinary skill router.

Run with the immutable luch-professional source from commit 9463639a…;
does not edit its registry, provider-read map, tool list or authority.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
REF = os.environ.get("LUCH_A74_SKILLS_REFERENCE")


@unittest.skipUnless(REF, "set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class CrmForecastRouter(unittest.TestCase):
    def test_existing_crm_prefix_requirements_and_visible_names(self):
        source = Path(REF)
        raw = subprocess.check_output(
            ["node", "--input-type=module", "-e",
             "import {CRM_FORECAST_NAMES,CRM_FORECAST_SKILL} from './home/app/core_crm_forecast.mjs';"
             "console.log(JSON.stringify({names:CRM_FORECAST_NAMES,skill:CRM_FORECAST_SKILL}));"],
            cwd=ROOT, text=True)
        data = json.loads(raw)
        names, skill = data["names"], data["skill"]
        spec = importlib.util.spec_from_file_location("existing_a74_router", source / "router.py")
        router = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(router)
        marked = [
            {"name": names[0], "_meta": {"luch/enabled": True, "luch/availability": "AVAILABLE"}},
            {"name": names[1], "_meta": {"luch/enabled": False, "luch/availability": "AVAILABLE"}},
        ]
        for task in ("F335 CRM forecast", "F336 прогноз CRM по воронке"):
            result = router.prepare_context(task, marked, requirement_ids=skill["requirements"],
                                            max_suggested=0, root=source, ordinary=True)
            self.assertEqual(result["skills"][0]["id"], skill["id"])
            self.assertEqual(result["skills"][0]["related_visible_tools"], [names[0]])
            self.assertEqual(result["mode"], "ADVISORY_ONLY")
            # F335/336 are computations, not provider-read aliases.
            self.assertTrue(all(f["read_scope"] == "UNMAPPED" for f in result["functions"]))
        for task in ("CRM pipeline forecast", "CRM прогноз и воронка"):
            selected = router.select(task, names, root=source, ordinary=True)
            crm = next(p for p in selected if p["id"] == skill["id"])
            self.assertEqual(crm["related_visible_tools"], sorted(names))
        denied = router.prepare_context("F336", [], max_suggested=0, root=source, ordinary=True)
        self.assertEqual(denied["skills"][0]["related_visible_tools"], [])


if __name__ == "__main__":
    unittest.main()
