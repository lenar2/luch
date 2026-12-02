#!/usr/bin/env python3
"""Build native Agent chat on the tested 0.8.13 Browser Companion base."""
from pathlib import Path
import tempfile, json, zipfile, hashlib, sys, re, subprocess
from importlib.machinery import SourceFileLoader
ROOT=Path(__file__).resolve().parent
BASE=SourceFileLoader('chromium_builder',str(ROOT/'build-browser-variants.py')).load_module()
FF=SourceFileLoader('firefox_builder',str(ROOT/'build-firefox-variant.py')).load_module()
SAFARI=SourceFileLoader('safari_builder',str(ROOT/'build-safari-variant.py')).load_module()
def build(browser,out):
    with tempfile.TemporaryDirectory() as d:
        parent=Path(d)
        source=FF.build(parent,'0.8.15') if browser=='firefox' else SAFARI.build(parent,'0.8.15') if browser=='safari' else BASE.build(browser,'0.8.15',parent)
        with zipfile.ZipFile(source) as z:files={n:z.read(n) for n in z.namelist()}
    m=json.loads(files['manifest.json'])
    # Exact first-party API origin, no new site categories or third-party access.
    api='https://luch.lenarsalimov.ru/home/telegram/oauth/agent/*'
    if api not in m['host_permissions']:m['host_permissions'].append(api)
    files['manifest.json']=(json.dumps(m,ensure_ascii=False,indent=2)+'\n').encode()
    for n in ('panel.html','panel-chat.css','panel-chat.js'):
        files[n]=(ROOT/'extension'/n).read_bytes()
    # Agent is native panel, not the Telegram link. Preserve existing Browser controls.
    h=files['popup.html'].decode()
    h,n=re.subn(r'<span id="beta-agent-desc">.*?</span><a id="beta-agent-link"[^>]*>.*?</a>', '<span id="beta-agent-desc">Chat with LUCH Agent directly in the extension.</span><button id="beta-agent-link" type="button" class="secondary">Open LUCH Agent</button>',h,count=1)
    assert n==1
    files['popup.html']=h.encode()
    js=files['popup.js'].decode()
    start=js.index('const nativePanelButton=')
    end=js.index("setTexts();renderBetaOffer();",start)
    namespace='webext' if browser in ('firefox','safari') else 'chrome'
    block="""const nativePanelButton=$('open-native-panel');
const agentButton=$('beta-agent-link');
const panelHint=$('panel-hint');
const embedded=typeof window!=='undefined'&&window.top!==window.self;
const browserApi=NAMESPACE;
const panelApi=browserApi.sidePanel||browserApi.sidebarAction;
let currentPanelWindow=null;
function renderBetaOffer(){
 const ru=lang==='ru';
 $('beta-free-title').textContent=ru?'LUCH Browser · Бесплатно':'LUCH Browser · Free';
 $('beta-free-desc').textContent=ru?'Подключите свой поддерживаемый ИИ. Расширение бесплатно.':'Use your own supported AI. The browser extension is free.';
 $('beta-agent-title').textContent=ru?'LUCH Agent · Бесплатная бета':'LUCH Agent · Free beta';
 $('beta-agent-desc').textContent=ru?'Общайтесь с агентом прямо в расширении: текст, голос и файлы.':'Chat with LUCH Agent directly in the extension: text, voice and files.';
 agentButton.textContent=ru?'Открыть LUCH Agent':'Open LUCH Agent';
 nativePanelButton.hidden=true;panelHint.hidden=true;
 if(embedded)agentButton.hidden=true;
}
agentButton.addEventListener('click',()=>{
 if(embedded)return;
 const fallback=()=>browserApi.tabs.create({url:browserApi.runtime.getURL('panel.html')});
 if(browserApi.sidePanel?.open&&currentPanelWindow!==null){browserApi.sidePanel.open({windowId:currentPanelWindow}).catch(fallback);return}
 if(browserApi.sidebarAction?.open){browserApi.sidebarAction.open().catch(fallback);return}
 fallback();
});
if(browserApi.windows?.getCurrent)browserApi.windows.getCurrent().then(w=>{currentPanelWindow=w.id}).catch(()=>{});
""".replace('NAMESPACE',namespace)
    js=js[:start]+block+js[end:]
    files['popup.js']=js.encode()
    assert files['panel.html'].count(b'https://t.me/LuchAgentBot?start=continue') == 1 and b't.me/LuchAgentBot' not in files['popup.html']
    assert b'id="message"' in files['panel.html'] and b'id="composer"' in files['panel.html']
    out.mkdir(parents=True,exist_ok=True)
    target=out/f'LUCH-Browser-Companion-{browser}-v0.8.15-AGENT-CHAT-candidate.zip'
    with zipfile.ZipFile(target,'w') as z:
      for n,b in sorted(files.items()):
        info=zipfile.ZipInfo(n,date_time=(2026,12,2,0,0,0));info.create_system=3;info.external_attr=0o100644<<16
        z.writestr(info,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with tempfile.TemporaryDirectory() as d:
      with zipfile.ZipFile(target) as z:assert z.testzip() is None;z.extractall(d)
      for f in ('background.js','popup.js','panel-chat.js'):
        subprocess.run(['node','--check',str(Path(d)/f)],check=True)
    print('CHAT_CANDIDATE',browser,target.name,target.stat().st_size,hashlib.sha256(target.read_bytes()).hexdigest())
    return target
if __name__=='__main__':
    out=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'dist'
    for b in ('chrome','opera','edge','brave','yandex','firefox','safari'):build(b,out)
