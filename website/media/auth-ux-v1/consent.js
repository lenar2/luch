(function () {
  "use strict";
  var SUPABASE_URL = "https://axeudbiyabdqtdvjjhns.supabase.co";
  var SUPABASE_PUBLISHABLE_KEY = "sb_publishable_CBbHhvFV_GyfgAxIkEcD-w_3PV-Z8yU";
  var params = new URLSearchParams(window.location.search);
  var authorizationId = params.get("authorization_id");
  var client = null;
  var authorization = null;
  var busy = false;
  var el = {
    status: document.getElementById("status"),
    login: document.getElementById("login-panel"),
    consent: document.getElementById("consent-panel"),
    passwordForm: document.getElementById("password-form"),
    magicForm: document.getElementById("magic-form"),
    email: document.getElementById("email"),
    password: document.getElementById("password"),
    passwordSubmit: document.getElementById("password-submit"),
    magicSubmit: document.getElementById("magic-submit"),
    approve: document.getElementById("approve-button"),
    deny: document.getElementById("deny-button"),
    appName: document.getElementById("request-title"),
    user: document.getElementById("signed-in-as"),
    redirect: document.getElementById("redirect-uri"),
    scopes: document.getElementById("scope-list")
  };
  function setStatus(message, kind) {
    el.status.textContent = message;
    el.status.className = "status" + (kind ? " status-" + kind : "");
    el.status.hidden = !message;
  }
  function setBusy(value) {
    busy = value;
    [el.passwordSubmit, el.magicSubmit, el.approve, el.deny].forEach(function (button) {
      if (button) button.disabled = value;
    });
  }
  function returnUrl() {
    var url = new URL(window.location.pathname, window.location.origin);
    url.searchParams.set("authorization_id", authorizationId);
    return url.toString();
  }
  function showLogin(message) {
    el.login.hidden = false;
    el.consent.hidden = true;
    if (message) setStatus(message, "info");
  }
  function scopeDescription(scope) {
    var labels = {
      openid: "openid — подтверждение идентификатора пользователя",
      email: "email — доступ к адресу электронной почты",
      profile: "profile — базовые сведения профиля",
      offline_access: "offline_access — возможность обновлять сессию без повторного входа"
    };
    return labels[scope] || (scope + " — дополнительное разрешение; проверьте его назначение");
  }
  function renderAuthorization(details, user) {
    var app = details.client || {};
    var appName = app.name || app.client_name || "Неизвестное приложение";
    var redirectUri = details.redirect_uri || "";
    if (!redirectUri) throw new Error("В запросе отсутствует зарегистрированный адрес возврата.");
    el.appName.textContent = appName;
    el.user.textContent = "Вы вошли как " + (user.email || "владелец аккаунта LUCH");
    el.redirect.textContent = redirectUri;
    el.scopes.replaceChildren();
    var scopes = typeof details.scope === "string"
      ? details.scope.trim().split(/\s+/).filter(Boolean)
      : (Array.isArray(details.scopes) ? details.scopes : []);
    if (!scopes.length) scopes = ["(сервер не указал список разрешений)"];
    scopes.forEach(function (scope) {
      var item = document.createElement("li");
      item.textContent = scopeDescription(scope);
      el.scopes.appendChild(item);
    });
    el.login.hidden = true;
    el.consent.hidden = false;
    setStatus("Запрос проверен. Решение остаётся за вами.", "info");
  }
  function redirectToRegisteredClient(returnTo, registeredUri) {
    if (typeof returnTo !== "string" || !returnTo || typeof registeredUri !== "string" || !registeredUri) {
      throw new Error("Сервер авторизации не вернул проверяемый адрес возврата.");
    }
    var target = new URL(returnTo);
    var registered = new URL(registeredUri);
    if (target.protocol !== registered.protocol ||
        target.host !== registered.host ||
        target.pathname !== registered.pathname) {
      throw new Error("Адрес возврата не совпадает с зарегистрированным адресом приложения. Перенаправление остановлено.");
    }
    window.location.assign(target.toString());
  }
  async function loadAuthorization() {
    var userResult = await client.auth.getUser();
    if (userResult.error || !userResult.data || !userResult.data.user) {
      showLogin("Войдите в аккаунт LUCH, чтобы проверить запрос.");
      return;
    }
    var result = await client.auth.oauth.getAuthorizationDetails(authorizationId);
    if (result.error) throw result.error;
    if (!result.data) throw new Error("Сервер не вернул сведения о запросе авторизации.");
    var details = result.data;
    if (!Object.prototype.hasOwnProperty.call(details, "authorization_id")) {
      if (details.redirect_url && details.redirect_uri) {
        redirectToRegisteredClient(details.redirect_url, details.redirect_uri);
        return;
      }
      throw new Error("Не удалось подтвердить состояние ранее выданного согласия.");
    }
    authorization = details;
    renderAuthorization(details, userResult.data.user);
  }
  async function handlePassword(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setStatus("Проверяем данные аккаунта…", "info");
    try {
      var result = await client.auth.signInWithPassword({
        email: el.email.value.trim(),
        password: el.password.value
      });
      el.password.value = "";
      if (result.error) throw result.error;
      await loadAuthorization();
    } catch (error) {
      setStatus("Не удалось войти: " + (error && error.message ? error.message : "ошибка авторизации"), "error");
    } finally {
      setBusy(false);
    }
  }
  async function handleMagicLink(event) {
    event.preventDefault();
    if (busy) return;
    if (!el.email.value.trim()) {
      el.email.focus();
      setStatus("Сначала укажите адрес электронной почты.", "error");
      return;
    }
    setBusy(true);
    setStatus("Отправляем одноразовую ссылку для входа…", "info");
    try {
      var result = await client.auth.signInWithOtp({
        email: el.email.value.trim(),
        options: {
          emailRedirectTo: returnUrl(),
          shouldCreateUser: false
        }
      });
      if (result.error) throw result.error;
      setStatus("Если этот адрес зарегистрирован в LUCH, на него отправлена ссылка. Откройте её в этом же браузере, чтобы вернуться к запросу.", "info");
    } catch (error) {
      setStatus("Не удалось отправить ссылку: " + (error && error.message ? error.message : "ошибка авторизации"), "error");
    } finally {
      setBusy(false);
    }
  }
  async function decide(approve) {
    if (busy || !authorization) return;
    setBusy(true);
    setStatus(approve ? "Передаём ваше согласие серверу LUCH…" : "Передаём отказ серверу LUCH…", "info");
    try {
      var result = approve
        ? await client.auth.oauth.approveAuthorization(authorizationId)
        : await client.auth.oauth.denyAuthorization(authorizationId);
      if (result.error) throw result.error;
      if (!result.data || !result.data.redirect_url) {
        throw new Error("Сервер не вернул адрес завершения авторизации.");
      }
      redirectToRegisteredClient(result.data.redirect_url, authorization.redirect_uri);
    } catch (error) {
      setStatus("Не удалось завершить запрос: " + (error && error.message ? error.message : "ошибка сервера"), "error");
      setBusy(false);
    }
  }
  async function init() {
    if (!authorizationId) throw new Error("В адресе отсутствует authorization_id. Начните подключение из Codex ещё раз.");
    if (!window.supabase || typeof window.supabase.createClient !== "function") {
      throw new Error("Не загрузилась библиотека авторизации. Обновите страницу или попробуйте позже.");
    }
    client = window.supabase.createClient(SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, {
      auth: {
        autoRefreshToken: true,
        persistSession: true,
        detectSessionInUrl: true,
        flowType: "pkce"
      }
    });
    var sessionResult = await client.auth.getSession();
    if (sessionResult.error) throw sessionResult.error;
    if (!sessionResult.data || !sessionResult.data.session) {
      showLogin("Для продолжения войдите в существующий аккаунт LUCH.");
      return;
    }
    await loadAuthorization();
  }
  el.passwordForm.addEventListener("submit", handlePassword);
  el.magicForm.addEventListener("submit", handleMagicLink);
  el.approve.addEventListener("click", function () { decide(true); });
  el.deny.addEventListener("click", function () { decide(false); });
  init().catch(function (error) {
    setStatus(error && error.message ? error.message : "Не удалось проверить запрос авторизации.", "error");
  });
}());
