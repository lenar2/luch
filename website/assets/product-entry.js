(() => {
  "use strict";
  const params = new URLSearchParams(location.search);
  const page = document.querySelector(".luch-page");
  const validLocale = value => ["en", "ru"].includes(value) ? value : null;
  let preferred;
  try { preferred = validLocale(localStorage.getItem("luch.website.language")); } catch {}
  const lang = validLocale(params.get("lang")) || (page && preferred) || validLocale(document.documentElement.lang) || "en";
  const tr = (en, ru) => lang === "ru" ? ru : en;
  const get = id => document.getElementById(id);
  const urlFor = name => new URL("/" + name + "/?lang=" + lang, location.origin);

  function sourceUrl(value) {
    try {
      const url = new URL(value);
      if (["http:", "https:"].includes(url.protocol) && !url.username && !url.password) return url.href;
    } catch {}
    return null;
  }

  function address(value) {
    if (/^https?:\/\//i.test(value)) return sourceUrl(value);
    if (/^(?:[\p{L}\p{N}-]+\.)+[\p{L}\p{N}-]+(?::\d+)?(?:[/?#][^\s]*)?$/u.test(value)) return sourceUrl("https://" + value);
    return null;
  }

  function browserUrl(value) {
    const url = urlFor("home");
    if (value) url.searchParams.set("url", value);
    url.hash = "browser";
    return url;
  }

  for (const form of document.querySelectorAll("[data-luch-query]")) {
    form.elements.lang.value = lang;
    form.addEventListener("submit", event => {
      event.preventDefault();
      const query = form.elements.q.value.trim();
      if (!query) return;
      const url = address(query);
      if (url) return location.assign(browserUrl(url));
      const target = urlFor("search");
      target.searchParams.set("q", query);
      location.assign(target);
    });
  }
  for (const link of document.querySelectorAll("[data-luch-browser]")) link.href = browserUrl();
  if (!page) return;

  document.documentElement.lang = lang;
  document.querySelector(".luch-mark").href = "/" + lang + "/";
  for (const link of document.querySelectorAll(".luch-top nav a")) {
    const url = new URL(link.href);
    url.searchParams.set("lang", lang);
    link.href = url;
  }
  if (lang === "ru") {
    for (const element of document.querySelectorAll("[data-ru]")) element.textContent = element.dataset.ru;
    for (const input of document.querySelectorAll("[data-ru-placeholder]")) {
      input.placeholder = input.dataset.ruPlaceholder;
      input.setAttribute("aria-label", input.placeholder);
    }
  }

  const status = get("luch-status");
  let caseId = params.get("case");
  const entryId = params.get("entry");
  const decision = get("luch-decision-form");
  const kind = decision ? "decision" : "search";
  const selected = new Set();
  let question = "";
  let receipt = null;

  async function json(url, options = {}) {
    const response = await fetch(url, {
      credentials: "same-origin", cache: "no-store", signal: AbortSignal.timeout(30000),
      ...options, headers: {Accept: "application/json", ...options.headers}
    });
    if (!response.ok || !response.headers.get("content-type")?.includes("application/json")) {
      throw Object.assign(new Error("Request failed"), {status: response.status});
    }
    return response.json();
  }

  const post = (url, data) => json(url, {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)
  });

  function node(tag, text) {
    const element = document.createElement(tag);
    element.textContent = text;
    return element;
  }

  function updateCompare() {
    const url = urlFor("decision");
    url.searchParams.set("q", question);
    for (const source of selected) url.searchParams.append("source", source);
    if (caseId) url.searchParams.set("case", caseId);
    get("luch-compare").href = url;
  }

  function renderSource(item, checked = false) {
    const url = sourceUrl(item.url);
    if (!url) return;
    const article = node("article", "");
    article.className = "luch-result";
    const title = node("h2", "");
    const link = node("a", item.title || url);
    link.href = browserUrl(url);
    title.append(link);
    article.append(node("small", url), title);
    if (item.snippet) article.append(node("p", item.snippet));
    if (item.uncertainty) article.append(node("p", item.uncertainty));
    const label = node("label", "");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = checked;
    if (checked) selected.add(url);
    box.addEventListener("change", () => {
      if (box.checked) selected.add(url);
      else selected.delete(url);
      updateCompare();
    });
    label.append(box, tr("Keep this source", "Выбрать источник"));
    article.append(label);
    get("luch-results").append(article);
  }

  function decisionInput() {
    const fields = decision.elements;
    return {
      question: fields.question.value.trim(),
      options: fields.options.value.trim(),
      constraints: fields.constraints.value.trim(),
      sources: fields.sources.value.split("\n").map(line => sourceUrl(line.trim())).filter(Boolean)
    };
  }

  function snapshot() {
    if (!decision) return {kind, question, sources: [...selected]};
    const input = decisionInput();
    const matching = receipt?.signature === JSON.stringify(input) ? receipt : null;
    return {
      kind, ...input, run_id: matching?.run_id || "", result: matching?.result || "",
      choice: page.querySelector('[name="choice"]').value.trim(),
      revisit: page.querySelector('[name="revisit"]').value.trim()
    };
  }

  function displayReceipt(input, runId, result) {
    receipt = {signature: JSON.stringify(input), run_id: runId, result};
    get("luch-decision-output").textContent = result || "";
  }

  if (decision) {
    const comparison = get("luch-comparison");
    get("luch-review").addEventListener("click", () => {
      if (!decision.reportValidity()) return;
      const input = decisionInput();
      const options = [...new Set(input.options.split("\n").map(line => line.trim()).filter(Boolean))];
      if (!options.length) {
        decision.elements.options.focus();
        status.textContent = tr("Enter the options you want to compare.", "Введите варианты, которые хотите сравнить.");
        return;
      }
      comparison.replaceChildren(node("h2", input.question));
      if (input.constraints) comparison.append(node("p", input.constraints));
      const choices = node("ul", "");
      for (const option of options) {
        const item = node("li", "");
        const button = node("button", option);
        button.type = "button";
        button.className = "luch-secondary";
        button.addEventListener("click", () => {
          page.querySelector("details.luch-notes").open = true;
          const field = page.querySelector('[name="choice"]');
          field.value = option;
          field.focus();
        });
        item.append(button);
        choices.append(item);
      }
      comparison.append(node("p", tr("Select your choice", "Выберите подходящий вариант")), choices);
      comparison.hidden = false;
      status.textContent = "";
    });
    decision.addEventListener("input", () => {
      comparison.hidden = true;
      if (receipt && receipt.signature !== JSON.stringify(decisionInput())) {
        receipt = null;
        get("luch-decision-output").textContent = "";
        status.textContent = "";
      }
    });
    decision.addEventListener("submit", async event => {
      event.preventDefault();
      const input = decisionInput();
      if (!input.question) return;
      const button = decision.querySelector('button[type="submit"]');
      button.disabled = true;
      status.textContent = tr("Working through your question…", "Разбираем ваш вопрос…");
      try {
        const data = await post("/api/luch/decision/v1", {
          ...input, options: input.options.split("\n").map(s => s.trim()).filter(Boolean), locale: lang
        });
        if (data.schema !== "luch.decision.v1" || (!data.run_id && typeof data.result !== "string")) throw new Error();
        if (JSON.stringify(input) !== JSON.stringify(decisionInput())) {
          status.textContent = tr("The question changed while this request was running.", "Во время разбора вопрос изменился.");
          return;
        }
        const result = data.status === "COMPLETED" && typeof data.result === "string" ? data.result : "";
        displayReceipt(input, data.run_id || "", result);
        status.textContent = result ? tr("Decision is ready.", "Разбор готов.") :
          tr("Request received. Reference: ", "Вопрос принят. Номер: ") + data.run_id;
      } catch (error) {
        status.textContent = [401, 403].includes(error.status)
          ? tr("Sign in to Home to request a decision.", "Войдите в Home, чтобы отправить вопрос на разбор.")
          : tr("No result received. You can still save your question and your own choice.", "Результат разбора не получен. Вы можете сохранить вопрос и свой выбор.");
      } finally { button.disabled = false; }
    });
  }

  async function showSearch(saved) {
    question = saved?.question || params.get("q") || "";
    get("luch-query-text").value = question;
    if (!question) return;
    get("luch-compare").hidden = false;
    if (saved) {
      for (const url of saved.sources || []) renderSource({url}, true);
      updateCompare();
      status.textContent = tr("Saved search", "Сохранённый поиск");
      return;
    }
    updateCompare();
    status.textContent = tr("Finding sources…", "Ищем источники…");
    try {
      const scope = params.get("scope") === "encyclopedia" ? "encyclopedia" : "public_web";
      const data = await post("/api/luch/search/v1", {query_text: question, locale: lang, scope, required_evidence_use_class: "DISCOVERY_ONLY"});
      if (data.schema !== "luch.search.v1" || !Array.isArray(data.results)) throw new Error();
      for (const item of data.results) renderSource(item);
      status.textContent = get("luch-results").children.length ? tr("Sources", "Источники") : tr("No sources found.", "Источники не найдены.");
      if (data.scope === "encyclopedia") status.textContent += tr(" · Wikipedia", " · Википедия");
      else if (typeof data.provider === "string" && data.provider) status.textContent += " · " + data.provider;
    } catch {
      status.textContent = tr("LUCH Search is currently unavailable.", "LUCH Search сейчас недоступен.");
      if (params.get("scope") !== "encyclopedia") {
        const wiki = urlFor("search");
        wiki.searchParams.set("scope", "encyclopedia");
        wiki.searchParams.set("q", question);
        get("luch-encyclopedia").href = wiki;
        get("luch-encyclopedia").hidden = false;
      }
      const fallback = get("luch-fallback");
      fallback.href = "https://www.google.com/search?q=" + encodeURIComponent(question);
      fallback.hidden = false;
    }
  }

  async function start() {
    let saved;
    if (entryId) {
      if (!caseId) throw new Error();
      const data = await json("/home/api/cases/" + encodeURIComponent(caseId));
      saved = data.case?.entries?.find(item => item.id === entryId && item.kind === kind);
      if (!saved) throw new Error();
    }
    if (decision) {
      decision.elements.question.value = saved?.question || params.get("q") || "";
      decision.elements.sources.value = (saved?.sources || params.getAll("source")).map(sourceUrl).filter(Boolean).join("\n");
      if (saved) {
        decision.elements.options.value = saved.options || "";
        decision.elements.constraints.value = saved.constraints || "";
        displayReceipt(decisionInput(), saved.run_id || "", saved.result || "");
        for (const key of ["choice", "revisit"]) page.querySelector('[name="' + key + '"]').value = saved[key] || "";
        page.querySelector(".luch-notes").open = Boolean(saved.choice || saved.revisit);
        status.textContent = tr("Saved decision", "Сохранённое решение");
      }
      get("luch-evidence").open = Boolean(decision.elements.sources.value || decision.elements.constraints.value);
    }
    const searchLoad = decision ? Promise.resolve() : showSearch(saved);
    if (decision || question) {
      const {enableCaseSave} = await import("./case-save.js");
      enableCaseSave({tr, lang, caseId, json, snapshot, onSaved(id) {
        caseId = id;
        if (!decision) updateCompare();
      }});
    }
    await searchLoad;
  }

  start().catch(() => {
    status.textContent = tr("This saved entry could not be opened. Check your Home account.", "Не удалось открыть запись. Проверьте, в какой аккаунт Home вы вошли.");
  });
})();
