export function enableCaseSave({tr, lang, caseId, json, snapshot, onSaved}) {
  const section = document.getElementById("luch-save-case");
  const el = (tag, text = "") => {
    const node = document.createElement(tag);
    node.textContent = text;
    return node;
  };
  const details = el("details");
  details.append(el("summary", tr("Save to a case", "Сохранить в дело")));
  const form = el("form");
  form.className = "luch-case-form";
  const message = el("p");
  message.setAttribute("role", "status");
  details.append(form, message);
  section.append(details);
  section.hidden = false;

  let confirmedBody;
  let confirmedLink;
  let lastBody;
  let requestId;
  let loading = false;
  let opened = false;
  function retry(text) {
    const button = el("button", text);
    button.className = "luch-action";
    button.type = "button";
    button.onclick = load;
    form.append(button);
  }
  function requireSignIn() {
    form.replaceChildren();
    const link = el("a", tr("Sign in to Home ↗", "Войти в Home ↗"));
    link.href = "/home/?lang=" + lang;
    link.target = "_blank";
    link.rel = "noopener";
    form.append(link);
    message.textContent = tr("Sign in in the new tab, then return here. Your draft stays on this page.",
      "Войдите в новой вкладке и вернитесь сюда. Черновик останется на этой странице.");
    retry(tr("Continue after sign-in", "Продолжить после входа"));
  }
  async function load() {
    if (loading) return;
    loading = true;
    form.replaceChildren();
    message.textContent = tr("Opening your cases…", "Открываем ваши дела…");
    try {
      const state = await json("/home/api/state");
      if (!state.authenticated || !state.csrf) return requireSignIn();
      const data = await json("/home/api/cases");
      if (!Array.isArray(data.cases)) throw new Error();
      const select = el("select");
      const label = el("label", tr("Case", "Дело"));
      label.append(select);
      for (const item of data.cases) {
        const option = el("option", item.title);
        option.value = item.id;
        select.append(option);
      }
      const create = el("option", tr("Create a case…", "Новое дело…"));
      create.value = "";
      select.append(create);
      select.value = data.cases.some(item => item.id === caseId) ? caseId : "";
      const title = el("input");
      title.maxLength = 160;
      title.name = "title";
      const titleLabel = el("label", tr("Case name", "Название дела"));
      titleLabel.append(title);
      const save = el("button", tr("Save", "Сохранить"));
      save.type = "submit";
      save.className = "luch-action";
      function updateTitle() {
        titleLabel.hidden = Boolean(select.value);
        title.required = !select.value;
      }
      select.onchange = updateTitle;
      updateTitle();
      form.replaceChildren(label, titleLabel, save);
      message.textContent = "";
      form.onsubmit = async event => {
        event.preventDefault();
        if (save.disabled) return;
        const entry = snapshot();
        if (!entry.question) {
          message.textContent = tr("Enter a question first.", "Сначала введите вопрос.");
          return;
        }
        const target = select.value ? {case_id: select.value} : {title: title.value.trim()};
        if (!select.value && !target.title) { title.focus(); return; }
        const body = JSON.stringify({...target, entry});
        if (body === confirmedBody) {
          message.replaceChildren(tr("Saved. ", "Сохранено. "), confirmedLink);
          return;
        }
        if (body !== lastBody) {
          requestId = crypto.randomUUID();
          lastBody = body;
        }
        save.disabled = true;
        message.textContent = tr("Saving…", "Сохраняем…");
        try {
          const result = await json("/home/api/cases/save", {
            method: "POST",
            headers: {"Content-Type": "application/json", "X-LUCH-CSRF": state.csrf},
            body: JSON.stringify({...target, entry, request_id: requestId})
          });
          if (!result.case_id || !result.entry_id) throw new Error();
          const url = new URL("/home/", location.origin);
          url.searchParams.set("lang", lang);
          url.searchParams.set("case", result.case_id);
          const link = el("a", tr("Open case in Home", "Открыть дело в Home"));
          link.href = url;
          onSaved(result.case_id);
          confirmedLink = link;
          confirmedBody = JSON.stringify({case_id: result.case_id, entry});
          message.replaceChildren(tr("Saved. ", "Сохранено. "), link);
          if (!select.value) {
            const item = el("option", target.title);
            item.value = result.case_id;
            select.prepend(item);
            select.value = result.case_id;
            updateTitle();
          }
        } catch (error) {
          if (error.status === 401 || error.status === 403) return requireSignIn();
          message.textContent = tr("Save could not be confirmed. You can retry.", "Сохранение не подтверждено. Можно повторить.");
        } finally { save.disabled = false; }
      };
    } catch (error) {
      if (error.status === 401 || error.status === 403) return requireSignIn();
      message.textContent = tr("Your cases could not be loaded.", "Не удалось загрузить ваши дела.");
      retry(tr("Try again", "Попробовать ещё раз"));
    } finally { loading = false; }
  }
  details.addEventListener("toggle", () => {
    if (details.open && !opened) { opened = true; load(); }
  });
}
