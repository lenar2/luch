import json,subprocess,unittest,tempfile,shutil,importlib.util,os
from pathlib import Path
from jsonschema import Draft202012Validator
class REV2(unittest.TestCase):
    def test_existing_profile(self):
        root=Path(__file__).resolve().parents[2]
        d=json.loads(subprocess.check_output(['node','--input-type=module','-e',"import {REV2_DESCRIPTORS as descriptors,REV2_SKILL as skill} from './home/app/core_revenue_policy_rev2.mjs';console.log(JSON.stringify({descriptors,skill}));"],cwd=root,text=True))
        for x in d['descriptors']:Draft202012Validator.check_schema(x['inputSchema'])
        ref=Path(os.environ['LUCH_A74_SKILLS_REFERENCE']);spec=importlib.util.spec_from_file_location('router',ref/'router.py');router=importlib.util.module_from_spec(spec);spec.loader.exec_module(router)
        reg=json.loads((ref/'registry.json').read_text());s=d['skill'];p=next(x for x in reg['profiles'] if x['id']==s['id']);self.assertTrue(set(s['requirements']).issubset(p['requirements']));self.assertFalse(set(s['tools']).intersection(p['tools']));p['tools'].extend(s['tools'])
        with tempfile.TemporaryDirectory() as tmp:
            t=Path(tmp);(t/'registry.json').write_text(json.dumps(reg));shutil.copyfile(ref/'provider-reads.json',t/'provider-reads.json');dest=t/'profiles'/s['id']/'SKILL.md';dest.parent.mkdir(parents=True);shutil.copyfile(ref/'profiles'/s['id']/'SKILL.md',dest)
            for fid in s['requirements']:
                result=router.prepare_context(fid,s['tools'],requirement_ids=[fid],max_suggested=0,root=t,ordinary=True);self.assertEqual(result['skills'][0]['related_visible_tools'],sorted(s['tools']))
if __name__=='__main__':unittest.main()
