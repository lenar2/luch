/* Shared Home dictation: browser speech or existing native WebKit bridge. Never sends a message. */
(() => {
  if (location.pathname !== '/home/' || window.top !== window || window.LUCHVoice) return;
  const ids = ['account-chat-message','agent-input'];
  const native = window.webkit?.messageHandlers?.luchVoice;
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let active = null;
  const tr = (en,ru) => document.documentElement.lang.toLowerCase().startsWith('ru') ? ru : en;
  const context = () => ['account-chat-device','account-chat-thread'].map(id => {
    const s = document.getElementById(id);
    return s ? [s.value,s.selectedOptions[0]?.textContent] : null;
  });
  const eligible = a => a.input.isConnected && !a.input.disabled && !a.input.readOnly &&
    !a.input.closest('[hidden]') && a.input.getClientRects().length > 0 &&
    (a.input.id !== ids[0] || JSON.stringify(context()) === a.context);
  function finish(a, value, error) {
    if (active !== a) return;
    active = null;
    clearTimeout(a.deadline);
    a.button.setAttribute('aria-pressed','false');
    a.button.textContent = '🎙';
    if (error) { a.status.textContent = error; return; }
    if (!eligible(a)) { a.status.textContent = tr('Chat changed; speech was not inserted.','Чат изменился; текст не вставлен.'); return; }
    const spoken = String(value || '').trim();
    if (!spoken) { a.status.textContent = tr('No speech recognized.','Речь не распознана.'); return; }
    const input = a.input, before = input.value;
    const start = input.selectionStart ?? before.length, end = input.selectionEnd ?? start;
    const left = before.slice(0,start), right = before.slice(end);
    const insert = (left && !/\s$/.test(left) ? ' ' : '') + spoken + (right && !/^\s/.test(right) ? ' ' : '');
    if (input.maxLength >= 0 && left.length + insert.length + right.length > input.maxLength) {
      a.status.textContent = tr('Speech exceeds this message limit. Shorten the draft and try again.','Текст превышает лимит сообщения. Сократите черновик.'); return;
    }
    input.setRangeText(insert,start,end,'end');
    input.dispatchEvent(new Event('input',{bubbles:true}));
    a.status.textContent = tr('Speech added to draft.','Речь добавлена в черновик.');
  }
  const transcript = a => (a.final + a.interim).trim();
  function stop(a, cancel=false) {
    if (active !== a || (a.stopping && !cancel)) return;
    a.stopping = true;
    if (cancel) {
      finish(a,'',tr('Recording canceled.','Запись отменена.'));
      try { if(native) native.postMessage({action:'cancel',id:a.id}); else a.recognition?.abort(); } catch {}
      return;
    }
    a.status.textContent = tr('Recognizing…','Распознавание…');
    a.deadline = setTimeout(() => {
      if (active !== a) return;
      const value = transcript(a);
      finish(a,value,value ? '' : tr('Speech recognition timed out.','Распознавание не завершилось.'));
      try { if(native) native.postMessage({action:'cancel',id:a.id}); else a.recognition?.abort(); } catch {}
    },10000);
    try { if(native) native.postMessage({action:'stop',id:a.id}); else if(a.started) a.recognition.stop(); }
    catch { finish(a,'',tr('Could not finish recording.','Не удалось завершить запись.')); }
  }
  function start(input,button,status) {
    if (active) { if (active.input === input) stop(active); return; }
    if (input.disabled || input.readOnly) return;
    if (!native && !Recognition) {
      status.textContent = tr('Speech recognition is unavailable here. Use keyboard dictation or the LUCH iOS app.','Распознавание здесь недоступно. Используйте диктовку клавиатуры или приложение LUCH.'); return;
    }
    const a = {id:crypto.randomUUID(),input,button,status,context:JSON.stringify(context()),stopping:false,final:'',interim:''};
    active = a;
    button.setAttribute('aria-pressed','true'); button.textContent = '■';
    status.textContent = tr('Opening microphone…','Подключение микрофона…');
    const lang = tr('en-US','ru-RU');
    try {
      if (native) { native.postMessage({action:'start',id:a.id,lang}); return; }
      const r = a.recognition = new Recognition();
      r.lang=lang; r.continuous=true; r.interimResults=true;
      r.onstart=()=>{
        if(active!==a) { try { r.abort(); } catch {} return; }
        a.started=true;
        if(a.stopping) { try { r.stop(); } catch { finish(a,'',tr('Could not finish recording.','Не удалось завершить запись.')); } }
        else status.textContent=tr('Listening…','Идёт запись…');
      };
      r.onresult=e=>{
        if(active!==a) return;
        let final='', interim='';
        for(let i=0;i<e.results.length;i++) {
          const s=e.results[i][0]?.transcript || '';
          if(e.results[i].isFinal) final+=s+' '; else interim+=s+' ';
        }
        a.final=final; a.interim=interim;
      };
      r.onerror=e=>finish(a,'',tr('Speech recognition failed: ','Ошибка распознавания: ')+(e.error||'unknown'));
      r.onend=()=>finish(a,transcript(a));
      r.start();
    } catch { finish(a,'',tr('Could not start microphone. Check microphone permissions.','Не удалось включить микрофон. Проверьте разрешение.')); }
  }
  window.LUCHVoice = {receive(id,state,value) {
    const a=active; if(!native || !a || a.id!==id) return;
    if(state==='listening' && !a.stopping) a.status.textContent=tr('Listening…','Идёт запись…');
    else if(state==='result') finish(a,value);
    else if(state==='error') finish(a,'',value || tr('Recording failed.','Ошибка записи.'));
  }};
  function install(id) {
    const input=document.getElementById(id);
    if(!input || input.dataset.luchVoice) return;
    input.dataset.luchVoice='1';
    const row=document.createElement('div'); row.className='luch-voice-row';
    const button=document.createElement('button'); button.type='button'; button.className='luch-voice-button';
    button.id=input.id+'-voice'; button.textContent='🎙'; button.setAttribute('aria-pressed','false');
    const status=document.createElement('span'); status.id=input.id+'-voice-status'; status.className='luch-voice-status'; status.setAttribute('role','status');
    input.before(row); row.append(input,button); row.after(status);
    button.addEventListener('click',()=>start(input,button,status));
    const sync=()=>{
      const disabled=input.disabled || input.readOnly;
      if(button.disabled!==disabled) button.disabled=disabled;
      const label=tr('Record voice','Записать голос');
      if(button.getAttribute('aria-label')!==label) {button.setAttribute('aria-label',label);button.title=label;}
      if(active?.input===input && !eligible(active)) stop(active,true);
    };
    new MutationObserver(sync).observe(input,{attributes:true,attributeFilter:['disabled','readonly']});
    new MutationObserver(sync).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    document.addEventListener('change',sync); document.addEventListener('click',sync); sync();
  }
  ids.forEach(install);
  window.addEventListener('pagehide',()=>{if(active)stop(active,true);});
})();
