
(()=>{"use strict";
const p=new URLSearchParams(location.search);
const ru=(p.get("lang")||document.documentElement.lang)==="ru";
const tr=(a,b)=>ru?b:a;
const api={search:"/api/luch/search/v1",decision:"/api/luch/decision/v1"};
const path=(s)=>"/"+s+"/?lang="+(ru?"ru":"en");
const get=id=>document.getElementById(id);
function webUrl(value){let s=value.trim();if(!/^https?:\/\//i.test(s)){if(!/^(?:[\w-]+\.)+[a-z]{2,}(?::\d+)?(?:[/?#].*)?$/i.test(s))return null;s="https://"+s;}try{const u=new URL(s);return /^https?:$/.test(u.protocol)&&!u.username&&!u.password&&u.hostname.includes(".")?u.href:null;}catch{return null;}}
function browserUrl(url){const q=new URLSearchParams({lang:ru?"ru":"en"});if(url)q.set("url",url);return "/home/?"+q+"#browser";}
function sourceUrl(s){try{const u=new URL(s);return /^https?:$/.test(u.protocol)&&!u.username&&!u.password?u.href:null;}catch{return null;}}
function node(tag,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n;}
function anchor(text,url){const a=node("a",text);a.href=url;return a;}
function formUrl(q){const a=new URL(path("search"),location.origin);a.searchParams.set("q",q);return a.pathname+a.search;}
for(const f of document.querySelectorAll("[data-luch-query]")){f.addEventListener("submit",e=>{e.preventDefault();const q=f.elements.q.value.trim();if(!q)return;const u=webUrl(q);location.assign(u?browserUrl(u):formUrl(q));});}
for(const a of document.querySelectorAll("[data-luch-browser]"))a.href=browserUrl();
async function request(url,body,signal){const r=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json","Accept":"application/json"},credentials:"same-origin",body:JSON.stringify(body),signal,cache:"no-store"});if(r.status===401||r.status===403)throw new Error("AUTH");if(!r.ok||!r.headers.get("content-type")?.includes("application/json"))throw new Error("UNAVAILABLE");return await r.json();}
const input=get("luch-query-text"),status=get("luch-status"),results=get("luch-results"),fallback=get("luch-fallback"),decisionLink=get("luch-compare");
if(input&&results){
 const q=p.get("q")||"";input.value=q;
 if(q){fallback.href="https://www.google.com/search?q="+encodeURIComponent(q);fallback.classList.remove("luch-hidden");decisionLink.classList.remove("luch-hidden");
 const selected=new Map();const updateDecision=()=>{const a=new URL(path("decision"),location.origin);a.searchParams.set("q",q);for(const s of selected.keys())a.searchParams.append("source",s);decisionLink.href=a.pathname+a.search;};updateDecision();
 status.textContent=tr("Searching for sources…","Ищем источники…");
 request(api.search,{query_text:q,locale:ru?"ru":"en",required_evidence_use_class:"DISCOVERY_ONLY"},AbortSignal.timeout(12000)).then(data=>{
 if(data.schema!=="luch.search.v1"||!Array.isArray(data.results))throw new Error("UNAVAILABLE");
 status.textContent=data.results.length?tr("Sources · "+(data.ordering==="BASELINE_RETRIEVAL_ORDER"?"baseline retrieval order":"evidence groups"),"Источники · "+(data.ordering==="BASELINE_RETRIEVAL_ORDER"?"обычная поисковая выдача":"группы по доказательствам")):tr("No sources found.","Источники не найдены.");
 for(const item of data.results){const url=sourceUrl(item.url);if(!url)continue;const card=node("article");card.className="luch-result";const h=node("h2");h.append(anchor(String(item.title||url),browserUrl(url)));card.append(node("small",url),h,node("p",String(item.snippet||"")));if(item.uncertainty)card.append(node("p",String(item.uncertainty)));const label=node("label"),check=node("input");check.type="checkbox";check.addEventListener("change",()=>{if(check.checked)selected.set(url,true);else selected.delete(url);updateDecision();});label.append(check,document.createTextNode(tr("Use in Decision","Добавить в Decision")));card.append(label);results.append(card);}
 }).catch(e=>{status.textContent=e.message==="AUTH"?tr("Sign in to use the connected search service.","Войдите, чтобы использовать подключённый поисковый сервис."):tr("LUCH Search is not connected on this release. You can use Google separately below.","LUCH Search ещё не подключён в этой версии. Ниже можно отдельно открыть Google.");});
 }else status.textContent=tr("Find sources and take them into Decision.","Найдите источники и передайте их в Decision.");
}
const df=get("luch-decision-form");
if(df){df.elements.question.value=p.get("q")||"";df.elements.sources.value=p.getAll("source").filter(sourceUrl).join("\n");
df.addEventListener("submit",async e=>{e.preventDefault();const q=df.elements.question.value.trim();if(!q)return;const btn=df.querySelector("button"),out=get("luch-decision-output");btn.disabled=true;out.textContent="";status.textContent=tr("Submitting your question…","Передаём ваш вопрос…");try{const packet={question:q,options:df.elements.options.value.split("\n").map(x=>x.trim()).filter(Boolean),constraints:df.elements.constraints.value.trim(),sources:df.elements.sources.value.split("\n").map(x=>x.trim()).filter(sourceUrl),locale:ru?"ru":"en"};const data=await request(api.decision,packet,AbortSignal.timeout(30000));if(data.schema!=="luch.decision.v1"||typeof data.status!=="string")throw new Error("UNAVAILABLE");status.textContent=String(data.status);if(data.status==="COMPLETED"&&typeof data.result==="string")out.textContent=data.result;else if(data.run_id)out.textContent=tr("Run: ","Задача: ")+String(data.run_id);else throw new Error("UNAVAILABLE");}catch(err){status.textContent=err.message==="AUTH"?tr("Sign in to submit to Decision OS. Your question is still here.","Войдите для отправки в Decision OS. Ваш вопрос сохранён в форме."):tr("Decision OS is not connected on this release. Nothing was submitted to the private team. Your question is still here.","Decision OS ещё не подключена в этой версии. Вопрос не отправлен внутренней команде и остаётся в форме.");}finally{btn.disabled=false;}});
}
})();
