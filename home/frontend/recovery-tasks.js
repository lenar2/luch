'use strict';
window.createHomeRecoveryTasks = function(request, translate, identity) {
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
    REJECTED: ['Request declined', 'Запрос отклонён'],
  };
  let session, scope, timer, generation = 0, pending, inProgress = false, snapshot;
  let grantForm;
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
    if (grantForm) grantForm.remove();
    grantForm = null;
  }
  function connectIssueRepo(repo) {
    closeGrant();
    const epoch = generation;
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
    form.addEventListener('submit',async event=>{
      event.preventDefault();
      if (!current(epoch) || grantForm !== form || submit.disabled) return;
      submit.disabled = true;
      const token = field.value.trim();
      field.value = '';
      try {
        await request('integrations/github/issues/connect',{repo,token});
        if (current(epoch) && grantForm === form) {
          closeGrant();
          progress();
        }
      } catch (e) {
        if (current(epoch) && grantForm === form) feedback.textContent = e.message;
      } finally { submit.disabled = false; }
    });
    grantForm = form;
    panel.append(form);
    field.focus();
  }
  function render() {
    element('title').textContent = translate('CORE tasks', 'Поручения CORE');
    element('label').textContent = translate('Describe a checklist, or ask to create a GitHub issue and send its link to your Telegram. Include the repository and issue title. For a custom workflow, begin with “Run workflow” on its own line.',
                                             'Опишите чек-лист или попросите создать задачу в GitHub и прислать ссылку в ваш Telegram. Укажите репозиторий и название задачи. Для произвольного сценария начните со строки «Выполни поручение».');
    element('submit').textContent = translate('Run task', 'Выполнить');
    element('note').textContent = translate('Your result will appear here, even if you close Home after saving the task.',
                                               'После сохранения задачи можно закрыть Home. Результат появится здесь.');
    element('submit').disabled = !scope || inProgress || !!pending || !snapshot?.available;
    element('lines').disabled = !scope || !snapshot?.available || !!pending;
    const list = element('list');
    list.replaceChildren();
    for (const task of snapshot?.tasks || []) {
      const row = document.createElement('article');
      row.className = 'agent-history-row';
      const status = document.createElement('strong');
      let stateLabel = translate(...labels[task.state]);
      if (task.workflow_kind === 'github_issue') {
        if (task.state !== 'REJECTED' && (task.delivery_activity || task.state === 'VERIFIED')) {
          stateLabel = translate('GitHub issue created', 'Задача GitHub создана');
        } else if (task.state === 'WAITING_INPUT') {
          stateLabel = translate('Checking GitHub', 'Проверяем задачу в GitHub');
        }
      } else if ((task.state === 'VERIFIED' || task.delivery_activity) && task.delivery === 'self_telegram') {
        stateLabel = translate('Checklist ready', 'Чек-лист готов');
      }
      status.textContent = stateLabel + ' · ' + new Date(task.created * 1000).toLocaleString();
      const issueLink = task.workflow_kind === 'github_issue' && typeof task.result === 'string' &&
        /^https:\/\/github\.com\/[A-Za-z0-9-]+\/[A-Za-z0-9_.-]+\/issues\/[1-9][0-9]*$/.test(task.result);
      const content = document.createElement(issueLink ? 'a' : 'pre');
      content.textContent = task.result || showIntent(task.intent);
      if (issueLink) content.href = task.result;
      row.append(status, content);
      if (task.github_repo && task.github_connection_required) {
        const connect = document.createElement('button');
        connect.type = 'button';
        connect.textContent = translate('Connect GitHub Issues', 'Подключить GitHub Issues');
        connect.addEventListener('click',()=>connectIssueRepo(task.github_repo));
        row.append(connect);
      }
      if (task.delivery === 'self_telegram' && task.state !== 'REJECTED') {
        const delivery = document.createElement('p');
        delivery.textContent = deliveryText(task);
        row.append(delivery);
      }
      list.append(row);
    }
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
      if (scope !== data.scope) {
        scope = data.scope;
        pending = null;
        element('lines').value = '';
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
        store(null);
        element('lines').value = '';
        schedule(700, epoch);
      } else if (data.tasks.some(t => !['VERIFIED','REJECTED'].includes(t.state) ||
                 (t.state === 'VERIFIED' && t.delivery === 'self_telegram' &&
                  [null, undefined, 'pending', 'sending'].includes(t.delivery_state)))) {
        schedule(4000, epoch);
      }
      element('status').textContent = data.available ? '' : translate('Reconnect your Core account to refresh available tasks.',
                                                                     'Переподключите аккаунт CORE, чтобы обновить доступные задачи.');
    } catch (error) {
      if (!current(epoch)) return;
      if ([400,409].includes(error.status) && pending) {
        element('lines').value = showIntent(pending.text);
        store(null);
      }
      if ([401,403].includes(error.status)) {
        snapshot = null;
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
  window.addEventListener('focus', progress);
  window.addEventListener('storage', event => {
    if (scope && event.key?.startsWith(prefix())) progress();
  });
  return {sync(view) {
    const key = view?.session_ready ? identity() : null;
    if (key !== session) {
      closeGrant();
      clearTimeout(timer);
      generation++;
      session = key;
      scope = null;
      pending = null;
      snapshot = null;
      inProgress = false;
      element('status').textContent = '';
      element('lines').value = '';
      if (key) progress();
    }
    panel.hidden = !key;
    render();
  }};
};
