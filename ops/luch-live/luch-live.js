/* Shared browser, Telegram Mini App and iOS WKWebView live client. */
(() => {
'use strict';
class Live {
  constructor(host,ui){this.host=host;this.ui=ui;this.active=false;this.epoch=0;this.turn=0;this.source=null;this.seen=new Set();}
  tr(en,ru){return this.host.lang()==='ru'?ru:en;}
  status(s){this.ui.status.textContent=s;}
  current(e=this.epoch){return this.active&&e===this.epoch&&this.host.same(this.identity);}
  async start(){
    if(this.active)return;
    this.identity=this.host.identity();if(!this.identity)return;
    if(!navigator.mediaDevices?.getUserMedia||!window.RTCPeerConnection||!(window.AudioContext||window.webkitAudioContext)){
      this.status(this.tr('Live microphone unavailable','Живой микрофон недоступен'));return;
    }
    const e=++this.epoch;this.active=true;this.turn=0;this.seen.clear();this.commits=[];this.early=new Map();this.queue=Promise.resolve();this.ack=null;
    this.guard=setInterval(()=>{if(!this.current(e))this.stop(this.tr('Account changed','Аккаунт изменился'));},500);
    this.voice=this.ui.voice.value;this.ui.voice.disabled=true;this.ui.start.hidden=true;this.ui.stop.hidden=false;
    this.status(this.tr('Connecting…','Подключаюсь…'));
    try{
      this.context=new (window.AudioContext||window.webkitAudioContext)();await this.context.resume();
      const stream=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
      if(!this.current(e)){stream.getTracks().forEach(t=>t.stop());return;}
      this.stream=stream;const pc=this.pc=new RTCPeerConnection(),dc=this.dc=pc.createDataChannel('oai-events');
      stream.getAudioTracks().forEach(t=>pc.addTrack(t,stream));
      dc.addEventListener('message',x=>this.event(x,e));
      dc.addEventListener('open',()=>{if(this.current(e)){this.vad(e);this.status(this.tr('Listening','Слушаю'));}});
      dc.addEventListener('close',()=>{if(this.current(e))this.stop(this.tr('Connection closed','Связь завершена'));});
      pc.addEventListener('connectionstatechange',()=>{if(this.current(e)&&['failed','closed'].includes(pc.connectionState))this.stop(this.tr('Connection lost','Связь потеряна'));});
      const offer=await pc.createOffer();await pc.setLocalDescription(offer);
      if(!this.current(e))return;
      const r=await this.host.request('live/connect',{sdp:pc.localDescription.sdp},this.identity);
      if(!this.current(e))return;
      await pc.setRemoteDescription({type:'answer',sdp:r.sdp});
      this.buffer(this.tr('I heard you.','Услышал.'),e).then(a=>{if(this.current(e))this.ack=a;}).catch(()=>{});
    }catch(err){if(this.current(e))this.stop(this.tr('Could not start live audio: ','Не удалось начать разговор: ')+(err.message||'error'));}
  }
  async buffer(text,e){
    const r=await this.host.request('live/speak',{text,voice:this.voice},this.identity);
    if(!this.current(e)||r.voice!==this.voice||r.format!=='audio/wav')throw Error('voice_session_changed');
    return this.context.decodeAudioData(Uint8Array.from(atob(r.audio),c=>c.charCodeAt(0)).buffer);
  }
  interrupt(){++this.turn;if(this.source){const s=this.source;this.source=null;try{s.stop();}catch{}}}
  vad(e){
    this.input=this.context.createMediaStreamSource(this.stream);const a=this.analyser=this.context.createAnalyser();
    a.fftSize=1024;this.input.connect(a);const frame=new Float32Array(a.fftSize);
    let loud=0,last=0,speaking=false,lastClear=performance.now();
    this.timer=setInterval(()=>{
      if(!this.current(e)||this.dc?.readyState!=='open')return;
      a.getFloatTimeDomainData(frame);let sum=0;for(const x of frame)sum+=x*x;
      const rms=Math.sqrt(sum/frame.length),now=performance.now();
      if(rms>(this.source?0.035:0.018)){
        if(!loud)loud=now;last=now;
        if(!speaking&&now-loud>(this.source?140:70)){speaking=true;this.interrupt();this.status(this.tr('Listening','Слушаю'));}
      }else{
        loud=0;
        if(speaking&&now-last>=550){
          speaking=false;const event_id=crypto.randomUUID();
          this.commits.push({event_id,turn:this.turn,id:null,ready:false,text:''});
          this.dc.send(JSON.stringify({type:'input_audio_buffer.commit',event_id}));lastClear=now;
          this.status(this.tr('Recognizing…','Распознаю…'));
        }else if(!speaking&&now-lastClear>=5000&&!this.commits.some(c=>!c.id&&!c.ready)){
          this.dc.send(JSON.stringify({type:'input_audio_buffer.clear'}));lastClear=now;
        }
      }
    },30);
  }
  event(e,epoch){
    if(!this.current(epoch))return;
    let x;try{x=JSON.parse(e.data);}catch{return;}
    if(x.type==='input_audio_buffer.committed'){
      const c=this.commits.find(c=>!c.id&&!c.ready);
      if(c&&x.item_id){c.id=x.item_id;const early=this.early.get(c.id);if(early){Object.assign(c,early);this.early.delete(c.id);}}
      this.flush(epoch);
    }else if(x.type==='conversation.item.input_audio_transcription.completed'||x.type==='conversation.item.input_audio_transcription.failed'){
      const id=x.item_id;if(!id||this.seen.has(id))return;this.seen.add(id);
      const result={ready:true,text:x.type.endsWith('.completed')?String(x.transcript||'').trim():''};
      const c=this.commits.find(c=>c.id===id);
      if(c)Object.assign(c,result);else this.early.set(id,result);
      this.flush(epoch);
    }else if(x.type==='error'){
      const c=this.commits.find(c=>c.event_id===x.error?.event_id);
      if(c){c.ready=true;c.text='';this.flush(epoch);}
      this.status(this.tr('Speech recognition error','Ошибка распознавания речи'));
    }
  }
  flush(e){
    while(this.commits[0]?.ready){
      const c=this.commits.shift();
      if(c.text)this.enqueue(c.text,e,c.turn);
    }
  }
  enqueue(text,e,turn=this.turn){
    const id=crypto.randomUUID().replace(/-/g,''),identity=this.identity;
    this.status(this.tr('Heard: ','Услышал: ')+text);
    if(this.ack&&this.current(e)&&turn===this.turn)void this.play(this.ack,e,turn);
    this.queue=this.queue.then(async()=>{
      // Preserve already recognized requests when the conversation closes,
      // but never send them on a changed account.
      if(!this.host.same(identity))return;
      if(this.current(e))this.status(this.tr('Working…','Выполняю…'));
      const r=await this.host.submit(id,text,identity);
      if(this.host.same(identity))this.host.refresh();
      if(!this.current(e))return;
      const answer=typeof r.answer==='string'?r.answer.trim():'';
      if(!answer||!['COMPLETED','INCOMPLETE'].includes(r.state)){this.status(this.tr('Check task history','Проверьте историю поручений'));return;}
      if(turn!==this.turn){this.status(this.tr('Earlier answer saved in chat','Предыдущий ответ сохранён в чате'));return;}
      // Audio playback is not the execution queue.
      void this.speak((r.state==='INCOMPLETE'?this.tr('The task is not yet complete. ','Поручение пока не завершено. '):'')+answer,e,turn).then(()=>{
        if(this.current(e)&&turn===this.turn)this.status(this.tr('Listening','Слушаю'));
      }).catch(()=>{if(this.current(e)&&turn===this.turn)this.status(this.tr('Voice unavailable; answer saved in chat','Голос недоступен; ответ сохранён в чате'));});
    }).catch(()=>{if(this.current(e))this.status(this.tr('Check task history before retrying','Проверьте историю перед повтором'));});
  }
  chunks(text){
    const out=[];
    for(let s of (text.replace(/[*_#]/g,'').trim().match(/[^.!?;\n]+[.!?;]?|\n/g)||[])){
      s=s.trim();while(s.length>260){let n=s.lastIndexOf(' ',260);if(n<80)n=260;out.push(s.slice(0,n));s=s.slice(n).trim();}if(s)out.push(s);
    }return out;
  }
  async speak(text,e,turn){
    const chunks=this.chunks(text);if(!chunks.length)return;
    let next=this.buffer(chunks[0],e).then(v=>({v}),error=>({error}));
    for(let i=0;i<chunks.length;i++){
      const r=await next;if(!this.current(e)||turn!==this.turn)return;if(r.error)throw r.error;
      if(i+1<chunks.length)next=this.buffer(chunks[i+1],e).then(v=>({v}),error=>({error}));
      this.status(this.tr('Speaking','Говорю'));await this.play(r.v,e,turn);
      if(!this.current(e)||turn!==this.turn)return;
    }
  }
  play(buffer,e,turn){
    if(!this.current(e)||turn!==this.turn)return Promise.resolve();
    if(this.source){try{this.source.stop();}catch{}}
    const s=this.context.createBufferSource();s.buffer=buffer;s.connect(this.context.destination);this.source=s;
    return new Promise(resolve=>{s.onended=()=>{if(this.source===s)this.source=null;s.disconnect();resolve();};try{s.start();}catch{if(this.source===s)this.source=null;resolve();}});
  }
  stop(message){
    if(!this.active)return;this.active=false;++this.epoch;this.interrupt();
    clearInterval(this.timer);clearInterval(this.guard);this.stream?.getTracks().forEach(t=>t.stop());
    try{this.dc?.close();this.pc?.close();this.input?.disconnect();}catch{}
    if(this.context)void this.context.close().catch(()=>{});
    this.stream=this.dc=this.pc=this.input=this.context=null;this.commits=[];this.early.clear();
    this.ui.start.hidden=false;this.ui.stop.hidden=true;this.ui.voice.disabled=false;
    this.status(message||this.tr('Conversation ended','Разговор завершён'));
  }
}
window.LUCHLive={
  mount(host){
    const ui={start:document.getElementById('live-start'),stop:document.getElementById('live-stop'),voice:document.getElementById('live-voice'),status:document.getElementById('live-status')};
    const row=document.getElementById('live-controls');if(!row||Object.values(ui).some(x=>!x))return;
    const live=this.instance=new Live(host,ui);let checked='',checking=false;
    async function sync(){
      const x=host.identity();if(!x){row.hidden=true;checked='';live.stop();return;}
      if(live.active&&!host.same(live.identity))live.stop();
      const key=x.subject+':'+x.generation;if(key===checked||checking)return;checking=true;
      try{const r=await host.request('live/status',{},x);if(host.same(x)){row.hidden=!r.available;checked=key;}}catch{row.hidden=true;}finally{checking=false;}
    }
    ui.start.onclick=()=>live.start();ui.stop.onclick=()=>live.stop();
    window.addEventListener('pagehide',()=>live.stop());
    document.addEventListener('visibilitychange',()=>{if(document.hidden)live.stop();else void sync();});
    window.addEventListener('focus',()=>void sync());setInterval(()=>void sync(),1000);void sync();
  },
  stop(){this.instance?.stop();}
};
})();
