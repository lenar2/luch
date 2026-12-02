#!/usr/bin/env python3
"""Build a Safari-compatible Web Extension input; signing/runtime require Apple tools."""
from pathlib import Path
import tempfile,json,zipfile,hashlib,sys,subprocess
from importlib.machinery import SourceFileLoader
ROOT=Path(__file__).resolve().parent
FF=SourceFileLoader('firefox_builder',str(ROOT/'build-firefox-variant.py')).load_module()
def rep(s,old,new):
    if old not in s:raise RuntimeError('Source contract changed: '+old[:100])
    return s.replace(old,new)
def build(out,version='0.8.13'):
    with tempfile.TemporaryDirectory() as d:
        archive=FF.build(Path(d),version)
        with zipfile.ZipFile(archive) as z:files={n:z.read(n) for n in z.namelist()}
    m=json.loads(files['manifest.json'])
    m.pop('sidebar_action',None)
    m['browser_specific_settings']={'safari':{'strict_min_version':'16.4'}}
    m['permissions'].remove('downloads')
    # Safari has no sidebarAction/sidePanel or downloads API; use its own popup and a control tab.
    bg=files['background.js'].decode()
    bg=rep(bg,"const browser='firefox';","const browser='safari';")
    bg=rep(bg,"{permissions:['tabs','downloads']}","{permissions:['tabs']}")
    bg=rep(bg,"const names=['tabs','downloads'];","const names=['tabs'];")
    bg=rep(bg,"'get_browser_capabilities','downloads_list','wait_for_url'","'get_browser_capabilities','wait_for_url'")
    bg=rep(bg,"'unmute_tab','move_tab','discard_tab','set_zoom','download_url'","'unmute_tab','set_zoom'")
    bg=rep(bg,'"key_chord"].includes(op)','"key_chord","downloads_list","download_url","move_tab","discard_tab"].includes(op)')
    bg=rep(bg,"fullMode:connected&&await fullModeEnabled()","fullMode:connected&&await fullModeEnabled()&&hasTabs&&await webext.permissions.contains({origins:FULL_ORIGINS})")
    bg=rep(bg,"{periodInMinutes:0.5}","{periodInMinutes:1}")
    js=files['popup.js'].decode()
    js=rep(js,"const panelApi=webext.sidebarAction;","const panelApi={open:()=>webext.tabs.create({url:webext.runtime.getURL('panel.html')})};")
    replacements={
      'Open side panel':'Open LUCH control page',
      'Открыть боковую панель':'Открыть страницу управления LUCH',
      'The browser extension and side panel are free.':'The browser extension and control page are free.',
      'Расширение и боковая панель бесплатны.':'Расширение и страница управления бесплатны.',
      'The browser grants website, tabs and downloads access when installing the extension.':'Grant website access using Safari extension settings. This is required to let LUCH read and interact with websites.',
      'Браузер выдаёт доступ к сайтам, вкладкам и загрузкам при установке расширения. Дополнительных подтверждений в LUCH не будет:':'Разрешите доступ к сайтам в настройках расширений Safari, чтобы LUCH мог работать с ними.',
      'Open LUCH from the browser’s side panel menu.':'Open LUCH from its Safari toolbar button.',
      'Откройте LUCH в меню боковой панели браузера.':'Откройте LUCH через кнопку расширения Safari.'
    }
    for old,new in replacements.items():js=js.replace(old,new)
    files['background.js']=bg.encode();files['popup.js']=js.encode()
    files['manifest.json']=(json.dumps(m,ensure_ascii=False,indent=2)+'\n').encode()
    for n in ('popup.html','panel.html'):
      s=files[n].decode().replace('<strong id="feature-count">93</strong>','<strong id="feature-count">89</strong>')
      for old,new in replacements.items():s=s.replace(old,new)
      files[n]=s.encode()
    out.mkdir(parents=True,exist_ok=True)
    target=out/f'LUCH-Browser-Companion-safari-v{version}-PACKAGER-INPUT.zip'
    with zipfile.ZipFile(target,'w') as z:
      for n,b in sorted(files.items()):
        info=zipfile.ZipInfo(n,date_time=(2026,12,2,0,0,0));info.create_system=3;info.external_attr=0o100644<<16
        z.writestr(info,b,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with tempfile.TemporaryDirectory() as d:
      with zipfile.ZipFile(target) as z:assert z.testzip() is None;z.extractall(d)
      for f in ('background.js','popup.js','dom-ops.js','extended-dom-ops.js','panel-runtime.js'):
        subprocess.run(['node','--check',str(Path(d)/f)],check=True)
    print('SAFARI_PACKAGER_INPUT',target,hashlib.sha256(target.read_bytes()).hexdigest())
    return target
if __name__=='__main__':build(Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'dist')
