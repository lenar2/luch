#!/usr/bin/env python3
"""Build Firefox MV3 candidate from the canonical shared Browser Companion code."""
from pathlib import Path
import tempfile, json, zipfile, hashlib, sys, re, subprocess
from importlib.machinery import SourceFileLoader
ROOT=Path(__file__).resolve().parent
BASE=SourceFileLoader('chromium_builder',str(ROOT/'build-browser-variants.py')).load_module()
def replace(text,old,new):
    if old not in text: raise RuntimeError('Source contract changed: '+old[:100])
    return text.replace(old,new)
def build(out,version='0.8.13'):
    with tempfile.TemporaryDirectory() as d:
        parent=BASE.build('opera',version,Path(d))
        with zipfile.ZipFile(parent) as z: files={n:z.read(n) for n in z.namelist()}
    m=json.loads(files['manifest.json'])
    m.pop('minimum_chrome_version',None)
    m['permissions'].remove('debugger')
    m['background']={'scripts':['dom-ops.js','extended-dom-ops.js','background.js'],'persistent':False}
    m['sidebar_action']['open_at_install']=False
    m['browser_specific_settings']={'gecko':{'id':'browser-companion@luch.lenarsalimov.ru','strict_min_version':'140.0',
        'data_collection_permissions':{'required':['authenticationInfo','personallyIdentifyingInfo','browsingActivity','websiteContent','websiteActivity','personalCommunications','searchTerms','financialAndPaymentInfo','healthInfo','locationInfo']}}}
    # Exact-tab capture needs the broader <all_urls> permission in Firefox.
    # Do NOT enlarge the existing HTTP(S) scope just to provide screenshots.
    # Firefox candidate therefore has no screenshot / native-pointer / native-key capability.
    disabled=['screenshot','pointer_move','pointer_click','pointer_double_click','pointer_drag','pointer_wheel','press_key','key_chord']
    bg=files['background.js'].decode()
    bg=replace(bg,"importScripts('dom-ops.js','extended-dom-ops.js');","const webext=globalThis.browser;")
    bg=re.sub(r'\bchrome\.', 'webext.',bg)
    bg=replace(bg,"const POINTER_OPS=Object.freeze(['pointer_move','pointer_click','pointer_double_click','pointer_drag','pointer_wheel']);","const POINTER_OPS=Object.freeze([]);")
    # Keep only actually supported operation names, including in capability responses.
    bg=replace(bg,"'scroll_position','screenshot','tab_info'","'scroll_position','tab_info'")
    bg=replace(bg,"'set_zoom','press_key','key_chord','download_url'","'set_zoom','download_url'")
    bg=replace(bg,"const browser=/OPR\\//.test(ua)?'opera':/Edg\\//.test(ua)?'edge':'chrome';","const browser='firefox';")
    bg=replace(bg,"{permissions:['tabs','downloads','debugger']}","{permissions:['tabs','downloads']}")
    bg=replace(bg,"preciseCursor:true","preciseCursor:false")
    bg=replace(bg,"await webext.permissions.contains({permissions:['debugger']})","false")
    bg=replace(bg,"const names=['tabs','debugger','downloads'];","const names=['tabs','downloads'];")
    # Reject known unsupported calls with truthful capability error, before any execution.
    bg=replace(bg,"if(!READ.has(op)&&!INTERACT.has(op))return {ok:false,error:'ACTION_NOT_ALLOWED'};",
        "if("+json.dumps(disabled)+".includes(op))return {ok:false,error:'BROWSER_CAPABILITY_UNSUPPORTED'};\n if(!READ.has(op)&&!INTERACT.has(op))return {ok:false,error:'ACTION_NOT_ALLOWED'};")
    # Firefox exposes promises through the browser namespace.
    js=re.sub(r'\bchrome\.', 'webext.',files['popup.js'].decode())
    js="const webext=globalThis.browser;\n"+js
    js=replace(js,'const panelApi=webext.sidePanel;', "const panelApi=webext.sidebarAction;")
    js=replace(js,'panelApi.open({windowId:currentPanelWindow})','panelApi.open()')
    js=replace(js,"The browser grants website, tabs, downloads and debugger access when installing the extension.","The browser grants website, tabs and downloads access when installing the extension.")
    js=replace(js,"Браузер выдаёт доступ к сайтам, вкладкам, загрузкам и отладчику при установке расширения.","Браузер выдаёт доступ к сайтам, вкладкам и загрузкам при установке расширения.")
    # Do not advertise absent Chromium operations.
    js=replace(js,"setTexts();renderBetaOffer();", """setTexts();renderBetaOffer();
webext.runtime.sendMessage({op:'capabilities'}).then(r=>{if(r?.ok&&Number.isInteger(r.total))$('feature-count').textContent=String(r.total)}).catch(()=>{});""")
    files['background.js']=bg.encode()
    files['popup.js']=js.encode()
    files['manifest.json']=(json.dumps(m,ensure_ascii=False,indent=2)+'\n').encode()
    for n in ('popup.html','panel.html'):
        html=files[n].decode().replace('<strong id="feature-count">101</strong>','<strong id="feature-count">93</strong>')
        files[n]=html.encode()
    out.mkdir(parents=True,exist_ok=True)
    target=out/f'LUCH-Browser-Companion-firefox-v{version}-FREE-BETA-candidate.zip'
    with zipfile.ZipFile(target,'w') as z:
        for name,value in sorted(files.items()):
            info=zipfile.ZipInfo(name,date_time=(2026,12,2,0,0,0));info.create_system=3;info.external_attr=0o100644<<16
            z.writestr(info,value,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with tempfile.TemporaryDirectory() as d:
        with zipfile.ZipFile(target) as z:
            assert z.testzip() is None
            z.extractall(d)
        for f in ('background.js','popup.js','dom-ops.js','extended-dom-ops.js'):
            subprocess.run(['node','--check',str(Path(d)/f)],check=True)
    print('FIREFOX_CANDIDATE',target,hashlib.sha256(target.read_bytes()).hexdigest())
    return target
if __name__=='__main__':build(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'dist')
