/* Included inside the existing consent page IIFE by assemble.py. */
  var permissionId = null;
  var permissionShown = null;
  var permissionAction = null;
  var permissionPanel = null;
  if (params.has("manage_client")) {
    if (params.getAll("manage_client").length !== 1 || params.has("authorization_id") ||
        !/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(params.get("manage_client"))) {
      permissionId = "";
    } else {
      permissionId = params.get("manage_client");
    }
  }
  function permissionControls() {
    if (permissionPanel) return;
    permissionPanel = document.createElement("section");
    permissionPanel.hidden = true;
    permissionPanel.setAttribute("aria-label", tr("Application permission", "Разрешение приложения"));
    var name = document.createElement("h2");
    name.id = "managed-app-name";
    var account = document.createElement("p");
    account.id = "managed-app-account";
    permissionAction = document.createElement("button");
    permissionAction.type = "button";
    permissionAction.textContent = tr("Revoke authorization for this app", "Отозвать авторизацию этого приложения");
    permissionAction.addEventListener("click", revokePermission);
    permissionPanel.append(name, account, permissionAction);
    el.consent.after(permissionPanel);
  }
  async function permissionRequest(method, token) {
    var url = new URL("/auth/v1/user/oauth/grants", SUPABASE_URL);
    if (method === "DELETE") url.searchParams.set("client_id", permissionId);
    var controller = new AbortController();
    var timer = setTimeout(function () { controller.abort(); }, 9000);
    try {
      var response = await fetch(url.toString(), {method: method, signal: controller.signal,
        headers: {apikey: SUPABASE_PUBLISHABLE_KEY, Authorization: "Bearer " + token},
        redirect: "error", cache: "no-store", credentials: "omit"});
      if (!response.ok) throw new Error("PERMISSION_REQUEST_NOT_CONFIRMED");
      if (method === "DELETE") return;
      var grants = await response.json();
      if (!Array.isArray(grants) || grants.length > 1000) throw new Error("INVALID_GRANT_LIST");
      var matches = grants.filter(function (x) { return x && x.client_id === permissionId; });
      if (matches.length > 1 || (matches.length === 1 &&
          (typeof matches[0].id !== "string" || !matches[0].id ||
           typeof matches[0].client_name !== "string" || !matches[0].client_name.trim()))) {
        throw new Error("INVALID_GRANT");
      }
      return matches[0] || null;
    } finally { clearTimeout(timer); }
  }
  async function permissionUser() {
    var session = await client.auth.getSession();
    var token = session.data && session.data.session && session.data.session.access_token;
    if (session.error || !token) return null;
    var check = await client.auth.getUser(token);
    var user = check.data && check.data.user;
    if (check.error || !user || typeof user.id !== "string" || !user.id) return null;
    return {token: token, user: user};
  }
  async function loadPermission() {
    permissionControls();
    permissionShown = null;
    permissionPanel.hidden = true;
    var signed = await permissionUser();
    if (!signed) { showLogin(""); return; }
    var grant = await permissionRequest("GET", signed.token);
    el.login.hidden = true;
    el.consent.hidden = true;
    document.getElementById("page-title").textContent = tr("Application permission", "Разрешение приложения");
    var intro = document.getElementById("intro-copy");
    if (intro) intro.textContent = tr("This affects only the signed-in account and this app.",
        "Изменение коснётся только указанного аккаунта и этого приложения.");
    if (!grant) {
      setStatus(tr("This account has no authorization for this app.",
          "У этого аккаунта нет авторизации для данного приложения."), "info");
      return;
    }
    permissionShown = {subject: signed.user.id, grant: grant.id};
    document.getElementById("managed-app-name").textContent = grant.client_name;
    document.getElementById("managed-app-account").textContent =
      tr("Signed in as ", "Вы вошли как ") + (signed.user.email || signed.user.id);
    permissionPanel.hidden = false;
    permissionAction.disabled = false;
    setStatus(tr("Check the account and app before you revoke authorization.",
        "Перед отзывом проверьте аккаунт и приложение."), "info");
  }
  async function revokePermission() {
    if (busy || !permissionShown) return;
    var shown = permissionShown;
    permissionShown = null;
    setBusy(true);
    permissionAction.disabled = true;
    try {
      var signed = await permissionUser();
      if (!signed || signed.user.id !== shown.subject) {
        setStatus(tr("Account changed. Nothing was revoked. Reload to review.",
            "Аккаунт изменился. Ничего не отозвано. Обновите страницу для проверки."), "error");
        return;
      }
      var before = await permissionRequest("GET", signed.token);
      if (!before || before.id !== shown.grant) {
        setStatus(tr("Authorization changed. No revoke requested. Reload to review.",
            "Авторизация изменилась. Отзыв не отправлен. Обновите страницу для проверки."), "error");
        return;
      }
      var ack = true;
      try { await permissionRequest("DELETE", signed.token); } catch (_) { ack = false; }
      var after = await permissionRequest("GET", signed.token);
      if (after) throw new Error("GRANT_PRESENT");
      permissionPanel.hidden = true;
      setStatus(ack ? tr("Sign-in authorization revoked. This does not confirm that Core access has ended.",
          "Авторизация для входа отозвана. Прекращение доступа к Core ещё не подтверждено.") :
          tr("Authorization is no longer listed. The revoke response was not confirmed. Core access was not checked.",
          "Авторизации больше нет в списке. Ответ на отзыв не подтверждён. Доступ к Core не проверен."), "info");
    } catch (_) {
      setStatus(tr("Revocation could not be confirmed. Reload to review. No automatic retry.",
          "Отзыв не подтверждён. Обновите страницу для проверки. Автоматического повтора не было."), "error");
    } finally { setBusy(false); }
  }
