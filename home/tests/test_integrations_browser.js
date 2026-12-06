(async()=>{
  const results=[],assert=(ok,message)=>{if(!ok)throw Error(message);results.push(message)},wait=()=>new Promise(r=>setTimeout(r,25));
  const rows=Array.from({length:120},(_,i)=>({id:"service-"+i,name:i===0?"Instagram":i===1?"Авито":"Service "+i,category:i%2?"marketplace":"social",status:i===0?"active":i===1?"authorized":i===2?"unconfigured":"ready",origin:"https://example.test",path:"/oauth",description:{ru:"Тестовый сервис",en:"Test service"}}));
  rows[0].can_connect=true;rows[0].connections=[{id:"instagram-one",account:"123",status:"active",expires_at:1800000000,renewal:"automatic"},{id:"instagram-two",account:"456",status:"authorized",expires_at:1800000000,renewal:"manual"}];
  rows[1].connections=[{id:"avito-one",account:"789",status:"authorized",expires_at:1800000000,renewal:"pending"}];
  rows.splice(3,3);
  const calls=[];
  let failure=null, inboxState=null, coreClicks=0;
  const request=async(path,payload)=>{
    calls.push({path,payload});
    if(path==="integrations"){if(failure)throw failure;return {ok:true,services:inboxState==="unlinked"?[]:rows,inbox_state:inboxState}}
    if(path==="core-settings-link")return {stage:"LINKED",account:"fixture"};
    if(path==="core-settings")return {ok:true,revision:1,total:3,tools:[
      {name:"getcourse_status",title:"GetCourse status",enabled:true},
      {name:"gmail_list",title:"List mailbox",enabled:true},
      {name:"unrelated",title:"Unrelated",enabled:true}
    ]};
    if(path==="integrations/disconnect"){for(const row of rows)if(row.connections)row.connections=row.connections.filter(c=>c.id!==payload.connection_id);return {ok:true,status:"disconnected",pending:0}}
    if(path.endsWith("/start"))return {ok:true,authorize_url:"https://unrelated.invalid/oauth"};
    if(path.endsWith("/result"))return {ok:true,status:"cancelled"};
    throw Error("unexpected "+path);
  };
  try{
    const panel=createCoreSettingsPanel(document.querySelector("#panel"),request,()=>{coreClicks++});panel.sync(true,"ru","test-session");
    const q=s=>document.querySelector(s),all=s=>[...document.querySelectorAll(s)],click=s=>q(s).click();
    assert(all(".integrations-hub button").length===1,"one workspace entry");
    assert(all(".integration-row").length===0,"no expanded list before opening");
    click(".integrations-hub button");await wait();
    assert(q("dialog").open,"dialog opens");
    assert(all(".integration-row").length===12,"120-service directory paginated to 12");
    assert(calls.filter(c=>c.path==="integrations").length===1,"one catalog request");
    assert(q("dialog").scrollWidth<=q("dialog").clientWidth+1,"no dialog horizontal overflow");
    assert(document.documentElement.scrollWidth<=innerWidth+1,"no page horizontal overflow");
    click(".integration-pagination button:last-child");
    assert(q(".integration-pagination span").textContent==="2 / 10","pagination reaches page two");
    const input=q(".integration-controls input");input.value="Service 119";input.dispatchEvent(new Event("input"));
    assert(all(".integration-row").length===1&&q(".integration-row strong").textContent==="Service 119","search across all pages");
    click(".integration-row");assert(!q(".integration-detail").hidden,"one service details");
    assert(q(".integration-detail .primary").textContent==="Подключить","one contextual connect action");
    click(".integration-detail .primary");await wait();
    assert(calls.some(c=>c.path==="inbox/service-119/start"),"generic provider dispatch");
    assert(q(".integration-notice").textContent==="Подключение не завершено.","foreign URL rejected");
    click(".integration-back");input.value="";input.dispatchEvent(new Event("input"));
    click(".integration-tabs button:last-child");
    assert(all(".integration-row").length===2,"connections filter");
    click(".integration-row:first-child");
    assert(q(".integration-detail .primary").textContent==="Добавить аккаунт","active connection offers another account, not forced login");
    assert(all(".integration-account").length===2,"two accounts shown in one provider detail");
    assert(q(".integration-account small").textContent.includes("Автоматическое продление"),"renewal state shown");
    click(".integration-account .integration-disconnect");await wait();await wait();
    assert(calls.some(c=>c.path==="integrations/disconnect"&&c.payload.connection_id==="instagram-one"),"exact selected account disconnected");
    assert(all(".integration-account").length===1&&q(".integration-account strong").textContent.includes("456"),"other account retained");
    assert(q(".integration-detail .integration-state").textContent==="Доступ к чтению разрешён","active truthful access state");
    click(".integration-back");click(".integration-row:last-child");
    assert(q(".integration-detail .integration-state").textContent.includes("ещё не активирован"),"authorization is not active access");
    panel.sync(false,"ru","none");assert(!q("dialog").open,"logout closes and clears directory");
    panel.sync(true,"en","new-session");click(".integrations-hub button");await wait();
    assert(q(".integrations-header h2").textContent==="Integrations","English locale");
    const findService=name=>{input.value=name;input.dispatchEvent(new Event("input"));click(".integration-row")};
    findService("Telegram");
    const bot=q(".integration-detail a");
    assert(bot.href==="https://t.me/LuchAgentBot"&&q(".integration-detail .field-note").textContent.includes("/events"),"official bot and supported command");
    click(".integration-back");findService("GetCourse");
    assert(q(".integration-detail a").href===bot.href&&q(".integration-detail .field-note").textContent.includes("/events"),"enrolled school users routed to bot events");
    click(".integration-detail .primary");await wait();
    assert(!q("dialog").open&&q("#core-tool-search").value==="getcourse","GetCourse opens filtered function settings");
    assert(all(".core-settings-row").length===1&&q(".core-settings-row code").textContent==="getcourse_status","only own matching settings shown");
    const zone=document.createElement("div"),login=document.createElement("button");
    zone.className="account-danger-zone";login.setAttribute("data-google-signin","");zone.append(login);document.body.append(zone);
    let googleClicks=0;login.onclick=()=>googleClicks++;
    click(".integrations-hub button");await wait();
    click(".integration-back");findService("Google");click(".integration-detail .secondary");await wait();
    assert(all(".core-settings-row").length===1&&q(".core-settings-row code").textContent==="gmail_list","Workspace discovery selects only matching current-account settings");
    click(".integrations-hub button");await wait();click(".integration-detail .primary");
    assert(googleClicks===1&&!q("dialog").open,"Google reuses Home account sign-in");
    assert(!calls.some(c=>/inbox\/(telegram|getcourse|google)\//.test(c.path)),"external integrations never use Inbox OAuth");
    for(const status of [404,502,403,401]){
      failure=Object.assign(Error(status===403?"home_core_unlinked":"not available"),{status});
      panel.sync(false,"en","none");panel.sync(true,"en","fallback-"+status);click(".integrations-hub button");await wait();
      if(status===401){assert(!all(".integration-row").length,"expired Home session clears catalogue");continue}
      assert(all(".integration-row strong").map(el=>el.textContent).join(",")==="GetCourse,Google,Telegram","existing entries available after "+status);
      assert(q(".integration-notice").textContent.includes("Instagram"),"Inbox-specific status visible after "+status);
      click(".integration-tabs button:last-child");
      assert(all(".integration-row").length===0,"external entries are not confirmed connections after "+status);
    }
    failure=null;inboxState="unlinked";panel.sync(false,"en","none");panel.sync(true,"en","return-session");
    click(".integrations-hub button");await wait();
    assert(!q(".integration-core-connect").hidden&&coreClicks===0,"unlinked session offers one explicit Core link action");
    click(".integration-core-connect");await wait();assert(coreClicks===1,"click starts existing Core link");
    click(".integration-close");inboxState="available";
    const before=calls.filter(x=>x.path==="integrations").length;
    history.replaceState(null,"","?core=linked&directory=integrations&lang=en#permissions");
    panel.sync(true,"en","return-session");await wait();panel.sync(true,"en","return-session");await wait();
    assert(q("dialog").open&&q(".integration-core-connect").hidden,"callback reopens directory and reflects verified server state");
    assert(calls.filter(x=>x.path==="integrations").length===before+1&&coreClicks===1,"callback rereads catalog once without starting another authorization");
    document.querySelector("#result").textContent=JSON.stringify({ok:true,checks:results,width:innerWidth,dialogWidth:q("dialog").getBoundingClientRect().width});
  }catch(e){document.querySelector("#result").textContent=JSON.stringify({ok:false,error:String(e),checks:results,width:innerWidth})}
  parent.postMessage(document.querySelector("#result").textContent,"*");
})();
