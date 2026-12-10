"""Produce a candidate overlay against the current app without modifying it."""
import pathlib,sys,shutil,json,hashlib
source,stage=map(pathlib.Path,sys.argv[1:3])
here=pathlib.Path(__file__).parent
stage.mkdir(parents=True,exist_ok=True)
pins={}
def patch(name,replacements):
    path=pathlib.Path(name);original=(source/path).read_text();edited=original
    for before,after in replacements:
        if edited.count(before)!=1:raise RuntimeError("integration_anchor_changed:"+name+":"+before[:80])
        edited=edited.replace(before,after,1)
    target=stage/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(edited)
    if path.suffix==".py":compile(edited,name,"exec")
    pins[name]={"pre":hashlib.sha256((source/path).read_bytes()).hexdigest(),"post":hashlib.sha256(target.read_bytes()).hexdigest()}
patch("telegram_mts_voice.py",[('VOICES = {"gleb": "gavrilov", "maria": "borisova"}','VOICES = {"gleb": "gavrilov", "maria": "borisova", "islam": "gandzhaev"}')])
patch("browser_agent.py",[
('        files["app/panel-core-tasks.css"]=', '        files["app/luch-live.js"]=("luch-live.js","application/javascript; charset=utf-8")\n        files["app/luch-live-host.js"]=("luch-live-host.js","application/javascript; charset=utf-8")\n        files["app/luch-live.css"]=("luch-live.css","text/css; charset=utf-8")\n        files["app/panel-core-tasks.css"]='),
('            elif op=="chat":','            elif op.startswith("live/"):\n                if not scoped_web:raise ChatError("web_session_required")\n                import luch_live\n                try:out=luch_live.handle(self,token,data,op)\n                except luch_live.LiveError as error:raise ChatError(str(error)) from None\n            elif op=="chat":')
])
controls='<section id="live-controls" hidden aria-label="LUCH Live"><button type="button" id="live-start">Live · Начать разговор</button><button type="button" id="live-stop" hidden>End · Завершить</button><select id="live-voice" aria-label="Voice"><option value="maria">Мария</option><option value="islam">Ислам (проба)</option><option value="gleb">Глеб</option></select><span id="live-status" role="status" aria-live="polite"></span></section>'
patch("agent-web-r160/panel.html",[
('</head>','<link rel="stylesheet" href="luch-live.css"></head>'),
('</form><small id="footer-note">',controls+'</form><small id="footer-note">'),
('</body></html>','<script src="luch-live.js"></script><script src="luch-live-host.js"></script></body></html>')])
for name in ("luch_live.py","luch-live.js","luch-live.css","luch-live-host.js"):
    p=pathlib.Path(name) if name.endswith(".py") else pathlib.Path("agent-web-r160")/name
    dst=stage/p;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(here/name,dst)
    pins[str(p)]={"pre":hashlib.sha256((source/p).read_bytes()).hexdigest() if (source/p).exists() else None,"post":hashlib.sha256(dst.read_bytes()).hexdigest()}
(stage/"manifest.json").write_text(json.dumps(pins,indent=2))
print(json.dumps({"files":len(pins)}))
