import os,sys,json,time,subprocess,urllib.request,urllib.error,socket,hashlib,zipfile,tempfile,threading,queue
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
base=Path(sys.argv[1]).resolve()
archive=Path(sys.argv[2]).resolve()
state={'grants':[],'jobs':[],'results':{},'pair':None}
lock=threading.Lock()
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def reply(self,obj,status=200):
  data=json.dumps(obj).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self):
  p=self.path.split('?')[0]
  if p=='/fixture':
   data=b'<!doctype html><meta charset="utf-8"><title>LUCH test fixture</title><p id="marker">LUCH Firefox original</p><button id="action" onclick="document.getElementById(\'marker\').textContent=\'LUCH Firefox clicked\'">Test action</button>'
   self.send_response(200);self.send_header('Content-Type','text/html');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
  if self.headers.get('Authorization')!='Bearer FIXTURE-ONLY':return self.reply({'ok':False,'error':'DEVICE_UNAUTHORIZED'},401)
  if p.endswith('/health'):return self.reply({'ok':True,'paired':True})
  if p.endswith('/extension/jobs'):
   with lock:jobs=state['jobs'][:];state['jobs'].clear()
   return self.reply({'ok':True,'jobs':jobs})
  self.reply({'ok':False,'error':'missing'},404)
 def do_POST(self):
  p=self.path.split('?')[0];body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
  if p.endswith('/pair'):
   if body.get('code')!='12345678':return self.reply({'ok':False,'error':'fixture code'},403)
   state['pair']=body;return self.reply({'ok':True,'token':'FIXTURE-ONLY'})
  if self.headers.get('Authorization')!='Bearer FIXTURE-ONLY':return self.reply({'ok':False,'error':'DEVICE_UNAUTHORIZED'},401)
  with lock:
   if p.endswith('/extension/grants'):state['grants']=body['grants']
   elif p.endswith('/extension/result'):state['results'][body['jobId']]=body['result']
  self.reply({'ok':True})
relay=ThreadingHTTPServer(('127.0.0.1',0),Handler)
thread=threading.Thread(target=relay.serve_forever,daemon=True);thread.start()
origin='http://127.0.0.1:'+str(relay.server_port)
tmp=tempfile.TemporaryDirectory(prefix='luch-firefox-fixture-')
fixture=Path(tmp.name)/'fixture.zip'
with zipfile.ZipFile(archive) as z,zipfile.ZipFile(fixture,'w',zipfile.ZIP_DEFLATED) as out:
 for n in z.namelist():
  b=z.read(n)
  if n=='background.js':
   old=b'https://api.lenarsalimov.ru/luch/browser';assert b.count(old)==1
   b=b.replace(old,(origin+'/luch/browser').encode())
  out.writestr(n,b)
s=socket.socket();s.bind(('127.0.0.1',0));port=s.getsockname()[1];s.close()
server='http://127.0.0.1:'+str(port)
log=open(base/'geckodriver-fixture.log','w')
proc=subprocess.Popen([str(base/'geckodriver'),'--host','127.0.0.1','--port',str(port),'--allow-system-access'],stdout=log,stderr=subprocess.STDOUT)
sid=None
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
def http(method,path,body=None,timeout=20):
 req=urllib.request.Request(server+path,None if body is None else json.dumps(body).encode(),{'Content-Type':'application/json'},method=method)
 try:
  with opener.open(req,timeout=timeout) as r:d=json.load(r)
 except urllib.error.HTTPError as e:raise RuntimeError(e.read().decode()[:2000]) from None
 return d['value']
def cmd(method,path,body=None,timeout=20):return http(method,'/session/'+sid+path,body,timeout)
def js(script,args=None):return cmd('POST','/execute/sync',{'script':script,'args':args or []})
def message(data):
 return cmd('POST','/execute/async',{'script':"let m=arguments[0],done=arguments[arguments.length-1];browser.runtime.sendMessage(m).then(done,e=>done({error:String(e)}))",'args':[data]})
def wait(fn,timeout=15):
 end=time.monotonic()+timeout
 while time.monotonic()<end:
  v=fn()
  if v:return v
  time.sleep(.15)
 raise RuntimeError('fixture timeout')
def job(op,args=None):
 id='job-'+op+'-'+str(len(state['results']))
 with lock:state['jobs'].append({'id':id,'targetId':target,'op':op,'args':args or {}})
 return wait(lambda:state['results'].get(id))
try:
 for _ in range(50):
  try:http('GET','/status',timeout=1);break
  except Exception:time.sleep(.15)
 else:raise RuntimeError('driver startup failed')
 cap=http('POST','/session',{'capabilities':{'alwaysMatch':{'browserName':'firefox','moz:firefoxOptions':{'binary':str(base/'firefox/firefox'),'args':['-headless','-no-remote'],'prefs':{'browser.shell.checkDefaultBrowser':False,'browser.startup.page':0}}}}},timeout=35)
 sid=cap['sessionId'];print('FIREFOX_FIXTURE_RUNTIME',cap['capabilities']['browserVersion'],flush=True)
 addon=cmd('POST','/moz/addon/install',{'path':str(fixture),'temporary':True})
 cmd('POST','/moz/context',{'context':'chrome'})
 uuid=js("return JSON.parse(Services.prefs.getStringPref('extensions.webextensions.uuids','{}'));")[addon]
 cmd('POST','/moz/context',{'context':'content'})
 cmd('POST','/url',{'url':origin+'/fixture'})
 site=cmd('GET','/window')
 ext=cmd('POST','/window/new',{'type':'tab'})['handle']
 cmd('POST','/window',{'handle':ext})
 cmd('POST','/url',{'url':'moz-extension://'+uuid+'/panel.html'})
 paired=message({'op':'pair','code':'12345678'})
 assert paired.get('ok') is True,paired
 assert state['pair']['browser']=='firefox'
 grants=wait(lambda:[g for g in state['grants'] if g.get('url')==origin+'/fixture'])
 g=grants[0]
 assert g['preciseCursor'] is False
 target='ext:'+str(g['tabId'])+':'+g['grantId']
 print('REAL_FIREFOX_FIXTURE_PAIRED',flush=True)
 r=job('read_text',{'selector':'#marker'})
 assert r.get('ok') and 'LUCH Firefox original' in r.get('text',''),r
 print('REAL_DOM_READ_PASS',flush=True)
 r=job('click',{'selector':'#action'})
 assert r.get('ok'),r
 cmd('POST','/window',{'handle':site})
 assert js("return document.getElementById('marker').textContent")=='LUCH Firefox clicked'
 print('REAL_DOM_CLICK_READBACK_PASS',flush=True)
 cmd('POST','/window',{'handle':ext})
 r=message({'op':'disable-full'});assert r.get('ok'),r
 wait(lambda:state['grants']==[])
 r=job('read_text',{'selector':'#marker'})
 assert r.get('error')=='USER_TAB_PERMISSION_REQUIRED',r
 print('REAL_REVOKE_PASS',flush=True)
 print('FIREFOX_LOCAL_RELAY_E2E_PASS (synthetic relay; only endpoint modified)',flush=True)
finally:
 if sid:
  try:http('DELETE','/session/'+sid,timeout=10)
  except Exception:pass
 proc.terminate()
 try:proc.wait(timeout=5)
 except subprocess.TimeoutExpired:proc.kill();proc.wait()
 log.close();relay.shutdown();relay.server_close();tmp.cleanup()
