/* LUCH Home: settings presentation only. Authority remains in Core. */
window.createCoreSettingsPanel = function(root, request, connectInbox) {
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

  // A single directory entry. No provider-specific controls on the workspace.
  const hub=el("section","integrations-hub"), hubCopy=el("div"), hubTitle=el("h2"), hubHint=el("p","field-note"), openHub=el("button","button secondary");
  hubCopy.append(hubTitle,hubHint);hub.append(hubCopy,openHub);root.insertBefore(hub,heading);
  openHub.type="button";
  const dialog=el("dialog","integrations-dialog"), shell=el("div","integrations-shell"), header=el("header","integrations-header"), titleBox=el("div"), dialogTitle=el("h2"), dialogHint=el("p","field-note"), close=el("button","integration-close");
  dialogTitle.id="integration-directory-title";dialog.setAttribute("aria-labelledby",dialogTitle.id);
  titleBox.append(dialogTitle,dialogHint);header.append(titleBox,close);close.type="button";close.textContent="×";
  const controls=el("div","integration-controls"), tabs=el("div","integration-tabs"), all=el("button"), connected=el("button"), query=el("input"), category=el("select"), reloadDirectory=el("button","integration-refresh");
  for(const b of [all,connected,reloadDirectory])b.type="button";
  query.type="search";tabs.append(all,connected);controls.append(tabs,query,category,reloadDirectory);
  const status=el("p","integration-notice"), cards=el("div","integration-list"), footer=el("div","integration-pagination"), prev=el("button","button secondary"), pages=el("span","field-note"), next=el("button","button secondary"), detail=el("section","integration-detail");
  status.setAttribute("role","status");status.setAttribute("aria-live","polite");prev.type=next.type="button";
  const inboxLink=el("button","button secondary integration-core-connect");inboxLink.type="button";
  footer.append(prev,pages,next);shell.append(header,controls,status,inboxLink,cards,footer,detail);dialog.append(shell);root.append(dialog);
  const iw={
    ru:{title:"Интеграции",hint:"Подключайте сервисы и управляйте доступом в одном месте.",browse:"Открыть каталог",close:"Закрыть",all:"Все",connected:"Подключения",search:"Найти сервис",categories:"Все категории",category:"Категория",refresh:"Обновить",loading:"Загрузка интеграций…",error:"Каталог временно недоступен. Обновите список.",link:"Сначала войдите в свой аккаунт CORE.",empty:"Ничего не найдено.",emptyConnected:"Пока нет подтверждённых подключений.",ready:"Доступно для настройки",unconfigured:"Настройка не завершена",authorized:"Вход подтверждён · доступ ещё не активирован",active:"Доступ к чтению разрешён",partial:"Доступ разрешён частично",unavailable:"Статус недоступен",connect:"Подключить",reconnect:"Подключить заново",back:"Назад к каталогу",waiting:"Открываем страницу сервиса…",cancelled:"Подключение отменено.",failed:"Подключение не завершено.",social:"Социальные сети",marketplace:"Маркетплейсы",communication:"Коммуникации",productivity:"Работа и документы",business:"Бизнес",finance:"Финансы",previous:"Назад",next:"Далее",activeNote:"Подключение проверено для текущего аккаунта CORE. Это не подтверждение получения сообщений.",authorizedNote:"Сервис подтвердил вход. Доступ через CORE ещё не подтверждён.",partialNote:"Часть функций доступна. Полный доступ ещё не подтверждён.",readyNote:"Подключите свой аккаунт на сайте сервиса.",unconfiguredNote:"Настройка приложения LUCH у провайдера ещё не завершена.",unavailableNote:"Состояние подключения пока не подтверждено."},
    en:{title:"Integrations",hint:"Connect your services and manage access in one place.",browse:"Browse integrations",close:"Close",all:"All",connected:"Connections",search:"Find a service",categories:"All categories",category:"Category",refresh:"Refresh",loading:"Loading integrations…",error:"Directory is unavailable. Refresh to try again.",link:"Connect your CORE account first.",empty:"No matches.",emptyConnected:"No confirmed connections yet.",ready:"Available to configure",unconfigured:"Setup incomplete",authorized:"Signed in · access not yet active",active:"Read access authorized",partial:"Partial access",unavailable:"Status unavailable",connect:"Connect",reconnect:"Reconnect",back:"Back to directory",waiting:"Opening provider…",cancelled:"Connection cancelled.",failed:"Connection could not be completed.",social:"Social",marketplace:"Marketplaces",communication:"Communication",productivity:"Productivity",business:"Business",finance:"Finance",previous:"Previous",next:"Next",activeNote:"Access is authorized for this CORE account. No message read has been verified.",authorizedNote:"The provider confirmed sign-in. CORE access is not yet confirmed.",partialNote:"Some operations are authorized. Full access is not confirmed.",readyNote:"Connect your account on the provider website.",unconfiguredNote:"The LUCH provider application is not configured yet.",unavailableNote:"Connection status has not been verified."}
  };
  Object.assign(iw.ru,{expired:"Нужно подключить заново",expiredNote:"Доступ истёк. Подключение можно восстановить без изменения настроек приложений.",account:"Аккаунт",accounts:"Подключённые аккаунты",automatic:"Автоматическое продление",manual:"Продление при повторном входе",pending:"Результат продления не подтверждён",expires:"Действует до",addAccount:"Добавить аккаунт",disconnectAll:"Отключить во всех приложениях",disconnecting:"Новые операции отключены. Завершаются текущие.",disconnected:"Аккаунт отключён от LUCH.",disconnectFailed:"Не удалось подтвердить отключение. Обновите список.",accountHint:"Подключение общее для приложений LUCH."});
  Object.assign(iw.en,{expired:"Reconnect required",expiredNote:"Access has expired. Reconnect without changing application settings.",account:"Account",accounts:"Connected accounts",automatic:"Automatic renewal",manual:"Renew by signing in again",pending:"Renewal not confirmed",expires:"Expires",addAccount:"Add account",disconnectAll:"Disconnect from all apps",disconnecting:"New operations disabled. Finishing admitted work.",disconnected:"Account disconnected from LUCH.",disconnectFailed:"Disconnect was not confirmed. Refresh the directory.",accountHint:"This connection is shared across LUCH apps."});
  Object.assign(iw.ru,{
    core_tools:"Функции CORE",core_toolsNote:"Откройте настройки своего аккаунта LUCH. Уведомления уже подключённой школы можно посмотреть в Telegram командой /events.",core_toolsAction:"Показать функции GetCourse",schoolEvents:"Открыть Telegram для /events",
    home_signin:"Вход в Home",home_signinNote:"Вход подтверждает вашу личность в Home. Функции Gmail, Диска и Календаря можно проверить отдельно в настройках CORE.",home_signinAction:"Перейти ко входу через Google",workspaceTools:"Показать функции Google Workspace",
    telegram_bot:"LUCH Agent в Telegram",telegram_botNote:"В личном чате откройте /integrations для списка функций или /events для событий подключённых источников.",telegram_botAction:"Открыть LUCH Agent",
    inboxUnlinked:"Подключите аккаунт CORE, чтобы увидеть Instagram и Avito.",inboxUnavailable:"Сейчас не удалось получить статус Instagram и Avito."
  });
  Object.assign(iw.en,{
    core_tools:"CORE functions",core_toolsNote:"Open your own LUCH settings. For notifications from an enrolled school, use /events in Telegram.",core_toolsAction:"Show GetCourse functions",schoolEvents:"Open Telegram for /events",
    home_signin:"Home sign-in",home_signinNote:"Sign-in verifies your Home identity. Check CORE settings separately for Gmail, Drive and Calendar functions.",home_signinAction:"Continue to Google sign-in",workspaceTools:"Show Google Workspace functions",
    telegram_bot:"LUCH Agent on Telegram",telegram_botNote:"In your private chat, use /integrations for your tools or /events for events from linked sources.",telegram_botAction:"Open LUCH Agent",
    inboxUnlinked:"Connect your CORE account to see Instagram and Avito.",inboxUnavailable:"Instagram and Avito status is currently unavailable."
  });
  const surfaces={getcourse:"core_tools",google:"home_signin",telegram:"telegram_bot"};
  // Older Home releases serve the same controls before they serve a catalogue API.
  const homeEntries=[
    ["getcourse","GetCourse","business","Настройки функций GetCourse для вашего аккаунта LUCH.","GetCourse function settings for your LUCH account."],
    ["google","Google","productivity","Вход в LUCH Home через Google.","Sign in to LUCH Home with Google."],
    ["telegram","Telegram","communication","LUCH Agent, список ваших интеграций и входящие события в Telegram.","LUCH Agent, your integrations and incoming events in Telegram."]
  ].map(([id,name,category,ru,en])=>({id,name,category,description:{ru,en},surface:surfaces[id],status:"managed",can_connect:false}));
  function withHomeEntries(rows){
    const ids=new Set(rows.map(row=>row.id));
    return [...rows,...homeEntries.filter(row=>!ids.has(row.id))];
  }
  let directory=[], dirLoaded=false, dirBusy=false, dirError="", inboxNotice="", dirEpoch=0, tab="all", pageNo=0, selected=null, callbackNote="";
  const tr=k=>iw[lang][k]||k;
  const linked=x=>Boolean(x.connections?.length)||["active","authorized","partial","expired"].includes(x.status);
  const connectable=x=>typeof x.can_connect==="boolean"?x.can_connect:["ready","partial","expired"].includes(x.status);
  function validAccounts(x){
    if(x.connections===undefined)return true;
    return Array.isArray(x.connections)&&new Set(x.connections.map(c=>c.id)).size===x.connections.length
      && x.connections.every(c=>typeof c.id==="string"&&/^[A-Za-z0-9_-]{1,128}$/.test(c.id)
        &&typeof c.account==="string"&&["active","authorized","partial","expired"].includes(c.status)
        &&["automatic","manual","pending"].includes(c.renewal)&&Number.isSafeInteger(c.expires_at)&&c.expires_at>0);
  }
  function directoryValid(d) {
    if(d?.ok!==true||!Array.isArray(d.services)||d.services.some(x=>!x)||new Set(d.services.map(x=>x.id)).size!==d.services.length)return false;
    return d.services.every(x=>{
      if(typeof x.id!=="string"||!/^[a-z][a-z0-9_-]{0,63}$/.test(x.id)||typeof x.name!=="string"||typeof x.category!=="string"||typeof x.description?.ru!=="string"||typeof x.description?.en!=="string")return false;
      if(x.surface!==undefined)return Object.hasOwn(surfaces,x.id)&&surfaces[x.id]===x.surface&&x.status==="managed"&&x.can_connect===false&&!x.connections;
      return ["ready","unconfigured","authorized","active","partial","unavailable","expired"].includes(x.status)&&validAccounts(x)&&(x.can_connect===undefined||typeof x.can_connect==="boolean")&&typeof x.origin==="string"&&typeof x.path==="string";
    });
  }
  function filtered(){
    const q=query.value.trim().toLocaleLowerCase();
    return directory.filter(x=>(tab==="all"||linked(x))&&(!category.value||x.category===category.value)&&(!q||(x.name+" "+x.id+" "+x.description[lang]+" "+tr(x.category)).toLocaleLowerCase().includes(q)));
  }
  function button(label,fn,cls="button secondary"){const b=el("button",cls);b.type="button";b.textContent=label;b.addEventListener("click",fn);return b}
  function botLink(label,cls){
    const a=el("a",cls);a.href="https://t.me/LuchAgentBot";a.target="_blank";a.rel="noopener noreferrer";a.textContent=label;
    return a;
  }
  async function showToolSettings(term){
    dialog.close();filter=search.value=term;paint();
    if(!snapshot)await load();
    if(signed)(search.disabled?(linkAction.hidden?reload:linkAction):search).focus();
  }
  function appendSurfaceAction(row){
    const label=tr(row.surface+"Action"),actions=el("div","integration-account-actions");
    detail.append(actions);
    if(row.surface==="telegram_bot"){
      actions.append(botLink(label,"button primary"));
    }else if(row.surface==="home_signin"){
      const signIn=document.querySelector(".account-danger-zone [data-google-signin]");
      if(signIn)actions.append(button(label,()=>{dialog.close();signIn.click()},"button primary"));
      actions.append(button(tr("workspaceTools"),()=>showToolSettings("Google Workspace")));
    }else if(row.surface==="core_tools"){
      actions.append(button(label,()=>showToolSettings("getcourse"),"button primary"),botLink(tr("schoolEvents"),"button secondary"));
    }
  }
  function renderDirectory(){
    hubTitle.textContent=dialogTitle.textContent=tr("title");hubHint.textContent=dialogHint.textContent=tr("hint");
    openHub.textContent=tr("browse");openHub.disabled=!signed;close.setAttribute("aria-label",tr("close"));
    all.textContent=tr("all");connected.textContent=tr("connected")+(dirLoaded?" · "+directory.filter(x=>linked(x)).length:"");
    all.setAttribute("aria-pressed",String(tab==="all"));connected.setAttribute("aria-pressed",String(tab==="connected"));
    query.placeholder=tr("search");query.setAttribute("aria-label",tr("search"));category.setAttribute("aria-label",tr("category"));reloadDirectory.textContent=tr("refresh");reloadDirectory.disabled=dirBusy;
    const oldCategory=category.value, cats=[...new Set(directory.map(x=>x.category))].sort();
    category.replaceChildren(...["",...cats].map(c=>{const o=el("option");o.value=c;o.textContent=tr(c||"categories");return o}));
    category.value=cats.includes(oldCategory)?oldCategory:"";
    status.textContent=dirBusy?tr("loading"):dirError?tr(dirError):callbackNote?tr(callbackNote):inboxNotice&&!selected?tr(inboxNotice):"";
    inboxLink.textContent=t("connect");
    inboxLink.hidden=!signed||dirBusy||dirError!==""||!!selected||inboxNotice!=="inboxUnlinked"||typeof connectInbox!=="function";
    const current=directory.find(x=>x.id===selected);
    controls.hidden=cards.hidden=footer.hidden=!!current;
    detail.hidden=!current;detail.replaceChildren();cards.replaceChildren();
    if(current){
      const back=button(tr("back"),()=>{selected=null;renderDirectory();query.focus()},"integration-back");
      const h=el("h3"), desc=el("p"), state=el("p","integration-state"), info=el("p","field-note");
      const stateKey=current.surface||current.status;
      h.textContent=current.name;desc.textContent=current.description[lang];state.textContent=tr(stateKey);info.textContent=tr(stateKey+"Note");
      detail.append(back,h,desc,state,info);
      if(current.surface){appendSurfaceAction(current);return}
      const accounts=current.connections||[];
      if(accounts.length){
        const title=el("h4"), hint=el("p","field-note"), list=el("div","integration-accounts");
        title.textContent=tr("accounts");hint.textContent=tr("accountHint");detail.append(title,hint,list);
        for(const connection of accounts){
          const item=el("section","integration-account"), name=el("strong"), badge=el("span","integration-state"), timing=el("small","field-note"), actions=el("div","integration-account-actions");
          name.textContent=tr("account")+" "+connection.account;
          badge.textContent=tr(connection.status);
          const date=new Intl.DateTimeFormat(lang==="ru"?"ru-RU":"en-US",{dateStyle:"medium"}).format(new Date(connection.expires_at*1000));
          timing.textContent=tr(connection.renewal)+" · "+tr("expires")+" "+date;
          const off=button(tr("disconnectAll"),()=>disconnectService(current.id,connection.id),"button secondary integration-disconnect");
          off.disabled=dirBusy;actions.append(off);
          item.append(name,badge,timing,actions);list.append(item);
        }
      }
      if(connectable(current)){
        const key=accounts.length?(accounts.some(c=>c.status==="expired"||c.renewal==="pending")?"reconnect":"addAccount"):"connect";
        const action=button(tr(key),()=>connectService(current.id),"button primary");
        action.disabled=dirBusy;detail.append(action);
      }
      return;
    }
    const rows=filtered(), pageSize=12, total=Math.max(1,Math.ceil(rows.length/pageSize));pageNo=Math.min(pageNo,total-1);
    for(const x of rows.slice(pageNo*pageSize,(pageNo+1)*pageSize)){
      const row=el("button","integration-row"), icon=el("span","integration-icon"), words=el("span","integration-words"), name=el("strong"), desc=el("small"), state=el("span","integration-state"), chevron=el("span","integration-chevron");
      row.type="button";icon.textContent=x.name.slice(0,1).toUpperCase();icon.setAttribute("aria-hidden","true");name.textContent=x.name;desc.textContent=x.description[lang];state.textContent=tr(x.surface||x.status);chevron.textContent="›";chevron.setAttribute("aria-hidden","true");words.append(name,desc,state);row.append(icon,words,chevron);cards.append(row);
      row.addEventListener("click",()=>{selected=x.id;renderDirectory();detail.querySelector("button")?.focus()});
    }
    if(!rows.length&&dirLoaded&&!dirError){const note=el("p","field-note");note.textContent=tr(tab==="connected"&&!query.value?"emptyConnected":"empty");cards.append(note)}
    footer.hidden=total===1;prev.textContent=tr("previous");next.textContent=tr("next");pages.textContent=(pageNo+1)+" / "+total;prev.disabled=pageNo===0;next.disabled=pageNo>=total-1;
  }
  async function loadDirectory(){
    if(!signed||dirBusy)return;const run=++dirEpoch,key=sessionKey;
    dirBusy=true;dirError="";renderDirectory();
    try{
      const data=await request("integrations");
      if(run!==dirEpoch||key!==sessionKey||!signed)return;
      if(!directoryValid(data))throw Error("invalid_catalog");
      directory=withHomeEntries(data.services);dirLoaded=true;inboxNotice=({unavailable:"inboxUnavailable",unlinked:"inboxUnlinked"})[data.inbox_state]||"";
    }catch(e){
      if(run!==dirEpoch||key!==sessionKey||!signed)return;
      const unlinked=e?.message==="home_core_unlinked";
      if(unlinked||[404,502,503,504].includes(e?.status)){
        directory=withHomeEntries([]);dirLoaded=true;inboxNotice=unlinked?"inboxUnlinked":"inboxUnavailable";
      }else{directory=[];dirLoaded=false;dirError="error"}
    }
    finally{if(run===dirEpoch){if(!directory.some(x=>x.id===selected))selected=null;dirBusy=false;renderDirectory()}}
  }
  async function connectService(id){
    const row=directory.find(x=>x.id===id);
    if(!signed||dirBusy||!row||!connectable(row))return;
    const run=++dirEpoch,key=sessionKey;dirBusy=true;callbackNote="waiting";renderDirectory();
    try{
      const d=await request("inbox/"+id+"/start",{lang});
      if(run!==dirEpoch||key!==sessionKey||!signed)return;
      const u=new URL(d.authorize_url);
      if(u.protocol!=="https:"||u.origin!==row.origin||u.pathname!==row.path||u.username||u.password||u.hash)throw Error();
      location.assign(u.href);
    }catch(e){if(run===dirEpoch)callbackNote=e?.message==="home_core_unlinked"?"link":e?.message==="provider_enrollment_unconfigured"?"unconfigured":"failed"}
    finally{if(run===dirEpoch){dirBusy=false;renderDirectory()}}
  }
  async function disconnectService(serviceId,connectionId){
    const row=directory.find(x=>x.id===serviceId);
    if(!signed||dirBusy||!row?.connections?.some(c=>c.id===connectionId))return;
    const run=++dirEpoch,key=sessionKey;dirBusy=true;callbackNote="";renderDirectory();
    let refresh=false;
    try{
      const data=await request("integrations/disconnect",{connection_id:connectionId});
      if(run!==dirEpoch||key!==sessionKey||!signed)return;
      if(data?.ok!==true||!["disconnected","disconnecting"].includes(data.status))throw Error();
      callbackNote=data.status;refresh=true;
    }catch{if(run===dirEpoch){callbackNote="disconnectFailed";refresh=true}}
    finally{if(run===dirEpoch){dirBusy=false;renderDirectory();if(refresh)await loadDirectory()}}
  }
  function showDirectory(){if(!signed)return;if(!dialog.open)dialog.showModal();loadDirectory()}
  openHub.addEventListener("click",showDirectory);close.addEventListener("click",()=>dialog.close());
  inboxLink.addEventListener("click",async()=>{
    if(inboxLink.hidden||dirBusy||!signed)return;
    const run=++dirEpoch;dirBusy=true;renderDirectory();
    try{await connectInbox()}
    finally{if(run===dirEpoch){dirBusy=false;renderDirectory()}}
  });
  dialog.addEventListener("click",e=>{if(e.target===dialog)dialog.close()});
  all.addEventListener("click",()=>{tab="all";pageNo=0;renderDirectory()});
  connected.addEventListener("click",()=>{tab="connected";pageNo=0;renderDirectory()});
  query.addEventListener("input",()=>{pageNo=0;renderDirectory()});
  category.addEventListener("change",()=>{pageNo=0;renderDirectory()});
  reloadDirectory.addEventListener("click",loadDirectory);
  prev.addEventListener("click",()=>{pageNo--;renderDirectory()});next.addEventListener("click",()=>{pageNo++;renderDirectory()});
  function resetDirectory(){dirEpoch++;directory=[];dirLoaded=dirBusy=false;dirError=callbackNote=inboxNotice="";tab="all";pageNo=0;selected=null;query.value="";if(dialog.open)dialog.close()}
  async function inboxReturn(){
    const u=new URL(location.href),id=u.searchParams.get("inbox");
    if(signed&&u.searchParams.get("directory")==="integrations"&&["linked","not-connected"].includes(u.searchParams.get("core"))){
      u.searchParams.delete("directory");history.replaceState(null,"",u.pathname+u.search+u.hash);
      callbackNote=u.searchParams.get("core")==="not-connected"?"failed":"";
      showDirectory();return;
    }
    if(!signed||!id)return;u.searchParams.delete("inbox");history.replaceState(null,"",u.pathname+u.search+u.hash);
    // The catalog is authoritative after callback, not a local success flag.
    callbackNote=id==="invalid"?"failed":"";selected=id==="invalid"?null:id;showDirectory();
    if(id!=="invalid"&&/^[a-z][a-z0-9_-]{0,63}$/.test(id)){
      const key=sessionKey,run=dirEpoch;
      try{
        const r=await request("inbox/"+id+"/result");
        if(key===sessionKey&&run===dirEpoch&&["cancelled","failed","unconfigured"].includes(r.status)){callbackNote=r.status;renderDirectory()}
      }catch{}
    }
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
    const tools=snapshot.tools.filter(x=>(x.name+" "+x.title).toLowerCase().includes(q)||
      (q==="google workspace"&&/^(gmail_|google_(drive|docs|sheets|calendar)_|gdrive_|gdocs_|gsheets_|gcalendar_)/.test(x.name)));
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
      if(signed!==Boolean(auth)||sessionKey!==key){epoch++;signed=Boolean(auth);sessionKey=key;busy=false;snapshot=null;link=null;notice="";filter="";search.value="";resetDirectory()}
      renderDirectory();inboxReturn();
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
