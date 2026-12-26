"""In an isolated page, exercise the installed Home form and client code after the patch."""
from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

root = Path(sys.argv[1]) / 'frontend'
html = (root / "index.html").read_text()
section = html[html.index('<section id="core-task-panel"'):].split('</section>',1)[0]+'</section>'
section += '<div id="core-task-list"></div><div id="workspace-task-action"></div>'
with sync_playwright() as pw:
    browser = pw.chromium.launch(**({'executable_path':sys.argv[2]} if len(sys.argv)>2 else {}))
    ctx=browser.new_context(viewport={"width":390,"height":844},service_workers="block")
    ctx.route('**/*',lambda route:route.fulfill(body=section,content_type='text/html; charset=utf-8')
              if route.request.url=='https://fixture.invalid/' else route.abort())
    tab=ctx.new_page()
    errors=[]
    tab.on("pageerror",lambda e: errors.append(str(e)))
    tab.goto("https://fixture.invalid/")
    tab.add_script_tag(path=str(root/"recovery-tasks.js"))
    tab.evaluate("""() => {
      window.sent=[];window.reads=0;window.ready=false;
      const request=async (path,q)=>{
        if(path==='core/tasks/submit'){
          sent.push(q);return {ok:true,scope:'demo',id:q.id}
        }
        if(path!=='core/tasks/history')throw Error('unexpected path')
        if(q.view==='workspace-task')return {scope:'demo',task:null}
        reads++;
        return {tasks:[],scope:'demo',available:ready,task_gate:{connected:ready,blocked:{}}}
      }
      window.panel=createHomeRecoveryTasks(request,(en,ru)=>ru,()=>'demo',
        {selected:()=>null,update(){},openTask(){}})
      panel.sync({goal_workspace_ready:true,session_ready:false})
    }""")
    btn=tab.locator("#core-task-submit")
    field=tab.locator("#core-task-lines")
    assert field.is_editable() and btn.is_disabled()
    field.fill("Одна проверка")
    tab.evaluate("ready=true;panel.sync({goal_workspace_ready:true,session_ready:true})")
    assert btn.is_enabled(), "read-only to connected with unchanged identity left the button disabled"
    assert tab.evaluate("sent.length===0&&reads===2") and field.input_value()=="Одна проверка"
    tab.evaluate("panel.sync({session_ready:true})")
    assert tab.evaluate("sent.length===0&&reads===2"), "unchanged rendering unexpectedly made a request"
    btn.click()
    assert tab.evaluate("sent.length===1&&sent[0].text==='Одна проверка'") and field.input_value()==""
    assert btn.is_disabled() and not errors
    print("Chromium: same identity, preserved draft, rechecked once, explicit send only once")
    browser.close()
