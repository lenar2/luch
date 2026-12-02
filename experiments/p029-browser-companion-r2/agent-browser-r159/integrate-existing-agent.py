from pathlib import Path
import shutil,hashlib
root=Path.home()/'.local/share/luch-telegram-agent-r1-20261201'
stage=root/'browser-chat-r159-candidate'
for n in ('bot.py','oauth_link.py','media_input.py'):
 shutil.copy2(root/n,stage/n)
p=stage/'bot.py';s=p.read_text()
def rep(a,b):
 global s
 assert a in s,a[:150]
 s=s.replace(a,b,1)
rep('import oauth_link as oauth','import oauth_link as oauth\nimport browser_agent as web_agent')
rep('        # A prior PROCESSING task may have called tools. Never replay it blindly.','        web_agent.ensure_tables(self.db)\n        # A prior PROCESSING task may have called tools. Never replay it blindly.')
rep('        return self.db.execute("SELECT lang,started,spent FROM users WHERE uid=?",(uid,)).fetchone()','''        lang,started,spent=self.db.execute("SELECT lang,started,spent FROM users WHERE uid=?",(uid,)).fetchone()
        return lang,started,web_agent.spend_for_telegram(self.db,uid)''')
rep('        return spent<TRIAL_MICROUSD','        return web_agent.spend_for_telegram(self.db,uid)<TRIAL_MICROUSD')
rep('''        return b
    def connect_prompt''','''        if b and b.get("oauth_client_id"):web_agent.map_telegram(self.store.db,uid,b.get("luch_account_id"))
        return b
    def connect_prompt''')
rep('''    def process(self,item):
        update_id,uid,message=item''','''    def process(self,item):
        uid=item[1]
        b=binding_for(self.root,uid)
        if b and b.get("oauth_client_id"):web_agent.map_telegram(self.store.db,uid,b.get("luch_account_id"))
        identity=web_agent.account_of(self.store.db,uid) or ("telegram:"+str(uid))
        with web_agent.account_lock(identity):return self._process(item)
    def _process(self,item):
        update_id,uid,message=item''')
rep('count=self.link.confirm(uid,message.split()[1][5:])','count=self.link.confirm(uid,message.split()[1][5:])\n                self.current_binding(uid)')
rep('        if self.link:oauth.serve(self.link)','''        if self.link:
            direct=web_agent.BrowserAgent(self.root,self.model,self.key,TRIAL_MICROUSD,cost_microusd) if (self.root/"oauth-browser-client.json").is_file() else None
            oauth.serve(self.link,browser_agent=direct)''')
p.write_text(s)
p=stage/'oauth_link.py';s=p.read_text()
rep('def serve(link,host="0.0.0.0",port=8097):','def serve(link,host="0.0.0.0",port=8097,browser_agent=None):')
rep('''        def do_GET(self):
            p=urllib.parse.urlsplit(self.path)''','''        def do_OPTIONS(self):
            if browser_agent and browser_agent.handle(self,"OPTIONS",urllib.parse.urlsplit(self.path).path):return
            self.send_error(404)
        def do_POST(self):
            if browser_agent and browser_agent.handle(self,"POST",urllib.parse.urlsplit(self.path).path):return
            self.send_error(404)
        def do_GET(self):
            p=urllib.parse.urlsplit(self.path)
            if browser_agent and browser_agent.handle(self,"GET",p.path):return''')
rep('''            q=urllib.parse.parse_qs(p.query)
            if q.get("error"):''','''            q=urllib.parse.parse_qs(p.query)
            state=q.get("state",[""])[0]
            if browser_agent and browser_agent.owns_callback(state):
                try:
                    if q.get("error"):raise LinkError("consent_denied")
                    browser_agent.complete(state,q.get("code",[""])[0])
                    return browser_agent.callback_page(self,True)
                except Exception:return browser_agent.callback_page(self,False)
            if q.get("error"):''')
p.write_text(s)
for n in ('bot.py','oauth_link.py','browser_agent.py'):
 p=stage/n;print(n,hashlib.sha256(p.read_bytes()).hexdigest())
