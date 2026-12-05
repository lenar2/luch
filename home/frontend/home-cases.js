'use strict';

window.createHomeCases = function(panel, content, request) {
  if (!panel || !content) return null;
  let owner = null;
  let language = 'en';
  let generation = 0;
  let cases = [];
  let selected = null;
  let loaded = false;
  let unavailable = false;
  let loading = false;
  const label = (en, ru) => language === 'ru' ? ru : en;
  const selectedId = () => new URL(location.href).searchParams.get('case');

  function element(tag, text) {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  }

  function button(text, action) {
    const node = element('button', text);
    node.type = 'button';
    node.className = 'button secondary';
    node.addEventListener('click', action);
    return node;
  }

  function select(id) {
    const url = new URL(location.href);
    if (id) url.searchParams.set('case', id);
    else url.searchParams.delete('case');
    history.replaceState(null, '', url);
    load();
  }

  function showEntry(entry, caseId) {
    const article = document.createElement('article');
    article.className = 'case-entry';
    const time = new Date(entry.created_at * 1000);
    const kind = entry.kind === 'search' ? 'LUCH Search' : 'LUCH Decision';
    const stamp = element('p', kind + ' · ' + time.toLocaleDateString(language));
    stamp.className = 'field-note';
    article.append(stamp, element('h4', entry.question));
    const fields = [
      ['options', label('Options', 'Варианты')], ['constraints', label('Constraints', 'Ограничения')],
      ['result', label('Result', 'Результат')], ['choice', label('Your choice', 'Ваш выбор')],
      ['revisit', label('When to reconsider', 'Когда пересмотреть')]
    ];
    for (const [key, title] of fields) {
      if (entry[key]) article.append(element('strong', title), element('p', entry[key]));
    }
    if (entry.sources.length) {
      const list = document.createElement('ul');
      for (const url of entry.sources) {
        const item = document.createElement('li');
        const link = element('a', url);
        link.href = url;
        link.rel = 'noreferrer';
        item.append(link);
        list.append(item);
      }
      article.append(element('strong', label('Sources', 'Источники')), list);
    }
    const url = new URL('/' + entry.kind + '/', location.origin);
    url.search = new URLSearchParams({case: caseId, entry: entry.id, lang: language});
    const resume = element('a', label('Open in ', 'Открыть в ') + kind);
    resume.href = url.href;
    article.append(resume);
    return article;
  }

  function draw() {
    content.replaceChildren();
    panel.hidden = !owner || (!selectedId() && !cases.length && !unavailable);
    if (panel.hidden) return;
    if (loading) {
      const status = element('p', label('Loading…', 'Загрузка…'));
      status.setAttribute('role', 'status');
      content.append(status);
      return;
    }
    if (unavailable) {
      content.append(element('p', label('Could not open saved work.', 'Не удалось открыть сохранённое дело.')),
                     button(label('Try again', 'Повторить'), load));
      if (selectedId()) content.append(button(label('All cases', 'Все дела'), () => select(null)));
      return;
    }
    if (selected) {
      content.append(button(label('All cases', 'Все дела'), () => select(null)), element('h3', selected.title));
      for (const entry of selected.entries) content.append(showEntry(entry, selected.id));
      return;
    }
    const list = document.createElement('ul');
    list.className = 'case-list';
    for (const item of cases) {
      const row = document.createElement('li');
      row.append(button(item.title, () => select(item.id)));
      list.append(row);
    }
    content.append(list);
  }

  async function load() {
    const version = ++generation;
    const id = selectedId();
    selected = null;
    unavailable = false;
    loading = true;
    draw();
    try {
      if (id) {
        const response = await request('cases/' + encodeURIComponent(id));
        if (version !== generation) return;
        selected = response.case;
      } else {
        const response = await request('cases');
        if (version !== generation) return;
        cases = response.cases;
      }
    } catch {
      if (version !== generation) return;
      unavailable = true;
    }
    loading = false;
    loaded = true;
    draw();
  }

  // Includes the session token so stale responses can never paint another account's work.
  function sync(identity, lang) {
    language = lang;
    if (identity !== owner) {
      generation++;
      owner = identity;
      cases = [];
      selected = null;
      unavailable = false;
      loading = false;
      loaded = false;
    }
    if (owner && !loading && !loaded) load();
    else draw();
  }

  window.addEventListener('pageshow', event => { if (event.persisted && owner) load(); });
  return {sync};
};
