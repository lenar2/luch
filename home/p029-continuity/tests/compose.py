"""Use the staging HTML and JS with a local-only Chromium route and synthetic identity."""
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
      window.sent=[];window.checked=0
      let available=false
      const request=async (path,q)=>{
        if(path==='core/tasks/submit'){
          sent.push(q);return {ok:true,scope:'demo',id:q.id}
        }
        if(path!=='core/tasks/history')throw Error('unexpected path')
        if(q.view==='task-availability'){checked++;available=checked>=2;return {scope:'demo'}}
        if(q.view==='workspace-task')return {scope:'demo',task:null}
        return {tasks:[],scope:'demo',available,task_gate:{connected:true,blocked:available?{}:{task_status:"unconfirmed"}}}
      }
      window.panel=createHomeRecoveryTasks(request,(en,ru)=>ru,()=>'demo',
        {selected:()=>null,update(){},openTask(){}})
      panel.sync({session_ready:true})
    }""")
    btn=tab.locator("#core-task-submit")
    field=tab.locator("#core-task-lines")
    assert field.is_editable() and btn.is_enabled()
    btn.click()
    assert tab.evaluate("checked")==1,"empty draft must allow discovery"
    field.fill("Одна проверка")
    btn.click()
    assert tab.evaluate("checked")==2 and field.input_value()=="Одна проверка"
    assert tab.evaluate("sent.length")==0 and btn.inner_text()=="Начать"
    btn.click()
    assert tab.evaluate("sent.length")==1
    assert tab.evaluate("sent[0].text")=="Одна проверка" and field.input_value()==""
    assert btn.is_disabled() and not errors
    print("Chromium: empty recheck, draft intact, explicit start, receipt, no automatic dispatch")
    browser.close()
