from pathlib import Path
import tempfile,unittest,sqlite3,time,json,base64,urllib.parse
from unittest.mock import patch,Mock
import bot,oauth_link as oauth,browser_agent as web,media_input as media

A="8f52a692-06d3-4f41-8de0-5d33eaa1a101"
B="8f52a692-06d3-4f41-8de0-5d33eaa1a102"
class Test(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
  (self.root/'bindings').mkdir()
  self.store=bot.Store(self.root/'state.db')
  oauth.private_write(self.root/'oauth-browser-client.json',dict(issuer=oauth.ISSUER,redirect_uri=oauth.REDIRECT,auth_method='none',client_id='fixture-browser'))
  self.model=Mock(return_value=('Direct agent response',{'input_tokens':20,'output_tokens':10},'fixture',0,1,'completed'))
  self.w=web.BrowserAgent(self.root,self.model,'fixture-key',3000000,bot.cost_microusd)
 def tearDown(self):
  self.store.db.close();self.tmp.cleanup()
 def login(self,sub=A):
  r=self.w.start();q=urllib.parse.parse_qs(urllib.parse.urlsplit(r['authorization_url']).query)
  self.assertEqual(q['client_id'],['fixture-browser'])
  self.assertEqual(q['code_challenge_method'],['S256'])
  self.assertTrue(self.w.finish(r['claim'])['pending'])
  self.assertTrue(self.w.owns_callback(q['state'][0]))
  fake='fixture.'+web.b64(json.dumps(dict(sub=sub,iss=oauth.ISSUER,client_id='fixture-browser')).encode())+'.fixture'
  def exchange(url,form=None,token=None,timeout=20):
   if url.endswith('/oauth/token'):
    self.assertEqual(form['client_id'],'fixture-browser')
    self.assertIn('code_verifier',form)
    return dict(access_token=fake,refresh_token='fixture-refresh',expires_in=3600)
   self.assertEqual(token,fake)
   return dict(sub=sub)
  with patch.object(oauth,'json_request',exchange):
   self.w.complete(q['state'][0],'fixture-code')
   with self.assertRaises(web.ChatError):self.w.complete(q['state'][0],'fixture-code')
  token=self.w.finish(r['claim'])['session']
  with self.assertRaises(web.ChatError):self.w.finish(r['claim'])
  return token
 def test_direct_chat_shared_account_and_replay(self):
  t=self.login()
  self.assertEqual(self.w.status(t)['remaining'],3000000)
  with patch.object(self.w,'discover',return_value={'server_url':web.BROWSER_MCP,'authorization':'fixture','allowed_tools':['browser_read_text']}):
   result=self.w.chat(t,{'id':'abcdefghijklmnop','text':'Read the fixture page'})
   self.assertEqual(result['state'],'COMPLETED')
   self.assertEqual(result['answer'],'Direct agent response')
   self.assertEqual(self.model.call_args.args[-1]['server_url'],web.BROWSER_MCP)
   self.assertEqual(self.w.chat(t,{'id':'abcdefghijklmnop','text':'do not repeat'})['answer'],result['answer'])
   self.assertEqual(self.model.call_count,1)
  t2=self.login(B);self.assertEqual(self.w.history(t2)['tasks'],[])
  self.store.user(101,'ru');web.map_telegram(self.store.db,101,A)
  self.store.db.execute('UPDATE users SET spent=? WHERE uid=101',(1234,));self.store.db.commit()
  self.assertEqual(self.w.status(t)['spent'],1374)
  self.assertEqual(self.store.user(101,'ru')[2],1374)
  self.w.logout(t)
  with self.assertRaises(web.ChatError):self.w.status(t)
 def test_file_and_voice(self):
  t=self.login()
  with patch.object(self.w,'discover',return_value=None):
   self.w.chat(t,{'id':'fileabcdefghijkl','text':'Read','attachment':{'name':'file.txt','base64':base64.b64encode(b'fixture').decode()}})
   self.assertEqual(self.model.call_args.args[2][1]['type'],'input_file')
   with patch.object(media,'transcribe',return_value=('voice instruction',10)):
    r=self.w.chat(t,{'id':'voiceabcdefghijk','attachment':{'name':'voice.ogg','base64':base64.b64encode(b'fixture').decode()}})
    self.assertEqual(self.model.call_args.args[2],'voice instruction')
    self.assertEqual(r['state'],'COMPLETED')
  self.assertEqual(self.w.status(t)['spent'],1030)
 def test_exhausted_shared_balance(self):
  t=self.login();self.store.user(1,'ru');web.map_telegram(self.store.db,1,A)
  self.store.db.execute('UPDATE users SET spent=? WHERE uid=1',(3000000,));self.store.db.commit()
  self.assertFalse(self.store.trial(1,int(time.time())))
  with self.assertRaisesRegex(web.ChatError,'beta_budget'):self.w.chat(t,{'id':'abcdefghijklmnoq','text':'test'})
  self.model.assert_not_called()
if __name__=='__main__':unittest.main(verbosity=2)
