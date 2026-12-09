'use strict';
window.createHomeRecoveryTasks = function(request, translate, identity, workspace) {
  const panel = document.getElementById('core-task-panel');
  if (!panel) return null;
  const element = name => document.getElementById('core-task-' + name);
  const showIntent = text => text.replace(/^(?:create a checklist|собери чек-лист):?[ \t]*\n/iu, '');
  const labels = {
    SAVED: ['Saved in Home', 'Сохранено в Home'],
    ACCEPTED: ['Accepted by CORE', 'Принято CORE'],
    PENDING: ['In progress', 'Выполняется'],
    WAITING_INPUT: ['Your response is needed', 'Требуется ваш ответ'],
    VERIFIED: ['Result verified', 'Результат подтверждён'],
    REJECTED: ['Could not complete the task', 'Не удалось выполнить задачу'],
    UNCONFIRMED: ['Checking submission', 'Проверяем отправку'],
  };
  let session, scope, timer, generation = 0, pending, inProgress = false, snapshot;
  let grantForm, grantTask, acceptedGrant;
  let historyProblem = false;
  let detail = null, detailKey = null, detailBusy = false, detailProblem = false, detailEpoch = 0, detailTimer;
  const lines = element('lines');
  const draftKey = () => 'luch.home.task-draft.v1.' + scope;
  function saveDraft() {
    if (!scope) return;
    try {
      if (lines.value) sessionStorage.setItem(draftKey(), lines.value);
      else sessionStorage.removeItem(draftKey());
    } catch {}
  }
  function restoreDraft() {
    try { lines.value = sessionStorage.getItem(draftKey()) || ''; } catch { lines.value = ''; }
  }
  lines.addEventListener('input', () => {
    saveDraft();
    element('submit').disabled = !scope || inProgress || !!pending || !snapshot?.available || !lines.value.trim();
  });
  // Persist unacknowledged intents across tabs, not just reloads of one tab.
  // One key per account scope and intent prevents concurrent tabs overwriting
  // each other. The server already deduplicates (scope,id).
  const prefix = () => 'luch.home.recovery.' + scope + '.';
  const legacyKey = () => 'luch.home.recovery.' + scope;
  const intentKey = value => prefix() + value.id;
  function storage(kind) {
    try { return window[kind]; } catch { return null; }
  }
  function valid(value) {
    return value && value.scope === scope && typeof value.id === 'string' &&
      /^[a-f0-9-]{36}$/i.test(value.id) && typeof value.text === 'string';
  }
  function read(box, key) {
    try { const v = JSON.parse(box?.getItem(key) || 'null'); return valid(v) ? v : null; }
    catch { return null; }
  }
  function remember(value) {
    for (const kind of ['localStorage','sessionStorage']) {
      try {
        const box = storage(kind);
        if (!box) continue;
        box.setItem(intentKey(value), JSON.stringify(value));
        return true;
      } catch {}
    }
    return false;
  }
  function remove(value) {
    if (!valid(value)) return;
    for (const kind of ['localStorage','sessionStorage']) {
      const box = storage(kind);
      try {
        if (read(box, intentKey(value))?.id === value.id) box.removeItem(intentKey(value));
        if (read(box, legacyKey())?.id === value.id) box.removeItem(legacyKey());
      } catch {}
    }
  }
  function savedPending() {
    if (!scope) return null;
    const legacy = read(storage('sessionStorage'), legacyKey());
    if (legacy && remember(legacy)) {
      try { storage('sessionStorage').removeItem(legacyKey()); } catch {}
    }
    for (const kind of ['localStorage','sessionStorage']) {
      const box = storage(kind);
      try {
        const keys = [];
        for (let i=0; i<box.length; i++) {
          const key = box.key(i);
          if (key?.startsWith(prefix())) keys.push(key);
        }
        for (const key of keys.sort()) {
          const value = read(box,key);
          if (value && key === intentKey(value)) return value;
        }
      } catch {}
    }
    return legacy;
  }
  function store(value) {
    if (value) {
      pending = value;
      remember(value);
    } else {
      remove(pending);
      pending = null;
    }
  }

  function current(epoch) { return epoch === generation && identity() === session; }
  function closeGrant() {
    if (grantForm) {
      grantForm.querySelector('input').value = '';
      grantForm.remove();
    }
    grantForm = grantTask = null;
  }
  function connectIssueRepo(task) {
    closeGrant();
    const epoch = generation, owner = scope, {id,github_repo:repo} = task;
    const form = document.createElement('form');
    const heading = document.createElement('p');
    heading.textContent = translate('Connect GitHub Issues for ', 'Подключение GitHub Issues для ') + repo;
    const link = document.createElement('a');
    const url = new URL('https://github.com/settings/personal-access-tokens/new');
    url.search = new URLSearchParams({name:'LUCH Home Issues',target_name:repo.split('/')[0],issues:'write',expires_in:'1'}).toString();
    link.href = url.href;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = translate('Create a token on GitHub', 'Создать токен на GitHub');
    const hint = document.createElement('p');
    hint.textContent = translate('Select only this repository and grant Issues read and write access. Home uses this token for your current CORE session.',
      'Выберите только этот репозиторий и доступ Issues на чтение и запись. Home использует токен в текущем сеансе CORE.');
    const label = document.createElement('label');
    label.textContent = translate('Fine-grained GitHub token', 'Токен GitHub для выбранного репозитория');
    const field = document.createElement('input');
    field.type = 'password';
    field.autocomplete = 'off';
    field.required = true;
    label.append(field);
    const submit = document.createElement('button');
    submit.type = 'submit';
    submit.textContent = translate('Connect and continue', 'Подключить и продолжить');
    const cancel = document.createElement('button');
    cancel.type = 'button';
    cancel.textContent = translate('Cancel', 'Отмена');
    cancel.addEventListener('click',closeGrant);
    const feedback = document.createElement('p');
    feedback.setAttribute('role','status');
    form.append(heading,link,hint,label,submit,cancel,feedback);
    const valid = () => current(epoch) && scope === owner && workspace.selected() === id && grantForm === form;
    form.addEventListener('submit',async event=>{
      event.preventDefault();
      if (!valid() || submit.disabled) return;
      const token = field.value.trim();
      if (!token) return;
      submit.disabled = true;
      field.value = '';
      try {
        await request('integrations/github/issues/connect',{repo,token});
        if (valid()) {
          acceptedGrant = grantTask;
          closeGrant();
          render();
          if (needsExactDetail(id)) void loadDetail(id, {refresh:true, supersede:true});
          else progress();
        }
      } catch (e) {
        if (valid()) feedback.textContent = e.message;
      } finally { submit.disabled = false; }
    });
    grantForm = form;
    grantTask = {id,repo,scope:owner};
    document.getElementById('workspace-task-action').append(form);
    field.focus();
  }
  function needsProgress(task) {
    return Boolean(task) && (!['VERIFIED','REJECTED'].includes(task.state) ||
      (task.state === 'VERIFIED' && task.delivery === 'self_telegram' &&
       [null, undefined, 'pending', 'sending'].includes(task.delivery_state)));
  }
  function needsExactDetail(id) {
    return Boolean(id && scope && snapshot?.workspace_history && !snapshot.tasks.some(task=>task.id===id));
  }
  function resetDetail() {
    clearTimeout(detailTimer);
    detailKey=detail=null; detailBusy=detailProblem=false; detailEpoch++;
  }
  async function loadDetail(id, {refresh=false, supersede=false} = {}) {
    if (!needsExactDetail(id)) return;
    if (id===detailKey && ((!supersede && detailBusy) || !refresh)) return;
    clearTimeout(detailTimer);
    if (id!==detailKey) detail = null;
    detailKey = id;
    detailBusy = true; detailProblem = false;
    const epoch = generation, sequence = ++detailEpoch, owner = scope;
    const stillCurrent = () => current(epoch) && scope === owner && sequence === detailEpoch && workspace.selected() === id;
    let delay = 4000;
    try {
      const data = await request('core/tasks/history',{view:'workspace-task',id});
      if (!stillCurrent()) return;
      if (data.scope!==owner || (data.task && data.task.id!==id)) {
        detail = null;
        detailProblem = true;
        return;
      }
      detail = data.task || null;
    } catch (error) {
      if (!stillCurrent()) return;
      if (error.status===401 || error.status===403) detail = null;
      detailProblem = true;
      delay = 10000;
    } finally {
      if (stillCurrent()) {
        detailBusy = false;
        render();
        if(needsProgress(detail) && stillCurrent()){
          detailTimer = setTimeout(()=>void loadDetail(id,{refresh:true}),delay);
        }
      }
    }
  }

  function render() {
    const selected = workspace.selected();
    if (detailKey && (detailKey!==selected || !needsExactDetail(selected))) resetDetail();
    void loadDetail(selected);
    panel.hidden = !session || Boolean(selected);
    element('title').textContent = translate('New task', 'Новая задача');
    element('label').textContent = translate('Describe your task', 'Опишите задачу');
    lines.placeholder = translate('Describe your task', 'Опишите задачу');
    element('submit').textContent = translate('Start task', 'Запустить задачу');
    element('note').textContent = snapshot?.available
      ? translate('Your result will be saved here, even if you leave Home.', 'Результат сохранится здесь, даже если вы закроете Home.')
      : '';
    element('submit').disabled = !scope || inProgress || !!pending || !snapshot?.available || !lines.value.trim();
    lines.disabled = !session || (!!scope && !snapshot?.available) || !!pending;
    workspace.update(snapshot, pending, historyProblem
      ? translate('Task history could not be refreshed.', 'Не удалось обновить историю задач.') : '', Boolean(session), detail);
    const list = element('list');
    list.replaceChildren();
    let task = selected && (snapshot?.tasks?.find(item => item.id === selected) || (detail?.id === selected ? detail : null));
    if (grantTask && (!task?.github_connection_required || task.id!==grantTask.id ||
        task.github_repo!==grantTask.repo || scope!==grantTask.scope)) closeGrant();
    if (acceptedGrant && (acceptedGrant.id!==selected || acceptedGrant.scope!==scope ||
        !task?.github_connection_required || task.github_repo!==acceptedGrant.repo)) acceptedGrant=null;
    if (!selected) return;
    if (detailProblem && needsExactDetail(selected)) {
      const retry=document.createElement('button');
      retry.type='button';retry.className='button secondary';
      retry.textContent=translate('Check saved result','Проверить сохранённый результат');
      retry.addEventListener('click',()=>void loadDetail(selected,{refresh:true}));
      list.append(retry);
    }
    if (!task && pending?.id === selected) task = {id:selected, intent:pending.text, state:'UNCONFIRMED'};
    if (!task) {
      const message = document.createElement('p');
      message.textContent = !session
        ? translate('Connect your LUCH account to open this task.', 'Подключите аккаунт LUCH, чтобы открыть задачу.')
        : detailBusy ? translate('Loading task…', 'Загружаем задачу…')
        : detailProblem ? translate('Could not refresh this task.', 'Не удалось обновить задачу.')
        : snapshot ? translate('This task is unavailable in your history.', 'Эта задача недоступна в вашей истории.')
        : historyProblem ? translate('Task history is unavailable. Try again from the sidebar.', 'История задач недоступна. Повторите попытку в боковой панели.')
        : translate('Loading task…', 'Загружаем задачу…');
      list.append(message);
      return;
    }
      const row = document.createElement('article');
      row.className = 'agent-history-row';
      const status = document.createElement('strong');
      let stateLabel = translate(...(labels[task.state] || ['Status unavailable','Статус недоступен']));
      if (task.workflow_kind === 'github_issue') {
        if (task.state !== 'REJECTED' && (task.delivery_activity || task.state === 'VERIFIED')) {
          stateLabel = translate('GitHub issue created', 'Задача GitHub создана');
        } else if (task.state === 'WAITING_INPUT') {
          stateLabel = translate('Checking GitHub', 'Проверяем задачу в GitHub');
        }
      } else if ((task.state === 'VERIFIED' || task.delivery_activity) && task.delivery === 'self_telegram') {
        stateLabel = translate('Checklist ready', 'Чек-лист готов');
      }
      status.textContent = stateLabel + (task.created ? ' · ' + new Date(task.created * 1000).toLocaleString(document.documentElement.lang) : '');
      row.append(status);
      const issueLink = task.workflow_kind === 'github_issue' && typeof task.result === 'string' &&
        /^https:\/\/github\.com\/[A-Za-z0-9-]+\/[A-Za-z0-9_.-]+\/issues\/[1-9][0-9]*$/.test(task.result);
      const content = document.createElement(issueLink ? 'a' : 'pre');
      content.textContent = task.result || '';
      if (issueLink) content.href = task.result;
      if (task.result) row.append(content);
      if (task.state !== 'UNCONFIRMED' && task.id === selected) {
        const reference = document.createElement('p'), link = document.createElement('a'), id = document.createElement('code');
        const url = new URL('/home/', location.origin);
        url.searchParams.set('lang', document.documentElement.lang === 'ru' ? 'ru' : 'en');
        url.hash = 'task=' + task.id;
        reference.className = 'field-note';
        link.href = url.href;
        id.textContent = task.id;
        link.append(id);
        reference.append(translate('Task ID ', 'ID задачи '), link);
        row.append(reference);
      }
      if (acceptedGrant) {
        const checking=document.createElement('p');
        checking.textContent=translate('Checking your saved GitHub task…','Проверяем сохранённую задачу GitHub…');
        row.append(checking);
      } else if (task.github_repo && task.github_connection_required) {
        const connect = document.createElement('button');
        connect.type = 'button';
        connect.textContent = translate('Connect GitHub Issues', 'Подключить GitHub Issues');
        connect.addEventListener('click',()=>connectIssueRepo(task));
        row.append(connect);
      }
      if (task.delivery === 'self_telegram' && task.state !== 'REJECTED') {
        const delivery = document.createElement('p');
        delivery.textContent = deliveryText(task);
        row.append(delivery);
      }
      const requestDetail = document.createElement('details'), requestLabel = document.createElement('summary');
      const requestText = document.createElement('pre');
      requestDetail.className = 'workspace-original-request';
      requestLabel.textContent = translate('Original request', 'Исходный запрос');
      requestText.textContent = showIntent(task.intent);
      requestDetail.append(requestLabel,requestText);
      row.append(requestDetail);
      list.append(row);
  }

  function deliveryText(task) {
    switch (task.delivery_state) {
      case 'delivered':
        return translate('Sent to your Telegram', 'Отправлено в ваш Telegram') +
          (task.telegram_message_id ? ' · №' + task.telegram_message_id : '');
      case 'sending':
        return translate('Sending to your Telegram…', 'Отправляем в ваш Telegram…');
      case 'unknown':
        if (task.delivery_activity && typeof task.result === 'string' && task.result.length > 0 && task.result.length <= 4096) {
          return translate('Delivery is unconfirmed. Open the original message from @LuchAgentBot and tap “Confirm receipt”.',
            'Доставка пока не подтверждена. Откройте исходное сообщение в чате с @LuchAgentBot и нажмите «Подтвердить получение».');
        }
        return translate('Telegram has not confirmed delivery. Check your conversation with @LuchAgentBot.',
          'Telegram не подтвердил доставку. Проверьте переписку с @LuchAgentBot.');
      case 'unlinked':
        return translate('Delivery unavailable. Link this LUCH account in @LuchAgentBot.',
          'Доставка недоступна. Подключите этот аккаунт LUCH в @LuchAgentBot.');
      case 'revoked':
        return translate('Telegram delivery stopped because the account connection changed.',
          'Доставка в Telegram остановлена после изменения подключения аккаунта.');
      case 'failed':
        return translate('Could not deliver to Telegram.', 'Не удалось доставить в Telegram.');
      default:
        return task.state === 'VERIFIED' || task.delivery_activity ? translate('Waiting for Telegram delivery', 'Ожидает отправки в Telegram') :
          translate('Telegram delivery requested', 'Запрошена доставка в Telegram');
    }
  }

  function schedule(delay, epoch) {
    clearTimeout(timer);
    timer = setTimeout(() => { if (current(epoch)) progress(); }, delay);
  }
  async function progress() {
    if (inProgress || !session || identity() !== session) return;
    const epoch = generation;
    inProgress = true;
    try {
      const data = await request('core/tasks/history', {});
      if (!current(epoch)) return;
      historyProblem = false;
      if (scope !== data.scope) {
        const initialText = !scope ? lines.value : '';
        if (scope) saveDraft();
        resetDetail();acceptedGrant=null;
        scope = data.scope;
        restoreDraft();
        if (initialText) { lines.value = initialText; saveDraft(); }
        pending = savedPending();
      }
      snapshot = data;
      if (!pending) pending = savedPending();
      if (pending) {
        const intent = pending;
        const existing = data.tasks.find(task => task.id === intent.id);
        if (existing && existing.intent !== intent.text) {
          const conflict = new Error('Task identifier belongs to a different request.');
          conflict.status = 409;
          throw conflict;
        }
        if (!existing) {
          const accepted = await request('core/tasks/submit', intent);
          if (!current(epoch)) return;
          if (!accepted?.ok || accepted.id !== intent.id || accepted.scope !== intent.scope) {
            throw new Error('Unconfirmed task receipt');
          }
        }
        if (!existing) snapshot = {...data,tasks:[{id:intent.id,intent:intent.text,state:'SAVED'}, ...data.tasks]};
        store(null);
        lines.value = '';
        saveDraft();
        if (!workspace.selected() || workspace.selected() === intent.id) workspace.openTask(intent.id);
        schedule(700, epoch);
      } else if (data.tasks.some(needsProgress)) {
        schedule(4000, epoch);
      }
      element('status').textContent = data.available ? '' : translate('Reconnect your Core account to refresh available tasks.',
                                                                     'Переподключите аккаунт CORE, чтобы обновить доступные задачи.');
    } catch (error) {
      if (!current(epoch)) return;
      if ([400,409].includes(error.status) && pending) {
        const id = pending.id;
        lines.value = showIntent(pending.text);
        saveDraft();
        store(null);
        if (workspace.selected() === id) workspace.openTask(null);
      }
      historyProblem = true;
      if ([401,403].includes(error.status)) {
        snapshot = null;
        resetDetail();acceptedGrant=null;
        scope = null;
        pending = null;
        element('lines').value = '';
        element('status').textContent = translate('Reconnect your account to resume.', 'Для продолжения переподключите аккаунт.');
      } else if ([400,409].includes(error.status)) {
        element('status').textContent = translate('Review the items and try again.', 'Проверьте пункты и повторите отправку.');
      } else {
        element('status').textContent = translate('Waiting for a connection…', 'Ожидаем подключения…');
        schedule(10000, epoch);
      }
    } finally {
      if (current(epoch)) { inProgress = false; render(); }
    }
  }

  element('form').addEventListener('submit', event => {
    event.preventDefault();
    const lines = element('lines').value.trim();
    if (!lines || !scope || !session || pending || inProgress) return;
    const text = lines;
    if (new TextEncoder().encode(text).length > 4096) {
      element('status').textContent = translate('Shorten the items to fit 4096 UTF-8 bytes.',
                                               'Сократите пункты до 4096 байт UTF-8.');
      return;
    }
    store({id:crypto.randomUUID(), scope, text});
    render();
    progress();
  });
  window.addEventListener('online', progress);
  window.addEventListener('focus', () => { progress(); void loadDetail(workspace.selected(),{refresh:true}); });
  window.addEventListener('storage', event => {
    if (scope && event.key?.startsWith(prefix())) progress();
  });
  return {refresh:()=>{progress();void loadDetail(workspace.selected(),{refresh:true});}, repaint:render, sync(view) {
    const key = view?.session_ready ? identity() : null;
    if (key !== session) {
      closeGrant();
      clearTimeout(timer);
      generation++;
      session = key;
      scope = null;
      pending = null;
      snapshot = null;
      resetDetail();acceptedGrant=null;
      historyProblem = false;
      inProgress = false;
      element('status').textContent = '';
      element('lines').value = '';
      if (key) progress();
    }
    panel.hidden = !key;
    render();
  }};
};
