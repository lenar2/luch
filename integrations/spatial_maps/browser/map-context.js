/* LUCH Spatial R1: explicit current-map context for the existing agent composer. */
(function(root){
  "use strict";
  const hosts={
    google:["www.google.com","google.com","maps.google.com","www.google.ru","google.ru","maps.google.ru","www.google.de","google.de","maps.google.de","www.google.co.uk","google.co.uk","maps.google.co.uk","maps.app.goo.gl","goo.gl"],
    yandex:["yandex.ru","www.yandex.ru","yandex.com","www.yandex.com","yandex.kz","yandex.by","yandex.com.tr","maps.yandex.ru","maps.yandex.com"],
    apple:["maps.apple.com"],
    "2gis":["2gis.ru","www.2gis.ru","2gis.com","www.2gis.com","2gis.kz","go.2gis.com","link.2gis.ru"],
    osm:["openstreetmap.org","www.openstreetmap.org","osm.org"],
    nspd:["nspd.gov.ru"]
  };
  const labels={google:"Google Maps",yandex:"Yandex Maps",apple:"Apple Maps","2gis":"2GIS",osm:"OpenStreetMap",nspd:"NSPD"};
  const allowed={
    google:["api","query","query_place_id","q","origin","origin_place_id","destination","destination_place_id","travelmode","waypoints","waypoint_place_ids","dir_action","map_action","center","zoom","layer","viewpoint","heading","pitch","data","cid","ftid"],
    yandex:["text","ll","z","pt","rtext","rtt","mode","oid","ol","l","whatshere[point]","whatshere[zoom]","sll"],
    apple:["q","ll","sll","address","coordinate","place-id","saddr","daddr","dirflg","auid","z","center","span","destination","source","mode","map","name"],
    "2gis":["m","query","route","from","to"],osm:["mlat","mlon","query","route","engine"],nspd:["thematic","zoom","coordinate","cadNumber"]
  };
  function identify(raw){
    try{
      if(typeof raw!=="string"||raw.length>4096)return null;
      const u=new URL(raw);
      if(u.protocol!=="https:"||u.username||u.password||u.port)return null;
      const provider=Object.keys(hosts).find(k=>hosts[k].includes(u.hostname));
      if(!provider)return null;
      const p=u.pathname;
      if(provider==="google"){
        const short=u.hostname==="maps.app.goo.gl"||(u.hostname==="goo.gl"&&p.startsWith("/maps/"));
        if(!short&&!u.hostname.startsWith("maps.google.")&&!(p==="/maps"||p.startsWith("/maps/")))return null;
        if(u.hostname==="goo.gl"&&!short)return null;
      }
      if(provider==="yandex"&&!u.hostname.startsWith("maps.yandex.")&&!(p==="/maps"||p.startsWith("/maps/")||p==="/navi"||p.startsWith("/navi/")))return null;
      for(const key of Array.from(u.searchParams.keys()))if(!allowed[provider].includes(key))u.searchParams.delete(key);
      if(provider!=="osm"||!/^#map=\d+\/-?\d+(?:\.\d+)?\/-?\d+(?:\.\d+)?$/.test(u.hash))u.hash="";
      return {provider,label:labels[provider],url:u.href};
    }catch(_){return null}
  }
  function appendDraft(draft,map,ru){
    if(!map)return draft;
    const context=(ru?"Контекст открытой карты (не подтверждает посещение): ":"Current map context (not a confirmed visit): ")+map.label+" — "+map.url;
    // A mobile handoff or saved Telegram answer can already contain this
    // exact map URL. Preserve its wording even after a language change.
    if(draft.split(/\s+/u).includes(map.url))return draft;
    return draft.trim()?draft.trimEnd()+"\n\n"+context:context+"\n\n";
  }
  function mount(doc,ext){
    const button=doc.getElementById("spatial-map-context"),message=doc.getElementById("message"),lang=doc.getElementById("lang"),notice=doc.getElementById("notice");
    if(!button||!message||!lang||!ext?.tabs?.query)return false;
    let generation=0;
    async function current(){const tabs=await ext.tabs.query({active:true,currentWindow:true});return identify(tabs?.[0]?.url)}
    function ru(){return lang.value==="ru"}
    async function refresh(){
      const ticket=++generation;
      let map=null;
      try{map=await current()}catch(_){}
      if(ticket!==generation)return;
      button.hidden=!map;
      if(map){
        const label=ru()?"Добавить открытую карту: ":"Add current map: ";
        button.title=label+map.label;button.setAttribute("aria-label",button.title);
      }
    }
    button.addEventListener("click",async()=>{
      let map=null;try{map=await current()}catch(_){}
      if(!map){if(notice)notice.textContent=ru()?"Откройте карту в текущей вкладке.":"Open a map in the active tab.";await refresh();return}
      message.value=appendDraft(message.value,map,ru());message.dispatchEvent(new Event("input",{bubbles:true}));message.focus();
    });
    lang.addEventListener("change",refresh);
    ext.tabs.onActivated?.addListener(refresh);
    ext.tabs.onUpdated?.addListener((_id,change,tab)=>{if(tab?.active&&change.url)refresh()});
    root.addEventListener?.("focus",refresh);
    refresh();
    return true;
  }
  const api={identify,appendDraft,mount};
  if(typeof module!=="undefined"&&module.exports)module.exports=api;
  else{
    root.LuchSpatialContext=api;
    if(root.document&&root.location?.protocol!=="https:")mount(root.document,root.browser||root.chrome);
  }
})(globalThis);
