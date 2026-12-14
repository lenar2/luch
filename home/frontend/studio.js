"use strict";
const $=id=>document.getElementById(id);
const ru={home:"Личный кабинет",title:"Создайте своё приложение.",intro:"Настройте приложение в существующем аккаунте LUCH. Посмотрите приватную карточку до подключения Core.",sign:"Войдите в личный кабинет, чтобы продолжить.",signin:"Открыть кабинет",apps:"Ваши приватные приложения",empty:"Приложений пока нет. Создайте первое ниже.",new:"Новое приложение",register:"Настройка приложения",name:"Название",redirect:"Точный HTTPS OAuth callback",description:"Описание",scope:"Запрашиваемый доступ (не разрешение)",scopeNote:"Владелец отдельно разрешает ресурс через существующий OAuth/Core. Сохранение формы не даёт доступ.",save:"Сохранить приватный черновик",preview:"Приватная карточка",pending:"OAuth-регистрация, SDK-тест и запуск пока не подключены. Токен, доступ и публичная карточка не созданы."};
ru.recover="Проверить сохранённый черновик";
ru.refreshResult="Обновить результат проверки";
Object.assign(ru,{pending:"Регистрация OAuth-клиента и запуск Core пока не подключены. Доступ и публичная карточка не созданы.",quickstart:"SDK: быстрый старт",quickNote:"Скачайте конфигурацию и Python-скрипт, чтобы проверить манифест локально.",configDownload:"Скачать сохранённую конфигурацию",checkerDownload:"Скачать Python-скрипт",sdkSource:"Скачать закреплённый Python SDK",devDocs:"Документация разработчика",quickPin:"Добавьте --sdk-file luch_core_sdk.py к локальной команде, чтобы сверить байты SDK с закреплённой версией.",quickHelp:"После регистрации клиента скачайте обе конфигурации и выполните команду ниже на компьютере разработчика. Откройте ссылку авторизации в браузере и верните callback URL в скрипт без публикации. Отдельно разрешите нужный ресурс в LUCH: регистрация и вход OAuth не дают доступа к файлам."});
Object.assign(ru,{sandboxTitle:"Запуск изолированного теста",sandboxNote:"Тест подключает сохранённое приложение к существующему изолированному OAuth/Core. Используются синтетические владельцы и ресурсы, а не ваш личный аккаунт или файлы. Реальный OAuth-клиент не регистрируется.",sandboxConsent:"Разрешаю проверить сохранённую конфигурацию на синтетических ресурсах.",sandboxStart:"Запустить тест сохранённого приложения"});
Object.assign(ru,{oauthTitle:"OAuth-клиент",oauthNote:"Зарегистрируйте сохранённое приложение в действующем OAuth-сервисе LUCH. Используйте callback, которым управляет ваше приложение. Регистрация не выдаёт доступ к ресурсам и не публикует приложение.",oauthRegister:"Зарегистрировать OAuth-клиент",oauthDownload:"Скачать OAuth-конфигурацию",quickNote:"Скачайте манифест изолированной среды и Python-скрипт для локальной проверки.",configDownload:"Скачать манифест Sandbox"});
Object.assign(ru,{catalog:"Каталог приложений",publication:"Публичная карточка",publicationNote:"После OAuth-регистрации опубликуйте сохранённое название, описание и публичный сайт. Это не выдаёт доступ и не подтверждает работу интеграции. Изменение черновика снимает карточку с публикации до повторного размещения.",website:"Публичный HTTPS-сайт (не callback, без запроса и фрагмента)",publicationConsent:"Сделать сохранённое название, описание и сайт публичными.",publish:"Опубликовать карточку",unpublish:"Снять с публикации"});
const en=Object.fromEntries([...document.querySelectorAll("[data-t]")].map(e=>[e.dataset.t,e.textContent]));
ru.sandboxCancel="Отменить тест в очереди";
function luchReadLanguage(){
 const q=new URLSearchParams(location.search).get('lang');
 try { if(q==='en'||q==='ru'){localStorage.setItem('luch.website.language',q);return q;} const saved=localStorage.getItem('luch.website.language');return saved==='ru'?'ru':'en'; } catch(_) { return q==='ru'?'ru':'en'; }
}
function luchChooseLanguage(value){
 try{localStorage.setItem('luch.website.language',value)}catch(_){}
 const u=new URL(location.href);u.searchParams.set('lang',value);history.replaceState(null,'',u.pathname+u.search+u.hash);
}
let lang=luchReadLanguage(),csrf="",selected=null,busy=false,pending=null,storageKey="",readbackId=null,previewReceipt=null,sandboxAvailable=false,previewJob=null,previewDigest=null;
let editorRevision = null,oauthRevision=null,previewOAuth=null,previewListing=null;
function renderPublication(){
    $("catalog-link").href="/home/catalog?lang="+lang;
    $("publication-state").textContent=previewListing?(lang==="ru"?"Карточка опубликована.":"Listing published."):(lang==="ru"?"Карточка не опубликована.":"Not published.");
}
function showPublication(app){
    previewListing=app?.listing||null;
    $("publication-website").value=previewListing?.website||"";
    $("publication-consent").checked=false;
    renderPublication();
}
function publicationLock(){
    const hold=busy||!!pending||!!readbackId||!selected;
    $("publication-website").disabled=hold;
    $("publication-consent").disabled=hold;
    $("publish").disabled=hold||!oauthRevision||!previewOAuth||previewOAuth.status!=="registered"||!previewOAuth.configuration_current||!$("publication-consent").checked;
    $("unpublish").disabled=hold||!previewListing;
}
async function setPublication(publish){
    if($(publish?"publish":"unpublish").disabled)return;
    const id=selected;
    const payload=publish?{id,draft_revision:oauthRevision,website:$("publication-website").value,public_consent:true}:{id};
    busy=true;lock();
    try{
        let error=null;
        try{await api("studio/"+(publish?"publish":"unpublish"),payload);}catch(e){error=e;}
        const x=await api("studio"),app=x.apps.find(a=>a.id===id);
        if(!app){select(null);return;}
        showSavedSandbox(app,x.isolated_sandbox_available);
        if(error||!!app.listing!==publish||(publish&&app.listing?.website!==payload.website))status("Publication not confirmed for this request. Review the saved state.","Публикация этого запроса не подтверждена. Проверьте сохранённое состояние.");
        else status(publish?"Listing published.":"Listing removed.",publish?"Карточка опубликована.":"Карточка снята с публикации.");
    }catch(e){status("Publication outcome unknown. Refresh the saved app.","Результат публикации неизвестен. Обновите карточку.");}
    finally{busy=false;lock();}
}
$("publication-consent").addEventListener("change",lock);
$("publish").addEventListener("click",()=>setPublication(true));
$("unpublish").addEventListener("click",()=>setPublication(false));
function renderOAuth(){
    const r=previewOAuth;
    const pair=!r?["Not registered.","Не зарегистрирован."]:
        !r.configuration_current?["Saved OAuth configuration changed. The previous registration is retained; contact support to reconcile it.","OAuth-конфигурация изменилась. Предыдущая регистрация сохранена; обратитесь в поддержку для её обновления."]:
        ({registered:["Client registered with the issuer. Owner authorization and Core access are not verified.","Клиент зарегистрирован у издателя. Согласие владельца и доступ к Core ещё не проверены."],
          rejected:["Issuer rejected registration. Check the saved configuration and retry.","OAuth-сервис отклонил регистрацию. Проверьте конфигурацию и повторите."],
          pending:["Registration is pending or unconfirmed. Refresh the saved app; do not create a duplicate.","Регистрация выполняется или не подтверждена. Обновите карточку; не создавайте дубликат."],
          unknown:["Registration outcome unknown. Refresh or contact support to reconcile; no automatic retry.","Результат регистрации неизвестен. Обновите карточку или обратитесь в поддержку; автоповтора нет."]})[r.status];
    $("oauth-status").textContent=pair?pair[lang==="ru"?1:0]:"";
    const current=!!(r&&r.configuration_current&&r.status==="registered");
    $("oauth-client-row").hidden=!current;
    $("oauth-client-id").textContent=current?r.client_id:"";
    $("oauth-config").hidden=!current;
    $("oauth-config").href=current?"/home/api/studio/oauth-config/"+encodeURIComponent(selected):"";
}
function showOAuth(app){
    oauthRevision=app?.draft_revision||null;
    previewOAuth=app?.oauth_registration||null;
    renderOAuth();
}
function renderSandbox(){
    const el=$("sandbox-evidence"),r=previewReceipt;
    el.hidden=!r;
    if(!r){el.textContent="";return;}
    const n=r.check_count;
    if(!r.configuration_current){
        el.textContent=lang==="ru"?"Конфигурация изменилась после изолированной проверки. Требуется повторный тест.":"Configuration changed after the isolated test. Run a new test.";
    }else if(previewJob&&previewJob.status!=="passed"){
        el.textContent=lang==="ru"?`Квитанция предыдущего изолированного теста: пройдено ${n} проверок.`:`Saved receipt from an earlier isolated test: ${n} checks passed.`;
    }else{
        el.textContent=lang==="ru"?`Изолированная проверка: ${n} проверок пройдено. Тестовые ресурсы, не действующее подключение. Независимая приёмка не выполнена.`:`Isolated test: ${n} checks passed. Test resources, not a live connection. Independent acceptance pending.`;
    }
}
function jobStorage(){return storageKey+".sandbox."+selected;}
function pendingLaunch(k){
    const raw=sessionStorage.getItem(k);
    if(!raw)return null;
    try{return JSON.parse(raw);}catch{return {intent:raw,digest:null};}
}
function pendingCancellation(k) {
    const intent = sessionStorage.getItem(k);
    return intent && /^[a-f0-9]{32}$/.test(intent) ? intent : null;
}
const sandboxStatuses={queued:["Queued. Waiting for the isolated worker.","В очереди. Ожидается изолированный исполнитель."],running:["Isolated OAuth/Core test is running.","Выполняется изолированный тест OAuth/Core."],passed:["Test completed. See the saved receipt above.","Тест завершён. Результат сохранён выше."],failed:["Test failed. No successful result was recorded for this run.","Тест не пройден. Успешный результат этого запуска не записан."],interrupted:["Test interrupted. Outcome not confirmed. No automatic replay; any earlier receipt is historical. You may explicitly start a new test.","Тест прерван. Результат не подтверждён. Автоповтора нет; прежний результат — исторический. Можно явно запустить новый тест."],stale:["Saved configuration changed. Run a new test.","Конфигурация изменилась. Запустите новый тест."]};
sandboxStatuses.cancelled=["Cancelled while queued. No test ran.","Отменён в очереди. Тест не запускался."];
function renderLaunch(){
    $("sandbox-launch").hidden=!sandboxAvailable||!selected;
    const j=previewJob;
    const pair=j?(j.configuration_current||j.status==="cancelled"?sandboxStatuses[j.status]:sandboxStatuses.stale):null;
    $("sandbox-job").textContent=pair?pair[lang==="ru"?1:0]:"";
}
function localize(){document.documentElement.lang=lang;$("language").textContent=lang==="ru"?"EN":"РУ";for(const e of document.querySelectorAll("[data-t]"))e.textContent=(lang==="ru"?ru:en)[e.dataset.t];renderSandbox();renderLaunch();renderOAuth();renderPublication();}
let reloadingSession=false;
function status(a,b){if(!reloadingSession)$("status").textContent=lang==="ru"?b:a;}
async function api(path,body){
    let opts={credentials:"same-origin",cache:"no-store"};
    if(body!==undefined)opts={...opts,method:"POST",headers:{"Content-Type":"application/json","X-LUCH-CSRF":csrf},body:JSON.stringify(body)};
    const r=await fetch("/home/api/"+path,opts),x=await r.json();
    const studioView=path==="studio"||path.startsWith("studio?");
    if(storageKey&&(r.status===401||(r.ok&&x.ok&&studioView&&storageKey!=="luch.studio.intent."+x.account_key))){
        reloadingSession=true;
        $("workspace").hidden=true;
        $("status").textContent="";
        location.reload();
        throw new Error("studio_session_changed");
    }
    if(!r.ok||!x.ok){const e=new Error(x.error||"request_failed");e.httpStatus=r.status;throw e;}
    return x;
}
function select(a) {
    // Keep the revision paired with the fields loaded into this editor.
    editorRevision = a?.draft_revision || null;
    previewReceipt = a?.sandbox_receipt || null;
    selected = a?.id || null;
    showOAuth(a);
    showPublication(a);
    previewJob = a?.sandbox_job || null;
    previewDigest = a?.configuration_digest || null;
    $("sandbox-consent").checked = false;
    renderSandbox();
    renderLaunch();
    $("name").value = a?.name || "";
    $("redirect").value = a?.redirect_uri || "";
    $("description").value = a?.description || "";
    $("preview").hidden = !a;
    if (a) {
        $("preview-name").textContent = a.name;
        $("preview-description").textContent = a.description;
        $("preview-scope").textContent = a.requested_scope;
        $("preview-callback").textContent = a.redirect_uri;
        $("sdk-config").href = "/home/api/studio/sdk-config/" + encodeURIComponent(a.id);
    }
}
async function refresh(id){const x=await api("studio");sandboxAvailable=x.isolated_sandbox_available===true;$("apps").replaceChildren();$("empty").hidden=x.apps.length!==0;for(const a of x.apps){const b=document.createElement("button");b.type="button";b.textContent=a.name;b.addEventListener("click",async()=>{if(pending||busy||readbackId)return;busy=true;lock();try{await refresh(a.id);}catch(e){status("Could not reopen the saved draft. Try again.","Не удалось открыть сохранённый черновик. Попробуйте снова.");}finally{busy=false;lock();}});$("apps").append(b);}const found=x.apps.find(a=>a.id===id);if(id&&!found)throw new Error("saved_draft_readback_missing");select(found);}
$("language").addEventListener("click",()=>{lang=lang==="ru"?"en":"ru";luchChooseLanguage(lang);localize();});
$("new").addEventListener("click",()=>{if(pending||busy||readbackId)return;select(null);lock();$("name").focus();});
function key(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,"0")).join("");}
function body(){return {name:$("name").value,redirect_uri:$("redirect").value,description:$("description").value,requested_scope:$("scope").value};}
function lock(){const hold=!!pending||!!readbackId;for(const id of ["name","redirect","description","scope","new"])$(id).disabled=hold||busy;$("save").disabled=busy||hold;$("recover").hidden=!hold;$("recover").disabled=busy;$("refresh-result").disabled=busy||hold||!selected;
    $("oauth-register").disabled=busy||hold||!selected||!oauthRevision||!!(previewOAuth&&previewOAuth.status!=="rejected");
    const active=previewJob&&["queued","running"].includes(previewJob.status);
    $("sandbox-consent").disabled=busy||hold||!sandboxAvailable||!selected||!previewDigest||!!active;
    $("sandbox-start").disabled=$("sandbox-consent").disabled||!$("sandbox-consent").checked;
    const queued=!!selected&&previewJob?.status==="queued"&&/^[a-f0-9]{32}$/.test(previewJob.job_id);
    $("sandbox-cancel").hidden=!queued;
    $("sandbox-cancel").disabled=busy||hold||!queued;
    publicationLock();}
function showPending(){if(pending){$("name").value=pending.name;$("redirect").value=pending.redirect_uri;$("description").value=pending.description;}}
function remember(value){sessionStorage.setItem(storageKey,JSON.stringify(value));pending=value;}
function forget(){sessionStorage.removeItem(storageKey);pending=null;}
function unknown(){status("Save outcome unknown. Check the existing draft before retrying.","Результат сохранения неизвестен. Сначала проверьте существующий черновик.");}
function invalidDraft(){status("Check the exact HTTPS callback and required fields.","Проверьте HTTPS callback и обязательные поля.");}
function savedPending(){status("Draft saved. Refresh the private listing to continue.","Черновик сохранён. Обновите приватную карточку, чтобы продолжить.");}
async function finish(id){
    selected=id;readbackId=id;
    try{if(pending&&!pending.confirmed_id)remember({...pending,confirmed_id:id});await refresh(id);if(pending)forget();readbackId=null;status("Private draft saved.","Приватный черновик сохранён.");}
    catch(e){savedPending();}
}
async function recover(){
    if(readbackId){await finish(readbackId);return;}
    if(!pending)return;
    try{
        const x=await api("studio"),found=x.apps.find(a=>a.intent_key===pending.intent_key);
        if(found){await finish(found.id);return;}
        const r=await api("studio/register",pending);
        await finish(r.id);
    }catch(e){if(e.httpStatus===400){forget();invalidDraft();}else unknown();}
}
function showSavedSandbox(app, available) {
    const digest = app.configuration_digest || null;
    previewReceipt = app.sandbox_receipt || null;
    previewJob = app.sandbox_job || null;
    if (previewDigest !== digest || previewJob?.status === "interrupted") {
        $("sandbox-consent").checked = false;
    }
    previewDigest = digest;
    sandboxAvailable = available === true;
    showOAuth(app);
    showPublication(app);
    $("preview-name").textContent = app.name;
    $("preview-description").textContent = app.description;
    $("preview-scope").textContent = app.requested_scope;
    $("preview-callback").textContent = app.redirect_uri;
    renderSandbox();
    renderLaunch();
}
function readSandbox(appId, saved) {
    const intent = saved?.intent;
    const query = typeof intent === "string" && /^[a-f0-9]{32}$/.test(intent)
        ? "?app_id=" + encodeURIComponent(appId) + "&job_id=" + encodeURIComponent(intent)
        : "";
    return api("studio" + query);
}
const recoveredSandboxStates = {
    queued: ["is queued", "в очереди"],
    running: ["is running", "выполняется"],
    passed: ["completed", "завершён"],
    failed: ["failed", "не пройден"],
    interrupted: ["was interrupted", "прерван"],
    stale: ["used an earlier configuration", "относится к прежней конфигурации"],
    cancelled: ["was cancelled before launch", "отменён до запуска"],
};
function savedAttempt(view, app, id) {
    return [view.requested_sandbox_job, app.sandbox_job].find(
        entry => entry?.job_id === id && typeof entry?.configuration_current === "boolean"
            && Object.hasOwn(recoveredSandboxStates, entry.status));
}
function recoverSandbox(view, app, saved, storage) {
    if (!saved?.intent) return false;
    const job = savedAttempt(view, app, saved.intent);
    if (!job) return false;
    sessionStorage.removeItem(storage);
    $("sandbox-consent").checked = false;
    if (app.sandbox_job?.job_id === job.job_id) {
        status("Existing test request recovered.", "Существующий запрос на тест восстановлен.");
    } else {
        const [en, ru] = recoveredSandboxStates[job.configuration_current || job.status === "cancelled" ? job.status : "stale"];
        const id = job.job_id.slice(0, 8);
        status(`Earlier test ${id} ${en}.`, `Прежний тест ${id} ${ru}.`);
    }
    return true;
}
function cancellationUnconfirmed() {
    status("Cancellation not confirmed. Refresh the saved test.", "Отмена не подтверждена. Обновите сохранённый результат.");
}
function recoverCancellation(view, app, intent, storage) {
    const attempt = savedAttempt(view, app, intent);
    if (!attempt || attempt.status === "queued") {
        cancellationUnconfirmed();
        return;
    }
    const cancelKey = storage + ".cancel";
    if (pendingCancellation(cancelKey) === intent) sessionStorage.removeItem(cancelKey);
    const testId = intent.slice(0, 8);
    if (attempt.status === "cancelled") {
        if (pendingLaunch(storage)?.intent === intent) sessionStorage.removeItem(storage);
        $("sandbox-consent").checked = false;
        status(`Cancellation confirmed for test ${testId}.`, `Отмена подтверждена для теста ${testId}.`);
    } else {
        status(`Test ${testId} already started or ended.`, `Тест ${testId} уже начался или завершился.`);
    }
}
$("refresh-result").addEventListener("click",async()=>{
    if(!selected||busy||pending||readbackId)return;
    const id=selected;busy=true;lock();
    let cancellation = null;
    try{
        const k=jobStorage(),saved=pendingLaunch(k);
        cancellation = pendingCancellation(k + ".cancel");
        const x=await readSandbox(id,cancellation ? {intent:cancellation} : saved),app=x.apps.find(a=>a.id===id);
        if(!app){select(null);status("This saved draft is no longer available.","Этот сохранённый черновик больше недоступен.");return;}
        showSavedSandbox(app, x.isolated_sandbox_available);
        if (cancellation) {
            recoverCancellation(x, app, cancellation, k);
            return;
        }
        if(recoverSandbox(x, app, saved, k))return;
        if(saved?.intent){
            status("The status of this test request is still unknown.", "Состояние этого запроса на тест пока неизвестно.");
            return;
        }
        status(previewReceipt?"Saved test result refreshed.":"No saved test result yet.",previewReceipt?"Сохранённый результат обновлён.":"Сохранённого результата пока нет.");
    }catch(e){
        if (cancellation) cancellationUnconfirmed();
        else status("Could not refresh. The previous saved result is still shown.","Не удалось обновить. Показан предыдущий сохранённый результат.");
    }
    finally{busy=false;lock();}
});
$("oauth-register").addEventListener("click",async()=>{
    if($("oauth-register").disabled||busy||!selected||!oauthRevision)return;
    const id=selected,revision=oauthRevision;
    busy=true;lock();
    try{
        let error=null;
        try{await api("studio/oauth/register",{id,draft_revision:revision});}catch(e){error=e;}
        // Authoritative owner-scoped readback, even after an ambiguous POST.
        // Never repeat DCR automatically.
        const x=await api("studio"),app=x.apps.find(a=>a.id===id);
        if(!app){select(null);return;}
        showSavedSandbox(app,x.isolated_sandbox_available);
        if(error&&error.httpStatus===409&&error.message==="draft_changed"){
            status("Saved app changed. Review it before registering.","Черновик изменился. Проверьте его перед регистрацией.");
        }else if(!app.oauth_registration){
            status("Registration not confirmed. Review the saved app before trying again.","Регистрация не подтверждена. Проверьте карточку перед повтором.");
        }else status("OAuth registration status refreshed.","Состояние OAuth-регистрации обновлено.");
    }catch(e){status("Registration not confirmed. Refresh the saved app before retrying.","Регистрация не подтверждена. Обновите карточку перед повтором.");}
    finally{busy=false;lock();}
});
$("sandbox-consent").addEventListener("change",lock);
$("sandbox-cancel").addEventListener("click", async () => {
    if ($("sandbox-cancel").disabled || !selected || previewJob?.status !== "queued") return;
    const id = selected, intent = previewJob.job_id, storage = jobStorage();
    busy = true;
    lock();
    try {
        sessionStorage.setItem(storage + ".cancel", intent);
        try {
            await api("studio/sandbox/cancel", {id, job_id:intent});
        } catch (error) {
            if (reloadingSession) return;
        }
        const view = await readSandbox(id, {intent});
        const app = view.apps.find(entry => entry.id === id);
        if (!app) { select(null); return; }
        showSavedSandbox(app, view.isolated_sandbox_available);
        recoverCancellation(view, app, intent, storage);
    } catch (error) {
        cancellationUnconfirmed();
    } finally {
        busy = false;
        lock();
    }
});
$("sandbox-start").addEventListener("click",async()=>{
    if(!sandboxAvailable||!selected||busy||pending||readbackId||!$("sandbox-consent").checked)return;
    if(previewJob&&["queued","running"].includes(previewJob.status))return;
    busy=true;lock();
    try{
        const id=selected,k=jobStorage(),old=pendingLaunch(k),digest=previewDigest;
        if(old){
            const x=await readSandbox(id,old),app=x.apps.find(a=>a.id===id);
            if(!app)throw new Error("saved_draft_readback_missing");
            previewJob=app.sandbox_job||null;previewReceipt=app.sandbox_receipt||null;
            renderLaunch();renderSandbox();
            if(recoverSandbox(x,app,old,k))return;
            if(previewJob&&["queued","running"].includes(previewJob.status)){status("A previous test is active. Refresh its result.","Предыдущий тест ещё выполняется. Обновите результат.");return;}
        }
        if(old&&old.digest!==digest){
            sessionStorage.removeItem(k);$("sandbox-consent").checked=false;
            status("Configuration changed or old request cannot be retried safely. Reopen the saved app and consent again.","Конфигурация изменилась или прежний запрос нельзя повторить. Откройте сохранённое приложение и подтвердите тест снова.");return;
        }
        const intent=old?.intent||key();sessionStorage.setItem(k,JSON.stringify({intent,digest}));
        const r=await api("studio/sandbox/start",{id,intent_key:intent,synthetic_consent:true,configuration_digest:digest});
        if(r.job_id!==intent||typeof r.status!=="string"||!Object.hasOwn(sandboxStatuses,r.status)){
            throw new Error("test_receipt_unconfirmed");
        }
        if(old||r.status!=="queued"){
            // Confirm the submitted attempt, even if a different job is now latest.
            const x = await api("studio");
            const app = x.apps.find(a => a.id === id);
            if(app?.sandbox_job?.job_id!==intent)throw new Error("saved_test_readback_missing");
            showSavedSandbox(app, x.isolated_sandbox_available);
            sessionStorage.removeItem(k);
            $("sandbox-consent").checked = false;
            status("Test request confirmed. The latest saved outcome is shown.", "Запрос на тест подтверждён. Показан последний сохранённый результат.");
            return;
        }
        previewJob={job_id:r.job_id,status:r.status,configuration_current:true};
        sessionStorage.removeItem(k);$("sandbox-consent").checked=false;
        renderSandbox();renderLaunch();status("Test request accepted. Refresh to see the result.","Запрос на тест принят. Обновите результат.");
    }catch(e){
        if(e.httpStatus===400||e.httpStatus===404||e.httpStatus===409){
            sessionStorage.removeItem(jobStorage());$("sandbox-consent").checked=false;
            status("Test request rejected. Refresh the saved app before retrying.","Запрос отклонён. Обновите сохранённое приложение перед повтором.");
        }else status("Test request not confirmed. Check the existing request before retrying.","Запрос не подтверждён. Проверьте существующий запрос перед повтором.");
    }finally{busy=false;lock();}
});
$("recover").addEventListener("click",async()=>{if(busy)return;busy=true;lock();try{await recover();}finally{busy=false;lock();}});
$("form").addEventListener("submit",async e=>{
    e.preventDefault();if(busy||pending||readbackId)return;
    busy=true;lock();
    try{
        const value=body();
        if (selected) {
            const draft = {...value, id: selected};
            if (editorRevision) draft.draft_revision = editorRevision;
            const result = await api("studio/configure", draft);
            await finish(result.id);
        }
        else{
            try{remember({...value,intent_key:key()});}catch(e){status("Cannot store a safe draft identifier. No request sent.","Не удалось сохранить идентификатор черновика. Запрос не отправлен.");return;}
            try{const r=await api("studio/register",pending);await finish(r.id);}
            catch(e){if(e.httpStatus===400){forget();invalidDraft();}else unknown();}
        }
    }catch(e){
        if(e.httpStatus===400)invalidDraft();
        else if(e.httpStatus===409&&e.message==="draft_changed"){
            status("The saved draft changed. Reopen it before saving again.", "Сохранённый черновик изменился. Откройте его заново перед сохранением.");
        }
        else status("Configuration update not confirmed. Reopen the private draft to check.","Изменение не подтверждено. Откройте черновик для проверки.");
    }
    finally{busy=false;lock();}
});
(async()=>{localize();try{
    const s=await api("state");if(!s.authenticated){$("guest").hidden=false;return;}
    csrf=s.csrf;const x=await api("studio");storageKey="luch.studio.intent."+x.account_key;
    const raw=sessionStorage.getItem(storageKey);
    if(raw){pending=JSON.parse(raw);readbackId=pending.confirmed_id||null;}
    await refresh();$("workspace").hidden=false;
    if(pending){showPending();if(readbackId)savedPending();else unknown();}lock();
}catch(e){status("Studio unavailable. Reopen from your workspace.","Студия недоступна. Откройте её из личного кабинета.");}})();
