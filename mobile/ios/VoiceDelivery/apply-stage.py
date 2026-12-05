#!/usr/bin/env python3
"""Stage the mobile owner's additive Home voice changes on the release owner's exact candidate.
Do not run on a live mount. Takes existing stage root containing app/server.py and frontend/index.html.
"""
from pathlib import Path
import sys
import re
root=Path(sys.argv[1])
source=Path(__file__).parent
server=root/"app/server.py"
html=root/"frontend/index.html"
s=server.read_text()
h=html.read_text()
old='self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")'
new='''# Only the existing same-origin Home HTML may ask for microphone permission.
        microphone = "(self)" if status == 200 and ctype.startswith("text/html") and self.path.split("?",1)[0] in ("/", "/index.html", "/home/") else "()"
        self.send_header("Permissions-Policy", f"camera=(), microphone={microphone}, geolocation=(), payment=()")'''
assert s.count(old)==1, "Header source differs: inspect current release instead of overwriting."
anchor='<script defer src="app.js"></script>'
assert h.count(anchor)==1 and "luch-voice.js" not in h, "HTML source differs: inspect exact current release."
assert all(f'id="{x}"' in h for x in ["account-chat-message","agent-input"])
for f in ["luch-voice.js","luch-voice.css"]:
    assert not (root/"frontend"/f).exists(), "Already present: reconcile existing release."
route='"/direct-browser.css"):'
assert s.count(route)==1, "Static allowlist differs: inspect current release."
s=s.replace(route,'"/direct-browser.css","/luch-voice.js","/luch-voice.css"):')
server.write_text(s.replace(old,new))
html.write_text(h.replace(anchor,anchor+'\n  <link rel="stylesheet" href="luch-voice.css">\n  <script defer src="luch-voice.js"></script>'))
for f in ["luch-voice.js","luch-voice.css"]:
    (root/"frontend"/f).write_bytes((source/f).read_bytes())
compile(server.read_text(),str(server),"exec")
print("Voice assets + same-origin HTML permission staged. Not a deployment.")
