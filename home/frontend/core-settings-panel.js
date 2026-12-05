/* LUCH Home: settings presentation only. Authority remains in Core. */
window.createCoreSettingsPanel = function(root, request) {
  "use strict";
  const ru={title:"Функции LUCH",intro:"Выберите, какие функции может вызывать ваш ИИ. Включение не предоставляет новых прав и не гарантирует доступность сервиса.",load:"Загрузить настройки CORE",search:"Поиск по названию функции",connected:"Настройки аккаунта CORE",loading:"Загрузка…",saving:"Сохранение…",saved:"Сохранено в CORE",conflict:"Настройки изменились в другом сеансе. Загружено новое состояние; повторите нужное действие.",unknown:"Результат сохранения неизвестен. Обновите настройки перед повтором.",unavailable:"Настройки CORE недоступны. Подключение подтверждённого аккаунта требуется.",invalid:"CORE вернул неполный или неверный список. Изменения недоступны.",off:"Отключено",on:"Включено · доступность не проверена",refresh:"Обновить",count:"включено",empty:"Нет совпадений"};
  const en={title:"LUCH functions",intro:"Choose which functions your AI can invoke. Enabling a function does not grant new permissions or guarantee provider availability.",load:"Load CORE settings",search:"Find a function",connected:"CORE account settings",loading:"Loading…",saving:"Saving…",saved:"Saved in CORE",conflict:"Settings changed in another session. The latest state is loaded; repeat the intended change.",unknown:"Save outcome unknown. Refresh before trying again.",unavailable:"CORE settings unavailable. A verified account connection is required.",invalid:"CORE returned an incomplete or invalid list. Changes are unavailable.",off:"Disabled",on:"Enabled · availability unverified",refresh:"Refresh",count:"enabled",empty:"No matches"};
  Object.assign(ru,{connect:"Подключить аккаунт CORE",confirm:"Подтвердить аккаунт",disconnect:"Отключить аккаунт CORE",account:"Аккаунт CORE",linkError:"Не удалось подключить аккаунт. Повторите вход."});
  Object.assign(en,{connect:"Connect CORE account",confirm:"Confirm account",disconnect:"Disconnect CORE account",account:"CORE account",linkError:"Account connection failed. Sign in again."});
  let lang="en", signed=false, epoch=0, snapshot=null, busy=false, notice="", filter="", sessionKey=null, link=null;
  const t=k=>(lang==="ru"?ru:en)[k];
  const el=(tag,cls)=>{let n=document.createElement(tag);if(cls)n.className=cls;return n};
  const heading=el("h2"), intro=el("p","field-note"), bar=el("div","core-settings-bar"), search=el("input"), reload=el("button","button secondary"), feedback=el("p","form-feedback"), count=el("p","field-note"), list=el("div","core-settings-list");
  search.type="search";search.id="core-tool-search";reload.type="button";feedback.setAttribute("role","status");feedback.setAttribute("aria-live","polite");list.setAttribute("role","group");
  const linkBar=el("div","core-settings-bar"), linkInfo=el("p","field-note"), linkAction=el("button","button secondary"), unlink=el("button","button secondary");
  linkAction.type=unlink.type="button";linkBar.append(linkInfo,linkAction,unlink);
  root.append(heading,intro,linkBar,bar,feedback,count,list);bar.append(search,reload);
  const inbox=el("section"), inboxTitle=el("h2"), inboxHelp=el("p","field-note"),
        inboxBar=el("div","permission-buttons"), inboxFeedback=el("p","form-feedback");
  const providers={instagram:{name:"Instagram",origin:"https://www.instagram.com",path:"/oauth/authorize"},
                   avito:{name:"Avito",origin:"https://avito.ru",path:"/oauth"}};
  let inboxBusy=false, inboxMessage="", inboxProvider="";
  inboxFeedback.setAttribute("role","status");
  inbox.append(inboxTitle,inboxHelp,inboxBar,inboxFeedback);
  root.insertBefore(inbox,heading);
  const labels={
    ru:{title:"Входящие",help:"Выберите аккаунт для подключения к LUCH.",connect:"Подключить",
        connected:"Аккаунт подключён.",cancelled:"Подключение отменено.",failed:"Подключение не завершено. Попробуйте ещё раз.",
        link:"В разделе «Ваш аккаунт LUCH» нажмите «Подключить CORE».",unconfigured:"Подключение пока не настроено в LUCH.",waiting:"Открываем страницу разрешений…"},
    en:{title:"Inbox",help:"Choose an account to connect to LUCH.",connect:"Connect",
        connected:"Account connected.",cancelled:"Connection cancelled.",failed:"Connection could not be completed. Try again.",
        link:"Under “Your LUCH account”, select “Connect Core”.",unconfigured:"This connection has not been set up in LUCH yet.",waiting:"Opening the permissions page…"}
  };
  function paintInbox(){
    const words=labels[lang];
    inboxTitle.textContent=words.title;inboxHelp.textContent=words.help;
    for(const [id,p] of Object.entries(providers)){
      p.button.textContent=words.connect+" "+(id==="avito"&&lang==="ru"?"Авито":p.name);
      p.button.disabled=!signed||inboxBusy;
    }
    inboxFeedback.textContent=(inboxProvider?(inboxProvider==="avito"&&lang==="ru"?"Авито":providers[inboxProvider].name)+" · ":"")+(words[inboxMessage]||"");
  }
  for(const [id,p] of Object.entries(providers)){
    p.button=el("button","button secondary");p.button.type="button";inboxBar.append(p.button);
    p.button.addEventListener("click",async()=>{
      if(!signed||inboxBusy)return;
      const key=sessionKey;inboxBusy=true;inboxMessage="waiting";inboxProvider=id;paintInbox();
      try{
        const d=await request("inbox/"+id+"/start",{lang});
        if(!signed||key!==sessionKey)return;
        const url=new URL(d.authorize_url);
        if(url.origin!==p.origin||url.pathname!==p.path||url.username||url.password)throw Error();
        location.assign(url.href);
      }catch(e){if(signed&&key===sessionKey)inboxMessage=e?.message==="home_core_unlinked"?"link":e?.message==="provider_enrollment_unconfigured"?"unconfigured":"failed"}
      finally{if(signed&&key===sessionKey){inboxBusy=false;paintInbox()}}
    });
  }
  async function inboxReturn(){
    const page=new URL(location.href), id=page.searchParams.get("inbox");
    if(!signed||!id)return;
    page.searchParams.delete("inbox");history.replaceState(null,"",page.pathname+page.search+page.hash);
    if(!Object.hasOwn(providers,id)){inboxMessage="failed";paintInbox();return}
    const key=sessionKey;inboxProvider=id;
    try{
      const d=await request("inbox/"+id+"/result");
      if(key===sessionKey)inboxMessage=["connected","cancelled","unconfigured"].includes(d.status)?d.status:"failed";
    }catch{if(key===sessionKey)inboxMessage="failed"}
    if(key===sessionKey)paintInbox();
  }
  const valid=d=> d&&d.ok===true&&Number.isSafeInteger(d.revision)&&d.revision>=0&&Number.isSafeInteger(d.total)&&d.total>0&&Array.isArray(d.tools)&&d.tools.length===d.total&&new Set(d.tools.map(x=>x.name)).size===d.total&&d.tools.every(x=>typeof x.name==="string"&&/^[a-z][a-z0-9_]*$/.test(x.name)&&typeof x.title==="string"&&typeof x.enabled==="boolean");
  function paint() {
    heading.textContent=t("title");intro.textContent=t("intro");search.placeholder=t("search");search.setAttribute("aria-label",t("search"));list.setAttribute("aria-label",t("title"));reload.textContent=t(snapshot?"refresh":"load");
    linkInfo.textContent=link?.account?t("account")+": "+link.account:"";
    linkAction.textContent=t(link?.stage==="AUTHORIZED"?"confirm":"connect");
    linkAction.hidden=link?.stage==="LINKED";linkAction.disabled=busy||!signed;
    unlink.textContent=t("disconnect");unlink.hidden=!["AUTHORIZED","LINKED"].includes(link?.stage);unlink.disabled=busy;
    root.hidden=!signed;search.disabled=!snapshot||busy;reload.disabled=busy||!signed;feedback.textContent=notice?t(notice):"";list.replaceChildren();count.textContent="";
    if(!snapshot)return;
    count.textContent=snapshot.tools.filter(x=>x.enabled).length+" / "+snapshot.total+" "+t("count");
    const q=filter.toLowerCase().trim();
    const tools=snapshot.tools.filter(x=>(x.name+" "+x.title).toLowerCase().includes(q));
    for(const x of tools){
      const row=el("label","core-settings-row"), words=el("span","core-settings-words"), title=el("strong"), id=el("code"), state=el("small"), box=el("input");
      title.textContent=x.title;id.textContent=x.name;state.textContent=t(x.enabled?"on":"off");box.type="checkbox";box.setAttribute("role","switch");box.setAttribute("aria-label",x.name);box.checked=x.enabled;box.disabled=busy;box.dataset.tool=x.name;
      words.append(title,id,state);row.append(words,box);list.append(row);
      box.addEventListener("change",()=>{const wanted=box.checked;box.checked=x.enabled;save(x.name,wanted)});
    }
    if(!tools.length){let p=el("p","field-note");p.textContent=t("empty");list.append(p)}
  }
  async function load(reason="") {
    if(!signed||busy)return;
    const run=++epoch;busy=true;notice="loading";snapshot=null;paint();
    try{const b=await request("core-settings-link");if(run!==epoch||!signed)return;
      link=b;if(b.stage!=="LINKED"){notice="";return}
      const d=await request("core-settings");if(run!==epoch||!signed)return;
      if(!valid(d)){notice="invalid";return}snapshot=d;notice=reason||"connected";
    }catch{if(run===epoch){notice="unavailable";snapshot=null}}
    finally{if(run===epoch){busy=false;paint();root.dispatchEvent(new Event("luch-connection-change"))}}
  }
  async function save(name,wanted) {
    if(!signed||busy||!snapshot)return;
    const run=++epoch, prior=snapshot.revision;
    busy=true;notice="saving";paint();
    try{
      const d=await request("core-settings",{revision:prior,enabled:{[name]:wanted}});
      if(run!==epoch||!signed)return;
      if(!valid(d)||d.revision!==prior+1||d.tools.find(x=>x.name===name)?.enabled!==wanted){snapshot=null;notice="unknown";return}
      snapshot=d;notice="saved";
    }catch(e){
      if(run!==epoch||!signed)return;
      snapshot=null;busy=false;
      if(e?.status===409){await load("conflict");return}
      notice="unknown";
    }finally{if(run===epoch){busy=false;paint()}}
  }
  linkAction.addEventListener("click",async()=>{
    if(!signed||busy)return;
    const run=++epoch;busy=true;notice="loading";paint();
    try{
      if(link?.stage==="AUTHORIZED"){
        await request("core-settings-confirm",{subject:link.subject});
        if(run!==epoch||!signed)return;busy=false;await load();return;
      }
      const d=await request("core-settings-connect",{});if(run!==epoch||!signed)return;
      const url=new URL(d.authorize_url);
      if(url.origin!=="https://axeudbiyabdqtdvjjhns.supabase.co"||url.pathname!=="/auth/v1/oauth/authorize")throw Error("unexpected issuer");
      location.assign(url.href);
    }catch{if(run===epoch)notice="linkError"}
    finally{if(run===epoch){busy=false;paint()}}
  });
  unlink.addEventListener("click",async()=>{
    if(!signed||busy)return;const run=++epoch;busy=true;paint();
    try{await request("core-settings-disconnect",{});if(run!==epoch||!signed)return;link=null;snapshot=null;notice="";busy=false;await load()}
    catch{if(run===epoch)notice="unknown"}
    finally{if(run===epoch){busy=false;paint()}}
  });
  search.addEventListener("input",()=>{filter=search.value;paint()});
  reload.addEventListener("click",()=>load());
  return {
    sync(auth,language,key) {
      lang=language==="ru"?"ru":"en";
      if(signed!==Boolean(auth)||sessionKey!==key){epoch++;signed=Boolean(auth);sessionKey=key;busy=false;snapshot=null;link=null;notice="";filter="";search.value="";inboxBusy=false;inboxMessage="";inboxProvider=""}
      paintInbox();inboxReturn();
      paint();
    },
    async continueConnection(action,account){
      if(!signed||busy)return false;
      const key=sessionKey;
      await load();
      if(!signed||busy||key!==sessionKey||!link)return false;
      if(action==="confirm"&&link.stage==="AUTHORIZED"&&link.account===account){linkAction.click();return true;}
      if(action==="connect"&&!["AUTHORIZED","LINKED"].includes(link.stage)){linkAction.click();return true;}
      return false;
    },
    connectionState(){return {loaded:Boolean(snapshot),unavailable:notice==="unavailable"||notice==="invalid"}},
    enter(){if(signed&&!busy&&!snapshot&&!notice)load()}
  };
};
