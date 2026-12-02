#!/usr/bin/env python3
"""Build native Chrome/Opera/Edge side panels from one allowlisted extension source."""
import json, hashlib, sys, zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
EXT=ROOT/'extension'
BASE=['manifest.json','background.js','dom-ops.js','extended-dom-ops.js','popup.html','popup.css','popup.js',
      'assets/icon-16.png','assets/icon-32.png','assets/icon-48.png','assets/icon-128.png',
      'assets/luch-brand-r22.svg','assets/luch-ray-mark.svg','_locales/en/messages.json','_locales/ru/messages.json',
      'panel.css','panel-runtime.js']
def build(browser,version,out):
    if browser not in ('chrome','opera','edge','brave','yandex'): raise ValueError('unsupported target '+browser)
    files={n:(EXT/n).read_bytes() for n in BASE}
    manifest=json.loads(files['manifest.json'])
    manifest['version']=version
    if browser in ('chrome','edge','brave','yandex'):
        manifest['permissions'].append('sidePanel')
        manifest['side_panel']={'default_path':'panel.html'}
    else:
        manifest['sidebar_action']={'default_icon':'assets/icon-32.png','default_title':'LUCH','default_panel':'panel.html'}
    files['manifest.json']=(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n').encode()
    html=files['popup.html'].decode()
    html=html.replace('<link rel="stylesheet" href="popup.css">','<link rel="stylesheet" href="popup.css">\n  <link rel="stylesheet" href="panel.css">',1)
    quickstart='''<section class="panel-quickstart" aria-label="Agent quick start">
    <h2 id="quick-title">Delegate a task</h2>
    <p id="quick-message">Send text, voice or a file in Telegram.</p>
    <p id="quick-public">Public information via web search.</p>
    <dl><dt>/connect</dt><dd id="quick-connect">Link your LUCH account</dd>
      <dt>/devices</dt><dd id="quick-devices">Connected devices</dd>
      <dt>/account</dt><dd id="quick-account">Free beta balance</dd></dl>
    <small id="quick-note">Personal computer actions require a connected device.</small>
    </section>'''
    html=html.replace('<footer>',quickstart+'\n  <footer>',1)
    html=html.replace('<footer>','<a class="panel-workspace" id="panel-workspace" href="https://luch.lenarsalimov.ru/en/connect/" target="_blank" rel="noopener noreferrer">Connect your AI · setup guide</a>\n  <footer>',1)
    html=html.replace('<script src="popup.js"></script>','<script src="popup.js"></script>\n<script src="panel-runtime.js"></script>',1)
    files['panel.html']=html.encode()
    out.mkdir(parents=True,exist_ok=True)
    target=out/f'LUCH-Browser-Companion-{browser}-v{version}-FREE-BETA.zip'
    with zipfile.ZipFile(target,'w') as z:
        for name,value in sorted(files.items()):
            info=zipfile.ZipInfo(name,date_time=(2026,12,1,0,0,0));info.create_system=3;info.external_attr=0o100644<<16
            z.writestr(info,value,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
        m=json.loads(z.read('manifest.json'))
        assert m['version']==version and set(z.namelist())==set(files)
        assert set(m['permissions'])-set(json.loads((EXT/'manifest.json').read_text())['permissions'])==({'sidePanel'} if browser!='opera' else set())
        assert all(z.read(n)==(EXT/n).read_bytes() for n in BASE if n!='manifest.json')
        assert b'popup.js' in z.read('panel.html') and b'panel-runtime.js' in z.read('panel.html')
        assert ('side_panel' in m)==(browser!='opera') and ('sidebar_action' in m)==(browser=='opera')
    print(browser,target.name,target.stat().st_size,hashlib.sha256(target.read_bytes()).hexdigest())
    return target
if __name__=='__main__':
    out=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'dist'
    for b in ('chrome','opera','edge','brave','yandex'):build(b,'0.8.13',out)
