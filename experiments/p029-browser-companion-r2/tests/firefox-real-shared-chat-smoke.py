import os,sys,json,time,subprocess,urllib.request,urllib.error,socket,hashlib
from pathlib import Path
base=Path(sys.argv[1]).resolve()
archive=Path(sys.argv[2]).resolve()
s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close()
server='http://127.0.0.1:'+str(port)
log=open(base/'geckodriver-smoke.log','w')
proc=subprocess.Popen([str(base/'geckodriver'),'--host','127.0.0.1','--port',str(port),'--allow-system-access'],stdout=log,stderr=subprocess.STDOUT)
sid=None
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def http(method,path,body=None,timeout=20):
 req=urllib.request.Request(server+path, None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'},method=method)
 try:
  with opener.open(req,timeout=timeout) as r:d=json.load(r)
 except urllib.error.HTTPError as e:
  raise RuntimeError(e.read().decode()[:2000]) from None
 return d['value']
def cmd(method,path,body=None,timeout=20):
 return http(method,'/session/'+sid+path,body,timeout)
def js(script,args=None):
 return cmd('POST','/execute/sync',{'script':script,'args':args or []})
try:
 for _ in range(50):
  try:http('GET','/status',timeout=1);break
  except Exception:time.sleep(.15)
 else:raise RuntimeError('driver startup failed')
 cap=http('POST','/session',{'capabilities':{'alwaysMatch':{'browserName':'firefox','moz:firefoxOptions':{'binary':str(base/'firefox/firefox'),'args':['-headless','-no-remote'],'prefs':{'browser.shell.checkDefaultBrowser':False,'browser.startup.page':0}}}}},timeout=35)
 sid=cap['sessionId'];print('REAL_FIREFOX',cap['capabilities']['browserVersion'],flush=True)
 assert not cap['capabilities'].get('moz:profile','').startswith(str(Path.home()/'.mozilla/firefox/'))
 addon=cmd('POST','/moz/addon/install',{'path':str(archive),'temporary':True})
 print('EXACT_PACKAGE_TEMP_INSTALLED',addon,hashlib.sha256(archive.read_bytes()).hexdigest(),flush=True)
 cmd('POST','/moz/context',{'context':'chrome'})
 uuids=js("return JSON.parse(Services.prefs.getStringPref('extensions.webextensions.uuids','{}'));")
 uuid=uuids[addon]
 print('UUID_PRESENT',bool(uuid),flush=True)
 side=js("return typeof SidebarController==='undefined'?{available:false}:{available:true,keys:Array.from(SidebarController.sidebars.keys())};")
 print('SIDEBAR_REGISTRY',side,flush=True)
 cmd('POST','/moz/context',{'context':'content'})
 cmd('POST','/url',{'url':'moz-extension://'+uuid+'/panel.html'})
 for _ in range(20):
  d=js("return {title:document.title,composer:!!document.querySelector('#composer'),message:!!document.querySelector('#message'),send:!!document.querySelector('#send'),file:!!document.querySelector('#file'),mic:!!document.querySelector('#record'),signin:!!document.querySelector('#sign-in'),telegram:Array.from(document.links).some(a=>a.href.includes('t.me/'))};")
  if d.get('composer') and d.get('title')=='LUCH Agent':break
  time.sleep(.25)
 print('REAL_AGENT_CHAT_DOM',d,flush=True)
 assert all(d[k] for k in ('composer','message','send','file','mic','signin')) and d['telegram'],d
 assert js("return document.querySelector('#open-web').href.includes('/agent/app/') && document.querySelector('#open-telegram').href.endsWith('?start=continue')")
 js("document.querySelector('#message').value='Test direct chat';document.querySelector('#composer').requestSubmit();")
 for _ in range(20):
  notice=js("return document.querySelector('#notice').textContent;")
  if notice:break
  time.sleep(.15)
 assert 'Sign in' in notice or 'Войдите' in notice,notice
 print('UNAUTHENTICATED_COMPOSER_GATED',notice,flush=True)
 # Native browser sidebar registry proof, followed by opening the actual sidebar in browser chrome.
 cmd('POST','/moz/context',{'context':'chrome'})
 ids=side.get('keys',[])
 target=next((x for x in ids if 'browser-companion' in x.lower() or 'luch' in x.lower()),None)
 if target:
  result=cmd('POST','/execute/async',{'script':"let id=arguments[0],done=arguments[arguments.length-1];Promise.resolve(SidebarController.show(id)).then(()=>done({current:SidebarController.currentID||SidebarController.currentId||'',isOpen:SidebarController.isOpen,src:document.getElementById('sidebar')?.getAttribute('src')}),e=>done({error:String(e)}));",'args':[target]})
  print('NATIVE_SIDEBAR',result,flush=True)
  assert result.get('isOpen') is True and result.get('current')==target,result
 else:raise RuntimeError('Native Firefox sidebar missing')
 cmd('POST','/moz/context',{'context':'content'})
 cmd('POST','/url',{'url':'https://luch.lenarsalimov.ru/home/telegram/oauth/agent/app/?open=browser'})
 for _ in range(40):
  d=js("return {web:document.body.classList.contains('website'),composer:!!document.querySelector('#composer'),guide:document.querySelector('#browser-guide')?.hidden===false,extension:document.querySelector('#open-extension')?.hidden===false,telegram:document.querySelector('#open-telegram')?.href?.endsWith('?start=continue'),notice:document.querySelector('#notice')?.textContent};")
  if d.get('web') and d.get('notice'):break
  time.sleep(.25)
 print('PUBLIC_WEBSITE_DOM',d,flush=True)
 assert all(d[k] for k in ('web','composer','guide','extension','telegram')),d
 assert 'Sign in' in d['notice'] or 'Войдите' in d['notice'],d
 print('REAL_FIREFOX_SHARED_CHAT_AND_PUBLIC_WEBSITE_PASS',flush=True)
finally:
 if sid:
  try:http('DELETE','/session/'+sid,timeout=10)
  except Exception:pass
 proc.terminate()
 try:proc.wait(timeout=5)
 except subprocess.TimeoutExpired:proc.kill();proc.wait()
 log.close()
