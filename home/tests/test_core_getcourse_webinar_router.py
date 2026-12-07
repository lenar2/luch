"""Verify existing A74 skill reuse and static HTML structure; no new registry/grant."""
import importlib.util
import json
import os
from html.parser import HTMLParser
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
REF = os.environ.get("LUCH_A74_SKILLS_REFERENCE")


def module_data():
    raw = subprocess.check_output(
        ["node", "--input-type=module", "-e",
         "import {GETCOURSE_WEBINAR_DESCRIPTORS as descriptors,GETCOURSE_WEBINAR_SKILL as skill,"
         "GETCOURSE_WEBINAR_INTENT_HINTS as hints} from './home/app/core_getcourse_webinar.mjs';"
         "console.log(JSON.stringify({descriptors,skill,hints}));"],
        cwd=ROOT, text=True)
    return json.loads(raw)


@unittest.skipUnless(REF, "set LUCH_A74_SKILLS_REFERENCE to immutable A74 source")
class GetcourseWebinarRouter(unittest.TestCase):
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
        for fid, task in (("F369", "F369 GetCourse webinar"), ("F370", "F370 GetCourse reminders")):
            result = router.prepare_context(task, marked, requirement_ids=[fid], max_suggested=0,
                                            root=source, ordinary=True)
            self.assertEqual(result["skills"][0]["id"], skill["id"])
            self.assertEqual(result["skills"][0]["related_visible_tools"], [names[0]])
            self.assertEqual(result["functions"][0]["read_scope"], "UNMAPPED")
        denied = router.prepare_context("F370", [], max_suggested=0, root=source, ordinary=True)
        self.assertEqual(denied["skills"][0]["related_visible_tools"], [])

    def test_missing_ordinary_webinar_intents_append_only(self):
        source = Path(REF)
        data = module_data()
        names = [d["name"] for d in data["descriptors"]]
        spec = importlib.util.spec_from_file_location("existing_a74_router", source / "router.py")
        router = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(router)
        skill_id = data["skill"]["id"]
        registry = json.loads((source / "registry.json").read_text())
        profile = next(p for p in registry["profiles"] if p["id"] == skill_id)
        tasks = ["Подготовь вебинар", "Создай автовебинар", "Prepare webinar"]
        for task in tasks:
            self.assertNotIn(skill_id, [p["id"] for p in router.select(task, names, root=source, ordinary=True)])
        profile["triggers"].extend(h for h in data["hints"] if h not in profile["triggers"])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "registry.json").write_text(json.dumps(registry, ensure_ascii=False))
            for task in tasks:
                chosen = next(p for p in router.select(task, names, root=root, ordinary=True) if p["id"] == skill_id)
                self.assertEqual(chosen["related_visible_tools"], sorted(names))
                denied = next(p for p in router.select(task, [], root=root, ordinary=True) if p["id"] == skill_id)
                self.assertEqual(denied["related_visible_tools"], [])

    def test_json_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional local jsonschema verifier unavailable")
        for d in module_data()["descriptors"]:
            Draft202012Validator.check_schema(d["inputSchema"])


class StaticWebinarArtifact(unittest.TestCase):
    def test_real_html_parser_roundtrip(self):
        payload = {
            "campaign_id":"demo","title":"Привет <script>test</script> & 😀","description":"Draft",
            "language":"ru","mode":"live","registration_url":"https://example.com/register?a=1&b=2",
            "registration_fields":["email"],"consent_notice":"Notice","sessions":[{
                "id":"a","starts_at":"2026-12-10T10:00:00Z","ends_at":"2026-12-10T11:00:00Z",
                "registration_opens_at":"2026-12-01T10:00:00Z","registration_closes_at":"2026-12-10T09:00:00Z"}]}
        raw = subprocess.check_output(
            ["node","--input-type=module","-e",
             "import {executeGetcourseWebinar as run} from './home/app/core_getcourse_webinar.mjs';"
             "import {readFileSync} from 'node:fs';console.log(JSON.stringify(run('getcourse_webinar_funnel_draft',JSON.parse(readFileSync(0,'utf8')))));"],
            cwd=ROOT, text=True, input=json.dumps(payload, ensure_ascii=False))
        result = json.loads(raw)
        self.assertTrue(result["ok"])
        class Parser(HTMLParser):
            def __init__(self):
                super().__init__(convert_charrefs=True)
                self.tags=[];self.links=[];self.times=[];self.text=[]
            def handle_starttag(self,tag,attrs):
                self.tags.append(tag)
                if tag=="a": self.links.append(dict(attrs)["href"])
                if tag=="time": self.times.append(dict(attrs)["datetime"])
            def handle_data(self,data): self.text.append(data)
        parser=Parser();parser.feed(result["result"]["artifact"]["text"]);parser.close()
        self.assertEqual(parser.links,[payload["registration_url"]])
        self.assertEqual(len(parser.times),4)
        self.assertIn(payload["title"],parser.text)
        self.assertFalse({"script","form","input","iframe","img"}.intersection(parser.tags))


if __name__ == "__main__":
    unittest.main()
