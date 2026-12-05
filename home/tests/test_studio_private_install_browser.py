"""Actual Chromium, standalone existing Home with temporary DB and DCR fixture only."""
import os
import json
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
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
                buyer.goto(link)
                expect(buyer.locator("#preview")).to_be_visible()
                assert "invite" not in buyer.url
                expect(buyer.locator("#scope")).to_contain_text("browserdev")
                buyer.get_by_role("button",name="Установить приложение без выдачи доступа").click()
                expect(buyer.locator("#apps")).to_contain_text("не подключено")
                with buyer.expect_download() as downloaded:
                    buyer.get_by_role("button",name="Скачать настройки согласия").click()
                setup=json.loads(Path(downloaded.value.path()).read_text())
                assert setup["schema"]=="luch.studio.install-handoff.v1"
                assert setup["sdk_config"]["app_id"]==app and not setup["core_grant_created"]
                expect(buyer.locator("#message")).to_contain_text("Для доступа к Core нужно отдельное согласие")
                # Browser rendering only: the composed DCR suite checks the trusted write path.
                with sqlite3.connect(db) as c:
                    c.execute("INSERT INTO studio_private_results VALUES(?,?,?,?,?,1)",
                              ("1"*32, setup["install_id"], setup["configuration_revision"],
                               int(time.time()), json.dumps({"bytes":42,"sha256":"a"*64,"release_notes":{
                                   "app_version":"2.0.0","summary":"2 releases","latest_release":"Release 2026.12"}})))
                buyer.reload()
                expect(buyer.locator("#apps")).to_contain_text("Release notes reader")
                expect(buyer.locator("#apps")).to_contain_text("Результат на стенде: прочитан разрешённый файл, 42 байт.")
                expect(buyer.locator("#apps")).to_contain_text("v2.0.0 · Выпусков: 2 · Последний: Release 2026.12")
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
                    buyer.get_by_role("button",name="Перейти на эту версию").click()
                    expect(buyer.locator("#message")).to_contain_text("Версия изменена")
                    expect(buyer.get_by_role("button",name="Скачать настройки согласия")).to_have_count(1)
                    expect(buyer.locator("#apps")).to_contain_text("предыдущая установка")
                    expect(buyer.locator("#apps")).to_contain_text("42 байт")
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
                assert not errors,errors
                browser.close()
        finally:
            proc.terminate();proc.wait(timeout=10)
    print("BROWSER_PASS owner Studio -> private link -> other-account denial -> buyer Home -> receipt reload and tenant isolation -> active version works during draft -> v2 and rollback -> remove -> old link denied")


if __name__=="__main__":
    main()
