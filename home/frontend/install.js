"use strict";
const $=name=>document.getElementById(name), qs=new URLSearchParams(location.search);
const ru=qs.get("lang")==="ru";
const t=(en,rr)=>ru?rr:en;
document.documentElement.lang=ru?"ru":"en";
$("title").textContent=t("Private app pilot","Частное приложение");
$("signin").textContent=t("Open Home to sign in","Войти в Home");
$("signin").href="/home/?lang="+(ru?"ru":"en");
$("reload").textContent=t("Check account again","Проверить вход снова");
$("code").textContent=t("Generate my recipient code","Получить мой код");
$("install").textContent=t("Install app (no permissions granted)","Установить приложение без выдачи доступа");
$("list-title").textContent=t("My private apps","Мои частные приложения");
$("list-retry").textContent=t("Refresh app list","Обновить список приложений");
$("setup-title").textContent=t("Check the downloaded setup","Проверьте скачанные настройки");
$("setup-instructions").textContent=t("Save these tools next to the setup file. From that folder run this command with Python 3.",
    "Скачайте оба файла в папку с настройками. В этой папке выполните команду с Python 3.");
$("setup-checker").textContent=t("Setup checker","Скрипт проверки");
$("setup-meaning").textContent=t("LOCAL_INPUTS_VALID checks the downloaded files only. It does not sign in, grant access, or run the app.",
    "LOCAL_INPUTS_VALID подтверждает только скачанные файлы. Проверка не выполняет вход, не выдаёт доступ и не запускает приложение.");
let invite=null, reviewedInvite=null, replacementId=null, csrf="", busy=false;
let view=0, listRequest=0;
const isCurrent=id=>id===view;
const inviteToken=/^[A-Za-z0-9_-]{43}$/;
const inviteMaxAge=60*60*1000;
function saveInviteState(pending){
    const state={...history.state};
    if(pending)state.luchPrivateInvite=pending;
    else delete state.luchPrivateInvite;
    history.replaceState(state,"",location.pathname+location.search);
}
function captureLink(){
    if(location.hash){
        const incoming=new URLSearchParams(location.hash.slice(1)).get("invite");
        invite=inviteToken.test(incoming||"")?incoming:null;
        // Current tab/history entry only. Never transfer to the sign-in tab,
        // URL query, storage shared by tabs, or the document's referrer.
        saveInviteState(invite?{token:invite,until:Date.now()+inviteMaxAge}:null);
        return;
    }
    const pending=history.state?.luchPrivateInvite;
    invite=pending&&inviteToken.test(pending.token||"")&&pending.until>Date.now()?pending.token:null;
    if(pending&&!invite)saveInviteState(null);
}
captureLink();
const tell=(en,rr)=>{$("message").textContent=t(en,rr);};
async function api(path,body,signal){
    const headers=body===undefined?{}:{"Content-Type":"application/json","X-LUCH-CSRF":csrf};
    const r=await fetch("/home/api/"+path,{credentials:"same-origin",cache:"no-store",
        method:body===undefined?"GET":"POST",headers,body:body===undefined?undefined:JSON.stringify(body),signal});
    const x=await r.json();
    if(!r.ok||!x.ok)throw Object.assign(Error(x.error||"request_failed"),{status:r.status});
    return x;
}
async function run(button,fn){
    if(busy)return;
    busy=true;button.disabled=true;
    const id=view;
    try{await fn(id);}catch(e){if(isCurrent(id))tell("The request was not confirmed. Check the app list or try reopening the invitation.","Запрос не подтверждён. Проверьте список приложений или откройте приглашение снова.");}
    finally{busy=false;button.disabled=false;}
}
function listUnavailable(unavailable){
    $("list-status").hidden=!unavailable;
    $("list-retry").hidden=!unavailable;
    $("list-status").textContent=unavailable
        ?t("The app list could not load. Refresh the list without installing again.",
           "Список приложений не загрузился. Обновите список без повторной установки.")
        :"";
}
async function list(id,{hideSetup=true,clearActions=false}={}){
    const sequence=++listRequest;
    const container=$("apps");
    if(clearActions){
        container.replaceChildren();
        $("setup-steps").hidden=true;
        listUnavailable(false);
    }
    container.setAttribute("aria-busy","true");
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),8000);
    let x;
    try{
        x=await api("studio/private/installs",undefined,controller.signal);
        if(!Array.isArray(x.installs)||x.installs.some(row=>!row||typeof row!=="object"))throw Error("bad_app_list");
    }catch(e){
        if(!isCurrent(id)||sequence!==listRequest)return;
        // A failed read does not undo a confirmed install or version switch.
        // Do not display stale account actions while the list is unavailable.
        $("apps").replaceChildren();
        $("setup-steps").hidden=true;
        listUnavailable(true);
        return;
    }finally{
        clearTimeout(timeout);
        if(isCurrent(id)&&sequence===listRequest)container.removeAttribute("aria-busy");
    }
    if(!isCurrent(id)||sequence!==listRequest)return;
    listUnavailable(false);
    if(hideSetup)$("setup-steps").hidden=true;
    $("apps").replaceChildren();
    for(const a of x.installs.filter(y=>y.removed===null||y.issuer_permission_url||y.last_test_result)){
        const li=document.createElement("li"), remove=document.createElement("button"), prepare=document.createElement("button");
        const active=a.removed===null;
        li.textContent=a.name+" · "+(a.draft_revision||"").slice(0,8)+" · "+
            (active?t("Installed","Установлено"):t("Previous installation","Предыдущая установка"))+" ";
        remove.textContent=t("Remove from list","Удалить из списка");
        remove.addEventListener("click",()=>run(remove,async id=>{
            await api("studio/private/remove",{id:a.id});
            if(!isCurrent(id)){refreshCurrentList();return;}
            tell("Removed from the app list. OAuth permissions are separate.","Удалено из списка приложений. Разрешения OAuth управляются отдельно.");
            void list(id,{clearActions:true});}));
        prepare.textContent=t("Download consent setup","Скачать настройки согласия");
        prepare.addEventListener("click",()=>run(prepare,async id=>{
            const x=await api("studio/private/handoff",{id:a.id});
            if(!isCurrent(id))return;
            const data=new Blob([JSON.stringify(x,null,2)],{type:"application/json"}), url=URL.createObjectURL(data);
            const link=document.createElement("a");link.href=url;link.download="luch-install-handoff.json";
            link.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
            $("setup-steps").hidden=false;
            tell("Setup saved. Core access still requires your separate consent.","Настройки сохранены. Для доступа к Core нужно отдельное согласие.");
        }));
        if(a.last_test_result?.mode==="authoritative_native"){
            const result=document.createElement("p");
            result.textContent=t("Saved result: authorized file read, "+a.last_test_result.bytes+" bytes.",
                "Сохранённый результат: прочитан разрешённый файл, "+a.last_test_result.bytes+" байт.");
            li.append(result);
        }
        if(active){
            const access=document.createElement("p");
            access.textContent=a.last_test_result?.mode==="authoritative_native"
                ?t("This is an earlier run. Current access is checked when the app runs again.",
                   "Это предыдущий запуск. При новом запуске доступ проверяется заново.")
                :t("Installation does not give the app access. Use the setup below to authorize it separately.",
                   "Установка не даёт приложению доступа. Используйте настройки ниже, чтобы разрешить доступ отдельно.");
            li.append(access);
        }
        if(a.last_test_result?.mode==="isolated_reference"){
            const result=document.createElement("p");
            result.textContent=t("Test result: authorized file read, "+a.last_test_result.bytes+" bytes. This is not a live permission.",
                "Результат на стенде: прочитан разрешённый файл, "+a.last_test_result.bytes+" байт. Это не рабочее разрешение.");
            li.append(result);
            const view=a.last_test_result.release_notes;
            if(view){
                const summary=document.createElement("p");
                const count=/^([0-9]{1,5}) releases$/.exec(view.summary)?.[1];
                summary.textContent="v"+view.app_version+" · "+t(view.summary,"Выпусков: "+count)+
                    (view.latest_release?" · "+t("Latest: ","Последний: ")+view.latest_release:"");
                li.append(summary);
            }
        }
        if(active)li.append(prepare,remove);
        if(/^https:\/\/api\.lenarsalimov\.ru\/browser-bridge-v1\/oauth\/consent\?manage_client=[a-f0-9-]{36}$/.test(a.issuer_permission_url||"")){
            const manage=document.createElement("a");
            manage.href=a.issuer_permission_url;
            manage.rel="noreferrer";
            manage.textContent=t("Manage sign-in authorization","Управление авторизацией входа");
            li.append(manage);
        }
        $("apps").append(li);
    }
}
// An earlier write can complete after the buyer opened a different invitation.
// Refresh only the list; never replay the write or replace the active invitation.
function refreshCurrentList(){
    if(csrf)list(view,{hideSetup:false}).catch(()=>{});
}
async function load(recovering=false){
    const id=++view;
    csrf="";
    $("signin").hidden=true;$("reload").hidden=true;$("account-note").hidden=true;
    $("signin").textContent=t("Open Home to sign in","Войти в Home");
    $("reload").textContent=t("Check account again","Проверить вход снова");
    $("apps").replaceChildren();
    $("apps").removeAttribute("aria-busy");
    listUnavailable(false);
    reviewedInvite=null;replacementId=null;$("preview").hidden=true;$("choices").hidden=true;$("setup-steps").hidden=true;$("code-result").value="";$("code-result").hidden=true;
    const s=await api("state");
    if(!isCurrent(id))return;
    csrf=s.authenticated?s.csrf:"";
    $("signin").hidden=!!csrf;$("reload").hidden=!!csrf;$("choices").hidden=!csrf;
    if(!csrf){tell("Sign in in the new tab, then return here.","Войдите в новой вкладке, затем вернитесь сюда.");return;}
    // Invite review and private-list reads are independent. In particular,
    // a slow list cannot delay reconciliation of an already accepted invite.
    void list(id);
    if(!invite){tell("Get a code to share with your developer. No resource access is granted.","Получите код для разработчика. Он не даёт доступ к ресурсам.");return;}
    try{
        const current=invite;
        const result=await api("studio/private/preview",{invite:current});
        if(!isCurrent(id)||invite!==current)return;
        if(result.installation_confirmed===true){
            invite=null;saveInviteState(null);
            if(result.version_switched)tell("Version switch confirmed. OAuth permissions did not change.",
                "Смена версии подтверждена. Разрешения OAuth не изменились.");
            else tell("Installation confirmed. No OAuth permissions were granted.",
                "Установка подтверждена. Разрешения OAuth не выдавались.");
            return;
        }
        const {app,replace_install_id,configuration_revision}=result;
        reviewedInvite=current;replacementId=replace_install_id;
        $("install").textContent=replacementId
            ?t("Switch to this version","Перейти на эту версию")
            :t("Install app (no permissions granted)","Установить приложение без выдачи доступа");
        $("name").textContent=app.name+" · "+configuration_revision.slice(0,8);$("detail").textContent=app.description;
        $("scope").textContent=t("Developer: ","Разработчик: ")+app.developer+" · "+t("Requested later: ","Позже запросит: ")+app.requested_scope;
        $("preview").hidden=false;
        if(recovering)tell("The installation is not confirmed. You can review and try again.",
            "Установка не подтверждена. Проверьте приглашение и попробуйте снова.");
        else if(replacementId)tell("Switching versions keeps prior test results and does not change OAuth permissions.",
            "При смене версии прошлые результаты сохранятся, а разрешения OAuth не изменятся.");
        else tell("Review this private app before installing it.","Проверьте частное приложение перед установкой.");
    }catch(e){
        if(!isCurrent(id))return;
        if([401,403,404].includes(e.status)){
            tell("This invitation is unavailable for this account or no longer current.","Приглашение недоступно для этого аккаунта или устарело.");
            $("account-note").textContent=t(
                "If you used another Home account to create the recipient code, switch to that account, then return to this tab and check again.",
                "Если вы получили код в другом аккаунте Home, переключитесь на него, вернитесь в эту вкладку и проверьте снова.");
            $("account-note").hidden=false;
            $("signin").textContent=t("Switch account in Home","Сменить аккаунт в Home");
            $("reload").textContent=t("Check account again","Проверить аккаунт снова");
            $("signin").hidden=false;
        }else if(e.status===409){
            tell("This invitation is no longer current. Ask the developer for a new link.",
                "Приглашение устарело. Попросите разработчика прислать новую ссылку.");
            return;
        }else tell("Could not check the invitation. Please try again.","Не удалось проверить приглашение. Попробуйте ещё раз.");
        $("reload").hidden=false;
    }
}
$("list-retry").addEventListener("click",()=>run($("list-retry"),id=>list(id)));
$("reload").addEventListener("click",()=>run($("reload"),()=>reloadState()));
$("code").addEventListener("click",()=>run($("code"),async id=>{
    const r=await api("studio/private/recipient-code",{});
    if(!isCurrent(id))return;
    $("code-result").value=r.recipient_code;$("code-result").hidden=false;$("code-result").select();
    tell("Share this one-use code with the developer you trust. It lasts one hour.","Передайте разовый код вашему разработчику. Код действует час.");
}));
$("install").addEventListener("click",()=>run($("install"),async id=>{
    const current=reviewedInvite;
    if(!current||current!==invite||$("preview").hidden)return;
    const switching=!!replacementId;
    try{
        await api("studio/private/install",{invite:current,confirmed:true,...(switching?{replace_install_id:replacementId}:{})});
    }catch(e){
        // Read actual state on the same invitation; don't replay the write.
        if(isCurrent(id)&&invite===current)await reloadState(true);
        else refreshCurrentList();
        return;
    }
    if(!isCurrent(id)){refreshCurrentList();return;}
    if(invite===current){invite=null;saveInviteState(null);}
    reviewedInvite=null;replacementId=null;$("preview").hidden=true;
    if(switching)tell("Version switched. No OAuth permissions changed.","Версия изменена. Разрешения OAuth не изменились.");
    else tell("App installed. No OAuth permissions were granted.","Приложение установлено. Разрешения OAuth не выданы.");
    void list(id,{clearActions:true});
}));
const reloadState=(recovering=false)=>{
    const task=load(recovering), id=view;
    return task.catch(()=>{
        if(!isCurrent(id))return;
        tell("Could not load the app state.","Не удалось загрузить состояние приложений.");
        $("reload").hidden=false;
    });
};
window.addEventListener("hashchange",()=>{captureLink();reloadState();});
reloadState();
