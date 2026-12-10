'use strict';
const assert=require('node:assert/strict');
const {identify,appendDraft,mount}=require('./map-context.js');
const examples=[
 ["https://www.google.com/maps/dir/?api=1&destination=Altai&secret=abc","google"],
 ["https://yandex.ru/maps/?rtext=55.75%2C37.62~55.80%2C37.65&rtt=auto","yandex"],
 ["https://maps.apple.com/?q=park","apple"],
 ["https://2gis.ru/moscow/firm/123","2gis"],
 ["https://www.openstreetmap.org/#map=16/55.75/37.62","osm"],
 ["https://nspd.gov.ru/map?cadNumber=01%3A01%3A123456%3A1","nspd"],
 ["https://maps.app.goo.gl/example","google"]
];
for(const [url,provider] of examples)assert.equal(identify(url).provider,provider);
for(const url of ["https://google.com/mail","https://www.google.com.evil.example/maps","https://evil.example/?url=https://maps.apple.com","http://maps.apple.com","https://x@maps.apple.com","https://goo.gl/notmaps","https://yandex.ru/mail"])assert.equal(identify(url),null);
const map=identify(examples[0][0]);
assert(!map.url.includes("secret"));
const draft=appendDraft("Найди похожие места",map,true);
assert(draft.startsWith("Найди похожие места")&&draft.includes("не подтверждает посещение")&&draft.includes("destination=Altai"));
assert.equal(appendDraft(draft,map,true),draft);
assert.equal(identify(examples[4][0]).url,examples[4][0]);
function element(value=""){
  const handlers={};
  return {value,hidden:true,handlers,focused:false,textContent:"",addEventListener(k,f){handlers[k]=f},setAttribute(k,v){this[k]=v},dispatchEvent(){},focus(){this.focused=true}};
}
(async()=>{
  const els={"spatial-map-context":element(),message:element("Сравни"),lang:element("ru"),notice:element()};
  let active=examples[1][0],activated,updated,queries=0;
  const ext={tabs:{query:async()=>{queries++;return [{url:active}]},onActivated:{addListener(f){activated=f}},onUpdated:{addListener(f){updated=f}}}};
  assert(mount({getElementById:k=>els[k]},ext));
  await new Promise(setImmediate);
  const b=els["spatial-map-context"];
  assert.equal(b.hidden,false);assert(b.title.includes("Yandex Maps"));
  assert.equal(els.message.value,"Сравни");
  await b.handlers.click();
  assert(els.message.value.includes("rtext=")&&els.message.focused);
  active="https://example.com";updated(1,{url:active},{active:true});await new Promise(setImmediate);assert(b.hidden);
  active=examples[2][0];activated();await new Promise(setImmediate);assert(!b.hidden);
  await b.handlers.click();assert(els.message.value.includes("Apple Maps"));
  assert(queries>=5);
  console.log("PASS: 6 providers, opaque links, unrelated domains, parameter filtering, language, existing draft preservation, tab changes and explicit composer action.");
})().catch(e=>{console.error(e);process.exitCode=1});
