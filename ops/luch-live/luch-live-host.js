if(webMode && window.LUCHLive){
  window.LUCHLive.mount({
    identity:()=>signedIn()?{subject:accountSubject,generation:authGeneration,token:session}:null,
    same:x=>!!x&&signedIn()&&x.subject===accountSubject&&x.generation===authGeneration&&x.token===session,
    lang:()=>lang,
    request:(op,data,x)=>request(op,scoped(x.subject,data),x.token),
    submit:(id,text,x)=>request('chat',scoped(x.subject,{id,text,lang}),x.token),
    refresh:()=>void reload()
  });
}