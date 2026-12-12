"""Actual Chromium, standalone existing Home with temporary DB and DCR fixture only."""
import os
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
from pathlib import Path
import socket
import shlex
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect

HOME = Path(__file__).resolve().parents[1]
APP = HOME/"app"
CHROMIUM = os.environ.get("CHROMIUM_PATH","/usr/bin/chromium")
SERVER = """
import os,server
from urllib.parse import urlsplit
server.PUBLIC_ORIGIN=os.environ['PILOT_LOOPBACK']
class Host(server.Handler):
    def parse_request(self):
        if not super().parse_request():return False
        if self.path.startswith('/home/'):self.path=self.path[5:]
        return True
server.initialize()
server.BoundedServer(('127.0.0.1',int(os.environ['TEST_PORT'])),Host).serve_forever()
"""


def run_release_notes(db, setup, app):
    """Same test buyer's one export, actual SDK loopback read, actual isolated receipt."""
    sys.path[:0] = [str(HOME / path) for path in ("app", "frontend", "tests/fixtures")]
    import developer_studio as studio
    from luch_core_sdk import LuchCore
    from release_notes import index_notes
    from studio_private_result import record_isolated
    spec = importlib.util.spec_from_file_location("buyer_sdk_check", HOME/"frontend/studio-sdk-check.py")
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    checker.validate_install_handoff(setup, setup["sdk_config"], setup["oauth_config"])
    sdk = HOME/"frontend/luch_core_sdk.py"
    assert hashlib.sha256(sdk.read_bytes()).hexdigest() == setup["sdk_config"]["sdk_sha256"]
    document = "## Release 2026.12\nNew feature.\n## Release 2026.11\nFixed issue."
    raw = document.encode()
    digest = hashlib.sha256(raw).hexdigest()
    device, path, token = "synthetic-buyer-device", "/fixture/releases.md", "synthetic-buyer-consent"
    calls = []

    class Provider(BaseHTTPRequestHandler):
        def log_message(self, *_): pass

        def do_POST(self):
            if self.headers.get("Authorization") != "Bearer "+token:
                self.send_error(403)
                return
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            calls.append(req["method"])
            if req["method"] == "tools/list":
                response = {"tools": [{"name": "files_read"}]}
            elif req["method"] == "tools/call" and req.get("params") == {
                    "name":"files_read", "arguments":{"deviceId":device,"operation":"read","path":path}}:
                response = {"structuredContent": {"ok": True, "provider": "luch.files.v0.1",
                    "operation": "read", "result": {"path": path, "encoding": "utf8", "data": document,
                    "size": len(raw), "sha256": digest, "truncated": False}}}
            else:
                self.send_error(403)
                return
            body = json.dumps({"jsonrpc":"2.0","id":req["id"],"result":response}).encode()
            self.send_response(200)
            self.send_header("Content-Type","application/json")
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1",0), Provider) as provider:
        th = threading.Thread(target=provider.serve_forever, kwargs={"poll_interval": .01}, daemon=True)
        th.start()
        try:
            core = LuchCore("http://127.0.0.1:"+str(provider.server_port)+"/mcp",token)
            report = index_notes(core, version="1.0.0", device=device, file=path)
            assert calls == ["tools/list","tools/call"] and report["document_sha256"] == digest
        finally:
            provider.shutdown()
            th.join(2)
    def exact(c, uid, install):
        return studio.studio_install._handoff(c,uid,install,studio.draft_revision,
                                             studio.studio_oauth.export,studio.sdk_config)
    with sqlite3.connect(db) as c:
        c.row_factory = sqlite3.Row
        uid = c.execute("SELECT id FROM users WHERE username='browserbuyer'").fetchone()[0]
        assert record_isolated(c, install_handoff=setup, uid=uid, run_id="a"*32,
            sdk_result={"status":"EXPECTED_RESULT_MATCH","app_id":app,"sha256":digest,"bytes":len(raw)},
            exact_handoff=exact, release_notes=report)
    return len(raw)


def main():
    with tempfile.TemporaryDirectory() as d, socket.socket() as sock:
        sock.bind(("127.0.0.1",0));port=sock.getsockname()[1];sock.close()
        db=Path(d)/"home.sqlite"
        origin=f"http://localhost:{port}"
        env={**os.environ,"LUCH_HOME_DB":str(db),"LUCH_STUDIO_PRIVATE_PILOT":"1",
             "PILOT_LOOPBACK":origin, "TEST_PORT":str(port)}
        proc=subprocess.Popen([sys.executable,"-c",SERVER],cwd=APP,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=CHROMIUM,args=["--no-sandbox"])
                for _ in range(60):
                    try:
                        with socket.create_connection(("127.0.0.1",port),.1):break
                    except OSError:time.sleep(.03)
                else:raise RuntimeError("no test server")
                def account(name):
                    ctx=browser.new_context()
                    r=ctx.request.post(origin+"/home/api/register",headers={"Origin":origin},
                        data={"username":name,"password":"disposable-browser-pilot-password","accepted_terms":True})
                    assert r.status==200,r.text()
                    return ctx,r.json()["csrf"]
                dev,csrf=account("browserdev")
                customer,_=account("browserbuyer")
                stranger,_=account("browserstranger")
                r=dev.request.post(origin+"/home/api/studio/register",headers={"Origin":origin,"X-LUCH-CSRF":csrf},
                    data={"name":"Release notes reader","redirect_uri":"https://demo.invalid/callback",
                          "description":"Private test","requested_scope":"files_read","intent_key":"b"*32})
                assert r.status==201,r.text()
                app=r.json()["id"]
                # DCR registration is a precondition provided by the existing isolated DCR suite.
                with sqlite3.connect(db) as c:
                    c.execute("INSERT INTO studio_oauth_clients VALUES(?,?,?,'registered',?,?)",
                              (app,"Release notes reader (LUCH Studio "+app[:12]+")","https://demo.invalid/callback",
                               "12345678-1000-4000-8000-0123456789ab",int(time.time())))
                owner=dev.new_page();buyer=customer.new_page();other=stranger.new_page()
                for page in (owner,buyer,other):
                    page.on("pageerror",lambda e: errors.append(str(e)))
                errors=[]
                buyer.goto(origin+"/home/install?lang=ru")
                buyer.get_by_role("button",name="Получить мой код").click()
                expect(buyer.locator("#code-result")).to_be_visible()
                code=buyer.locator("#code-result").input_value()
                owner.goto(origin+"/home/studio?lang=ru")
                owner.get_by_role("button",name="Release notes reader").click()
                expect(owner.locator("html")).to_have_attribute("lang", "ru")
                expect(owner.locator("#pilot-recipient")).to_have_attribute("href", "/home/install?lang=ru")
                owner.locator("#language").click()
                expect(owner.locator("html")).to_have_attribute("lang", "en")
                expect(owner.locator("#pilot-recipient")).to_have_attribute("href", "/home/install?lang=en")
                owner.goto(origin+"/home/studio")
                expect(owner.locator("html")).to_have_attribute("lang", "en")
                owner.get_by_role("button",name="Release notes reader").click()
                owner.locator("#language").click()
                expect(owner.locator("html")).to_have_attribute("lang", "ru")
                expect(owner.locator("#pilot-recipient")).to_have_attribute("href", "/home/install?lang=ru")
                owner.locator("#pilot-code").fill(code)
                owner.get_by_role("button",name="Создать частную ссылку").click()
                expect(owner.locator("#pilot-url")).to_be_visible()
                link=owner.locator("#pilot-url").input_value()
                assert urlsplit(link).fragment.startswith("invite=")
                assert "invite" not in urlsplit(link).query
                other.goto(link)
                expect(other.locator("#message")).to_contain_text("недоступно для этого аккаунта")
                expect(other.locator("#preview")).to_be_hidden()
                # The actual stranger receives no app details, but can change the
                # account via Home and recheck in the original tab without the link.
                expect(other.locator("#account-note")).to_be_visible(timeout=700)
                with other.expect_popup() as switch_home:
                    other.get_by_role("link",name="Сменить аккаунт в Home").click()
                switch_home.value.wait_for_load_state("domcontentloaded")
                assert not urlsplit(switch_home.value.url).fragment
                assert "invite" not in urlsplit(switch_home.value.url).query
                with switch_home.value.expect_response(lambda r:r.url.endswith("/home/api/logout")) as logged_out:
                    switch_home.value.get_by_role("button",name="Выйти",exact=True).click()
                assert logged_out.value.ok
                auth=stranger.request.post(origin+"/home/api/login",headers={"Origin":origin},
                    data={"username":"browserbuyer","password":"disposable-browser-pilot-password"})
                assert auth.ok
                switch_home.value.close()
                writes=[]
                other.on("request",lambda req: writes.append(req.method)
                         if req.url.endswith("/studio/private/install") else None)
                other.get_by_role("button",name="Проверить аккаунт снова").click()
                expect(other.locator("#preview")).to_be_visible()
                expect(other.locator("#account-note")).to_be_hidden()
                expect(other.locator("#apps")).not_to_contain_text("Release notes reader")
                assert writes==[]
                stranger.clear_cookies()
                assert stranger.request.post(origin+"/home/api/login",headers={"Origin":origin},
                    data={"username":"browserstranger","password":"disposable-browser-pilot-password"}).ok
                other.goto(link)
                expect(other.locator("#preview")).to_be_hidden()
                # A returning client can be signed out when opening the private link.
                # Simulate the client reloading while the sign-in tab is still open.
                customer.clear_cookies()
                buyer.goto(link)
                expect(buyer.locator("#signin")).to_be_visible()
                assert urlsplit(buyer.url).fragment == ""
                with buyer.expect_popup() as signin:
                    buyer.locator("#signin").click()
                signin.value.wait_for_load_state("domcontentloaded")
                assert urlsplit(signin.value.url).fragment == ""
                assert "invite" not in urlsplit(signin.value.url).query
                buyer.reload()
                expect(buyer.locator("#signin")).to_be_visible()
                auth=customer.request.post(origin+"/home/api/login",headers={"Origin":origin},
                    data={"username":"browserbuyer","password":"disposable-browser-pilot-password"})
                assert auth.ok, auth.text()
                signin.value.close()
                buyer.locator("#reload").click()
                expect(buyer.locator("#preview")).to_be_visible(timeout=2500)
                assert urlsplit(buyer.url).fragment == ""
                expect(buyer.locator("#apps")).not_to_contain_text("Release notes reader")
                expect(buyer.locator("#scope")).to_contain_text("browserdev")
                fresh_tab=customer.new_page()
                fresh_tab.goto(buyer.url)
                expect(fresh_tab.locator("#message")).to_contain_text("Получите код")
                assert fresh_tab.evaluate("history.state?.luchPrivateInvite ?? null") is None
                fresh_tab.close()
                buyer.evaluate("history.replaceState({luchPrivateInvite:{...history.state.luchPrivateInvite,until:0}}, '')")
                buyer.reload()
                expect(buyer.locator("#message")).to_contain_text("Получите код")
                assert buyer.evaluate("history.state?.luchPrivateInvite ?? null") is None
                buyer.goto(link)
                expect(buyer.locator("#preview")).to_be_visible()

                # Deliver an older preview error after a real newer invitation is shown.
                # Network calls still hit real Home; only response delivery is held in Chromium.
                buyer.evaluate("""() => {
                    const fetchActual=window.fetch.bind(window);
                    window.heldPrivateView={ready:false,delivered:false};
                    const held=window.heldPrivateView;
                    window.fetch=async (url,options)=>{
                        const response=await fetchActual(url,options);
                        if(String(url).endsWith('/studio/private/preview') && !response.ok && !held.ready){
                            const body=await response.json();
                            await new Promise(resolve=>{
                                held.release=resolve;held.ready=true;
                                document.documentElement.dataset.heldPrivate="ready";
                            });
                            response.json=async()=>{
                                // The application's API/catch promises settle before this task.
                                setTimeout(()=>{document.documentElement.dataset.heldPrivate="delivered";},0);
                                return body;
                            };
                        }
                        return response;
                    };
                }""")
                buyer.evaluate("(token)=>{location.hash='invite='+token}", "z"*43)
                expect(buyer.locator("html")).to_have_attribute("data-held-private","ready")
                buyer.evaluate("(fragment)=>{location.hash=fragment}", urlsplit(link).fragment)
                expect(buyer.locator("#preview")).to_be_visible()
                expect(buyer.locator("#message")).to_have_text("Проверьте частное приложение перед установкой.")
                buyer.evaluate("window.heldPrivateView.release()")
                expect(buyer.locator("html")).to_have_attribute("data-held-private","delivered")
                expect(buyer.locator("#message")).to_have_text("Проверьте частное приложение перед установкой.", timeout=400)

                install_attempts=[]
                list_fault={"armed":False,"failures":0}
                list_route="**/home/api/studio/private/installs"
                def fail_read_once(route):
                    assert route.request.method=="GET"
                    if list_fault["armed"]:
                        list_fault["armed"]=False
                        list_fault["failures"]+=1
                        route.fulfill(status=503,content_type="application/json",body='{"ok":false}')
                    else:
                        route.continue_()
                buyer.route(list_route,fail_read_once)
                install_route="**/home/api/studio/private/install"
                def lose_committed_response(route):
                    if not install_attempts:
                        install_attempts.append("not_sent")
                    else:
                        response=route.fetch()
                        install_attempts.append(response.status)
                        if response.status==201:
                            list_fault["armed"]=True
                    route.abort()
                buyer.route(install_route,lose_committed_response)
                install_button=buyer.get_by_role("button",name="Установить приложение без выдачи доступа")
                install_button.click()
                expect(buyer.locator("#message")).to_have_text(
                    "Установка не подтверждена. Проверьте приглашение и попробуйте снова.",timeout=2200)
                expect(buyer.locator("#apps")).not_to_contain_text("Release notes reader")
                assert install_attempts == ["not_sent"]
                install_click = time.monotonic()
                install_button.click()
                expect(buyer.locator("#message")).to_have_text(
                    "Установка подтверждена. Разрешения OAuth не выдавались.",timeout=2200)
                assert install_attempts == ["not_sent",201]
                expect(buyer.locator("#preview")).to_be_hidden()
                expect(buyer.locator("#list-status")).to_contain_text("Список приложений не загрузился")
                assert list_fault["failures"]==1
                buyer.get_by_role("button",name="Обновить список приложений").click()
                expect(buyer.locator("#list-status")).to_be_hidden()
                expect(buyer.locator("#message")).to_have_text("Установка подтверждена. Разрешения OAuth не выдавались.")
                assert install_attempts == ["not_sent",201]
                buyer.unroute(install_route,lose_committed_response)
                expect(buyer.locator("#apps")).to_contain_text("Установлено")
                expect(buyer.locator("#apps")).to_contain_text("Установка не даёт приложению доступа.")
                expect(buyer.get_by_role("button",name="Скачать настройки согласия")).to_have_count(1)
                assert buyer.evaluate("history.state?.luchPrivateInvite ?? null") is None
                expect(buyer.locator("#setup-steps")).to_be_hidden()
                with buyer.expect_download() as downloaded:
                    buyer.get_by_role("button",name="Скачать настройки согласия").click()
                setup=json.loads(Path(downloaded.value.path()).read_text())
                with tempfile.TemporaryDirectory() as tools:
                    folder=Path(tools)
                    downloaded.value.save_as(folder/downloaded.value.suggested_filename)
                    expect(buyer.locator("#setup-title")).to_have_text("Проверьте скачанные настройки")
                    buyer.set_viewport_size({"width":390,"height":844})
                    assert buyer.locator("#setup-steps").evaluate("el => el.scrollWidth <= el.clientWidth")
                    for link_id in ("setup-sdk","setup-checker"):
                        with buyer.expect_download() as tool:
                            buyer.locator("#"+link_id).click()
                        tool.value.save_as(folder/tool.value.suggested_filename)
                    command=shlex.split(buyer.locator("#setup-command").text_content())
                    assert command[0]=="python3"
                    check=subprocess.run([sys.executable,*command[1:]],cwd=folder,
                        capture_output=True,text=True,timeout=5,check=True)
                    receipt=json.loads(check.stdout)
                    assert receipt["status"]=="LOCAL_INPUTS_VALID" and receipt["sdk_bytes_verified"] is True
                    assert receipt["core_launch_verified"] is False and not check.stderr
                assert setup["schema"]=="luch.studio.install-handoff.v1"
                assert setup["sdk_config"]["app_id"]==app and not setup["core_grant_created"]
                expect(buyer.locator("#message")).to_contain_text("Для доступа к Core нужно отдельное согласие")
                setup_ready = time.monotonic()
                nbytes = run_release_notes(db, setup, app)
                buyer.reload()
                expect(buyer.locator("#apps")).to_contain_text("Release notes reader")
                expect(buyer.locator("#apps")).to_contain_text(f"Результат на стенде: прочитан разрешённый файл, {nbytes} байт.")
                expect(buyer.locator("#apps")).to_contain_text("v1.0.0 · Выпусков: 2")
                result_visible = time.monotonic()
                print(json.dumps({"mode":"isolated_browser_and_sdk_no_live_gateway",
                    "install_to_setup_ms": round(1000*(setup_ready-install_click)),
                    "install_to_visible_saved_result_ms": round(1000*(result_visible-install_click)),
                    "live_operator_interventions_measured":False}))
                other.reload()
                expect(other.locator("#apps")).not_to_contain_text("Результат на стенде")
                def offer_version(description):
                    nonlocal setup
                    config=dev.request.post(origin+"/home/api/studio/configure",headers={"Origin":origin,"X-LUCH-CSRF":csrf},
                        data={"id":app,"name":"Release notes reader","redirect_uri":"https://demo.invalid/callback",
                              "description":description,"requested_scope":"files_read"})
                    assert config.ok,config.text()
                    with buyer.expect_download() as downloaded:
                        buyer.get_by_role("button",name="Скачать настройки согласия").click()
                    retained=json.loads(Path(downloaded.value.path()).read_text())
                    assert retained==setup, "a compatible unpublished draft must not disable the installed version"
                    buyer.get_by_role("button",name="Получить мой код").click()
                    expect(buyer.locator("#code-result")).to_be_visible()
                    owner.reload()
                    owner.get_by_role("button",name="Release notes reader").click()
                    owner.locator("#pilot-code").fill(buyer.locator("#code-result").input_value())
                    owner.get_by_role("button",name="Создать частную ссылку").click()
                    expect(owner.locator("#pilot-url")).to_be_visible()
                    buyer.goto(owner.locator("#pilot-url").input_value())
                    expect(buyer.locator("#detail")).to_have_text(description)
                    if description=="Private v2":
                        list_fault["armed"]=True
                        buyer.evaluate("""() => {
                            const actual=window.fetch.bind(window);
                            window.heldList={};
                            window.fetch=async (url,options)=>{
                                const response=await actual(url,options);
                                if(String(url).endsWith('/studio/private/installs') && response.status===503){
                                    await new Promise(resolve=>{
                                        window.heldList.release=resolve;
                                        document.documentElement.dataset.heldList="waiting";
                                    });
                                }
                                return response;
                            };
                        }""")
                    with buyer.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/studio/private/install")) as switch:
                        buyer.get_by_role("button",name="Перейти на эту версию").click()
                    assert switch.value.status==201
                    if description=="Private v2":
                        expect(buyer.locator("html")).to_have_attribute("data-held-list","waiting")
                        expect(buyer.locator("#message")).to_contain_text("Версия изменена",timeout=600)
                        expect(buyer.locator("#preview")).to_be_hidden()
                        expect(buyer.get_by_role("button",name="Скачать настройки согласия")).to_have_count(0)
                        buyer.evaluate("window.heldList.release()")
                        expect(buyer.locator("#list-status")).to_be_visible()
                        assert list_fault["failures"]==2
                        expect(buyer.locator("#preview")).to_be_hidden()
                        revision_posts=[]
                        def count_mutation(req):
                            if req.method=="POST":revision_posts.append(req.url)
                        buyer.on("request",count_mutation)
                        buyer.get_by_role("button",name="Обновить список приложений").click()
                        expect(buyer.locator("#list-status")).to_be_hidden()
                        expect(buyer.locator("#message")).to_contain_text("Версия изменена")
                        assert not revision_posts,revision_posts
                        buyer.remove_listener("request",count_mutation)
                    expect(buyer.locator("#message")).to_contain_text("Версия изменена")
                    expect(buyer.get_by_role("button",name="Скачать настройки согласия")).to_have_count(1)
                    expect(buyer.locator("#apps")).to_contain_text("Предыдущая установка")
                    expect(buyer.locator("#apps")).to_contain_text(f"{nbytes} байт")
                    with buyer.expect_download() as downloaded:
                        buyer.get_by_role("button",name="Скачать настройки согласия").click()
                    updated=json.loads(Path(downloaded.value.path()).read_text())
                    assert updated["install_id"]!=setup["install_id"]
                    assert updated["oauth_config"]==setup["oauth_config"]
                    setup=updated
                offer_version("Private v2")
                offer_version("Private test")
                buyer.get_by_role("button",name="Удалить из списка").click()
                expect(buyer.get_by_role("button",name="Скачать настройки согласия")).to_have_count(0)
                buyer.goto(link)
                expect(buyer.locator("#message")).to_contain_text("недоступно")
                # A committed install can return after another link becomes active.
                # It must update the app list, not rewrite the newer status or replay.
                buyer.get_by_role("button",name="Получить мой код").click()
                expect(buyer.locator("#code-result")).to_be_visible()
                owner.reload()
                owner.get_by_role("button",name="Release notes reader").click()
                owner.locator("#pilot-code").fill(buyer.locator("#code-result").input_value())
                owner.get_by_role("button",name="Создать частную ссылку").click()
                expect(owner.locator("#pilot-url")).to_be_visible()
                buyer.goto(owner.locator("#pilot-url").input_value())
                expect(buyer.locator("#preview")).to_be_visible()
                install_posts=[]
                buyer.on("request",lambda req: install_posts.append(req.method)
                         if req.url.endswith("/studio/private/install") else None)
                buyer.evaluate("""() => {
                    const fetchActual=window.fetch.bind(window);
                    window.heldInstall={};
                    window.fetch=async (url,options)=>{
                        const response=await fetchActual(url,options);
                        if(String(url).endsWith('/studio/private/install') && response.status===201){
                            await new Promise(resolve=>{
                                window.heldInstall.release=resolve;
                                document.documentElement.dataset.heldInstall="committed";
                            });
                        }
                        return response;
                    };
                }""")
                buyer.get_by_role("button",name="Установить приложение без выдачи доступа").click()
                expect(buyer.locator("html")).to_have_attribute("data-held-install","committed")
                buyer.evaluate("(token)=>{location.hash='invite='+token}", "z"*43)
                expect(buyer.locator("#message")).to_have_text("Приглашение недоступно для этого аккаунта или устарело.")
                buyer.evaluate("window.heldInstall.release()")
                expect(buyer.locator("#install")).to_be_enabled()
                expect(buyer.locator("#message")).to_have_text("Приглашение недоступно для этого аккаунта или устарело.")
                expect(buyer.locator("#apps")).to_contain_text("Release notes reader")
                assert buyer.evaluate("history.state.luchPrivateInvite.token")=="z"*43
                assert install_posts==["POST"],install_posts
                # A genuinely stalled fetch stops waiting without blocking the
                # invitation controls. Only the list GET has a deadline.
                slow=customer.new_page()
                slow.add_init_script("""(() => {
                    const actual=window.fetch.bind(window);
                    let first=true;
                    window.fetch=(url,options)=>{
                        if(first && String(url).endsWith('/studio/private/installs')){
                            first=false;
                            document.documentElement.dataset.listStarted='true';
                            return new Promise((resolve,reject)=>{
                                options.signal.addEventListener('abort',()=>{
                                    document.documentElement.dataset.listAborted='true';
                                    reject(new DOMException('Aborted','AbortError'));
                                },{once:true});
                            });
                        }
                        return actual(url,options);
                    };
                })()""")
                slow.goto(origin+"/home/install")
                expect(slow.locator("html")).to_have_attribute("data-list-started","true")
                expect(slow.locator("#message")).to_contain_text("Get a code to share",timeout=600)
                expect(slow.locator("#apps")).to_have_attribute("aria-busy","true")
                expect(slow.locator("html")).to_have_attribute("data-list-aborted","true",timeout=9500)
                expect(slow.locator("#list-status")).to_contain_text("The app list could not load")
                assert slow.locator("#apps").get_attribute("aria-busy") is None
                with slow.expect_response(lambda r:r.url.endswith("/studio/private/installs")) as reloaded_list:
                    slow.get_by_role("button",name="Refresh app list").click()
                assert reloaded_list.value.request.method=="GET" and reloaded_list.value.ok
                expect(slow.locator("#apps")).to_contain_text("Release notes reader")
                slow.close()

                # The separate native-writer test verifies the actual SQLite
                # receipt; here exercise both labels on the stable list contract.
                saved=customer.new_page()
                def fixture_native_projection(route):
                    response=route.fetch()
                    payload=response.json()
                    current=next(row for row in payload["installs"] if row["removed"] is None)
                    current["last_test_result"]={"mode":"authoritative_native","operation":"files_read","bytes":31,
                        "sha256":"a"*64,"run_id":"9a28d7fc-6955-4895-8c43-765ea1aa1747",
                        "configuration_revision":current["draft_revision"],"recorded_at":1760000000}
                    route.fulfill(response=response,json=payload)
                saved.route(list_route,fixture_native_projection)
                saved.goto(origin+"/home/install?lang=ru")
                current=saved.locator("#apps li").filter(has_text="Установлено")
                expect(current).to_contain_text("Сохранённый результат: прочитан разрешённый файл, 31 байт.")
                expect(current).not_to_contain_text("Результат на стенде")
                expect(current).not_to_contain_text("не подключено")
                expect(current).to_contain_text("При новом запуске доступ проверяется заново.")
                expect(saved.locator("#apps li").filter(has_text="Предыдущая установка").first
                    ).not_to_contain_text("При новом запуске доступ проверяется заново.")
                expect(saved.locator("#apps")).to_contain_text("Результат на стенде")
                saved.close()
                assert not errors,errors
                browser.close()
        finally:
            proc.terminate();proc.wait(timeout=10)
    print("BROWSER_PASS owner Studio -> private link -> other-account denial and explicit account recovery -> signed-out buyer popup + refresh -> explicit install -> confirmation before stalled list, timeout and GET-only recovery -> lost response readback without replay -> receipt reload, distinct verified/staging labels and tenant isolation -> active version works during draft -> v2 and rollback -> remove -> old link denied -> stale preview/install responses leave current view intact")


if __name__=="__main__":
    main()
