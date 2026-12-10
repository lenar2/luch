async function testLive(source){
 const ui={};for(const id of ['live-start','live-stop','live-voice','live-status','live-controls'])ui[id]={hidden:false,textContent:'',value:'maria',disabled:false};
 const win={addEventListener(){}},doc={getElementById:id=>ui[id],addEventListener(){}};
 let n=0,identity={subject:'fixture',generation:1,token:'web'},sent=[],spoken=[],acks=0;
 const host={identity:()=>identity,same:x=>x===identity,lang:()=>'ru',
  request:async()=>({available:true}),submit:async(id,text)=>{sent.push(text);return {state:'COMPLETED',answer:'Ответ: '+text}},refresh(){}};
 new Function('window','document','crypto','setInterval','clearInterval',source)(win,doc,{randomUUID:()=>String(++n).padStart(32,'0')},()=>0,()=>{});
 win.LUCHLive.mount(host);const live=win.LUCHLive.instance;
 function check(c,m){if(!c)throw Error(m)}
 Object.assign(live,{active:true,epoch:1,identity,turn:2,queue:Promise.resolve(),early:new Map(),commits:[
  {id:null,turn:1,ready:false,text:'',event_id:'e1'},{id:null,turn:2,ready:false,text:'',event_id:'e2'}],seen:new Set(),ack:{}});
 live.play=async()=>{acks++};
 live.speak=async(text,e,turn)=>{if(live.current(e)&&turn===live.turn)spoken.push(text)};
 const event=(type,more)=>live.event({data:JSON.stringify({type,...more})},1);
 event('input_audio_buffer.committed',{item_id:'a'});
 event('conversation.item.input_audio_transcription.completed',{item_id:'b',transcript:'второй'});
 event('input_audio_buffer.committed',{item_id:'b'});
 check(sent.length===0,'out of order transcript dispatched');
 event('conversation.item.input_audio_transcription.completed',{item_id:'a',transcript:'первый'});
 event('conversation.item.input_audio_transcription.completed',{item_id:'b',transcript:'повтор'});
 await live.queue;await Promise.resolve();
 check(sent.join('|')==='первый|второй','order or dedup failed');
 check(spoken.join('|')==='Ответ: второй','stale turn spoken');
 check(acks===1,'wrong ack count');
 let stopped=0;live.source={stop(){stopped++}};live.interrupt();
 check(stopped===1&&live.source===null&&live.turn===3,'barge-in did not stop playback');
 live.enqueue('сохранённое поручение',1,3);
 live.stop();await live.queue;
 check(sent.at(-1)==='сохранённое поручение','accepted request lost on closing');
 check(!live.active&&ui['live-start'].hidden===false,'stop UI state');
 live.active=true;live.epoch=8;live.identity=identity;live.queue=Promise.resolve();live.ack=null;
 live.enqueue('не в другой аккаунт',8,3);identity={subject:'different',generation:2,token:'web'};await live.queue;
 check(!sent.includes('не в другой аккаунт'),'account isolation failed');
 check(live.chunks('Первый. Второй?').join('|')==='Первый.|Второй?','sentence segmentation');
 return ['out-of-order transcript ordering','deduplication','stale playback suppression','barge-in','durable recognized task on close','account isolation','sentence splitting'];
}
if(require.main===module)testLive(require('fs').readFileSync(require('path').join(__dirname,'luch-live.js'),'utf8')).then(x=>console.log(JSON.stringify(x))).catch(e=>{console.error(e);process.exit(1)});
