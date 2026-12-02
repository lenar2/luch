from pathlib import Path
import tempfile,unittest,sqlite3,time,json,urllib.parse,urllib.request,urllib.error,shutil
from unittest.mock import patch,Mock
import bot,oauth_link as oauth,browser_agent as web
A="8f52a692-06d3-4f41-8de0-5d33eaa1a101"
B="8f52a692-06d3-4f41-8de0-5d33eaa1a102"
class Test(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);(self.root/'bindings').mkdir()
  self.store=bot.Store(self.root/'state.db')
  for n in ('oauth-client.json','oauth-browser-client.json'):
   oauth.private_write(self.root/n,dict(issuer=oauth.ISSUER,redirect_uri=oauth.REDIRECT,auth_method='none',client_id='fixture-browser' if 'browser' in n else 'fixture-telegram'))
  self.model=Mock(return_value=('Direct agent response',{'input_tokens':20,'output_tokens':10},'fixture',0,1,'completed'))
  self.w=web.BrowserAgent(self.root,self.model,'fixture-key',3000000,bot.cost_microusd)
 def tearDown(self):
  self.store.db.close();self.tmp.cleanup()
 def login(self,sub=A):
  r=self.w.start();state=urllib.parse.parse_qs(urllib.parse.urlsplit(r['authorization_url']).query)['state'][0]
  with patch.object(self.w,'exchange',return_value=dict(account_id=sub,authorization='fixture',refresh_token='fixture',expires_at=int(time.time())+3600,oauth_client_id='fixture-browser')):
   self.w.complete(state,'fixture-code')
  return self.w.finish(r['claim'])['session']
 def test_shared_turns_bidirectional_and_isolation(self):
  self.store.user(101,'ru');web.map_telegram(self.store.db,101,A)
  self.store.ingest(1,101,'Telegram question')
  self.store.finish(101,1,'Telegram question','Telegram answer',{'input_tokens':10,'output_tokens':10},'tg-fixture',0)
  first=self.w.status(self.login())['spent'];self.assertGreater(first,0)
  t=self.login()
  self.assertEqual(self.w.history(t)['tasks'][0]['answer'],'Telegram answer')
  with patch.object(self.w,'discover',return_value=None):
   r=self.w.chat(t,{'id':'abcdefghijklmnop','text':'Browser question'})
  self.assertEqual(r['state'],'COMPLETED')
  self.assertIn({'role':'assistant','content':'Telegram answer'},self.model.call_args.args[3])
  self.assertIn({'role':'assistant','content':'Direct agent response'},self.store.history(101))
  spend=self.w.status(t)['spent'];self.assertGreater(spend,first)
  self.assertEqual(self.store.user(101,'ru')[2],spend)
  self.store.finish(101,1,'Telegram question','Telegram answer',{'input_tokens':10,'output_tokens':10},'tg-fixture',0)
  self.assertEqual(self.w.status(t)['spent'],spend)
  t2=self.login(B);self.assertEqual(self.w.history(t2)['tasks'],[])
  web.unmap_telegram(self.store.db,101)
  self.assertNotIn({'role':'assistant','content':'Direct agent response'},self.store.history(101))
  web.map_telegram(self.store.db,101,B)
  self.assertEqual(self.w.history(t2)['tasks'],[])
  self.assertEqual(self.w.status(t2)['spent'],0)
  self.assertEqual(self.w.status(t)['spent'],spend)
  self.store.clear(101)
  self.assertEqual([x['channel'] for x in self.w.history(t)['tasks']],['browser'])
  self.assertEqual(self.w.status(t)['spent'],spend)
 def test_website_cookie_and_auth_boundary(self):
  server=oauth.serve(oauth.OAuthLink(self.root),host='127.0.0.1',port=0,browser_agent=self.w)
  url='http://127.0.0.1:'+str(server.server_port)
  base=url+web.PREFIX+'/'
  def post(op,data={},cookie=None,origin=web.WEB_ORIGIN):
   h={'Content-Type':'application/json','Origin':origin}
   if cookie:h['Cookie']=cookie
   with urllib.request.urlopen(urllib.request.Request(base+op,json.dumps(data).encode(),h),timeout=10) as r:return json.load(r),r.headers
  try:
   with urllib.request.urlopen(base+'app/',timeout=10) as r:
    h=r.read().decode();self.assertIn('open-telegram',h);self.assertIn('open-extension',h);self.assertIn("frame-ancestors 'none'",r.headers['Content-Security-Policy'])
   x,_=post('auth/start',{'channel':'web'})
   state=urllib.parse.parse_qs(urllib.parse.urlsplit(x['authorization_url']).query)['state'][0]
   self.assertEqual(self.w.callback_channel(state),'web')
   class StopRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
   with patch.object(self.w,'exchange',return_value=dict(account_id=A,authorization='fixture',refresh_token='fixture',expires_at=int(time.time())+3600,oauth_client_id='fixture-browser')):
    with self.assertRaises(urllib.error.HTTPError) as cm:
     urllib.request.build_opener(StopRedirect()).open(url+'/telegram/oauth/callback?'+urllib.parse.urlencode(dict(state=state,code='fixture-code')))
    self.assertEqual(cm.exception.code,303);self.assertEqual(cm.exception.headers['Location'],web.PUBLIC_APP)
   with self.assertRaises(urllib.error.HTTPError):post('auth/finish',{'claim':x['claim']})
   result,hdr=post('auth/finish',{'channel':'web','claim':x['claim']})
   self.assertTrue(result['signed_in']);self.assertNotIn('session',result)
   sc=hdr['Set-Cookie'];self.assertIn('HttpOnly',sc);self.assertIn('Secure',sc);self.assertIn('SameSite=Strict',sc)
   cookie=sc.split(';')[0]
   with self.assertRaises(urllib.error.HTTPError) as cm:post('history',{},cookie,'https://other.example')
   self.assertEqual(cm.exception.code,401)
   self.assertTrue(post('status',{},cookie)[0]['signed_in'])
   with patch.object(self.w,'discover',return_value=None):
    r,_=post('chat',{'id':'website-test-1234','text':'Website task'},cookie)
   self.assertEqual(r['state'],'COMPLETED')
   ext=self.login(A);self.assertEqual(self.w.history(ext)['tasks'][-1]['question'],'Website task')
   out,headers=post('logout',{},cookie);self.assertFalse(out['signed_in']);self.assertIn('Max-Age=0',headers['Set-Cookie'])
   with self.assertRaises(urllib.error.HTTPError):post('status',{},cookie)
  finally:server.shutdown();server.server_close()
 def test_backfill_only_after_verified_link(self):
  self.store.user(7,'ru')
  self.store.ingest(21,7,'old question');self.store.finish(7,21,'old question','old answer',{'input_tokens':1,'output_tokens':1},'old',0)
  self.store.db.execute('UPDATE inbox SET created=1 WHERE update_id=21');self.store.db.commit()
  self.store.ingest(22,7,'new question');self.store.finish(7,22,'new question','new answer',{'input_tokens':1,'output_tokens':1},'new',0)
  web.map_telegram(self.store.db,7,A)
  self.assertEqual(web.backfill_telegram(self.store.db,7,A,2),1)
  t=self.login(A);self.assertEqual([x['question'] for x in self.w.history(t)['tasks']],['new question'])
  web.backfill_telegram(self.store.db,7,A,2);self.assertEqual(len(self.w.history(t)['tasks']),1)
if __name__=='__main__':unittest.main(verbosity=2)
