"""Actual Chromium on the pinned consent page; isolated Auth/issuer HTTP fixture."""
import json
import os
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright
from assemble import assemble

ROOT = "https://api.lenarsalimov.ru/browser-bridge-v1/oauth/"
UUID = "12345678-1000-4000-8000-0123456789ab"
OTHER = "22345678-1000-4000-8000-0123456789ab"
SDK = """window.supabase={createClient:()=>({auth:{
  getSession:async()=>({data:{session:window.testToken?{access_token:window.testToken}:null}}),
  getUser:async token=>({data:{user:token==='B'?{id:'owner-b',email:'b@example.invalid'}:{id:'owner-a',email:'a@example.invalid'}}}),
  signInWithOAuth:async function(args){window.testRedirectTo=args.options.redirectTo;return {data:{url:'https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1/authorize'}}},
  oauth:{getAuthorizationDetails:async()=>({data:{authorization_id:'original-request',client:{name:'Normal application'},redirect_uri:'https://demo.invalid/callback',scope:'openid'}})}
}})};"""


def main():
    html, existing = map(Path, sys.argv[1:3])
    source = assemble(existing.read_bytes()).decode()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ["CHROMIUM_PATH"], args=["--no-sandbox"])
        def trial(case):
            context = browser.new_context(locale="ru-RU")
            context.add_init_script("window.testToken=" + json.dumps("" if case == "no-session" else "A"))
            data = {UUID:{"id":"grant-picked","client_id":UUID,"client_name":"Selected app"},
                    OTHER:{"id":"grant-untouched","client_id":OTHER,"client_name":"Other app"}}
            if case == "no-grant":
                del data[UUID]
            effects = []
            calls = []
            def route(r):
                u = urlsplit(r.request.url)
                if u.hostname == "api.lenarsalimov.ru":
                    if u.path.endswith("/consent"):
                        return r.fulfill(body=html.read_text(), content_type="text/html")
                    if u.path.endswith("/consent.js"):
                        return r.fulfill(body=source,content_type="application/javascript")
                    if u.path.endswith("/supabase.js"):
                        return r.fulfill(body=SDK,content_type="application/javascript")
                    return r.fulfill(body="",content_type="text/css")
                if u.hostname != "axeudbiyabdqtdvjjhns.supabase.co":
                    return r.abort()
                if u.path == "/auth/v1/authorize":
                    return r.fulfill(body="google handoff")
                assert u.path == "/auth/v1/user/oauth/grants"
                calls.append(r.request.method)
                cors={"Access-Control-Allow-Origin":"https://api.lenarsalimov.ru",
                      "Access-Control-Allow-Headers":"authorization,apikey",
                      "Access-Control-Allow-Methods":"GET,DELETE,OPTIONS"}
                if r.request.method == "OPTIONS":
                    return r.fulfill(status=204, headers=cors)
                assert r.request.headers["authorization"] == "Bearer A"
                if r.request.method == "DELETE":
                    target=parse_qs(u.query)["client_id"][0]
                    assert target == UUID
                    effects.append(target)
                    if case != "unconfirmed":
                        data.pop(target,None)
                    if case == "lost_ack":
                        return r.abort()
                    return r.fulfill(status=204,headers=cors)
                return r.fulfill(json=list(data.values()),headers=cors)
            context.route("**/*",route)
            page=context.new_page()
            query = "?manage_client="+UUID
            if case=="normal": query="?authorization_id=original-request"
            if case=="mixed": query+="&authorization_id=original-request"
            if case=="duplicate-param": query+="&manage_client="+OTHER
            page.goto(ROOT+"consent"+query)
            button=page.get_by_role("button",name="Отозвать авторизацию этого приложения")
            if case=="normal":
                expect(page.locator("#request-title")).to_have_text("Normal application")
                expect(button).to_have_count(0)
                assert not calls
            elif case in ("mixed","duplicate-param"):
                expect(page.locator("#status")).to_be_visible()
                expect(button).to_have_count(0)
                assert not calls
            elif case=="no-session":
                expect(page.locator("#login-panel")).to_be_visible()
                assert not calls
            elif case=="no-grant":
                expect(page.locator("#status")).to_contain_text("нет авторизации")
                expect(button).to_be_hidden()
            else:
                expect(page.locator("#managed-app-name")).to_have_text("Selected app")
                expect(page.locator("#managed-app-account")).to_contain_text("a@example.invalid")
                assert not effects  # No mutation just by opening the link.
                if case=="account-switch":
                    page.evaluate("window.testToken='B'")
                button.click()
                expected={
                    "success":"Авторизация для входа отозвана",
                    "account-switch":"Аккаунт изменился",
                    "lost_ack":"Ответ на отзыв не подтверждён",
                    "unconfirmed":"Отзыв не подтверждён",
                }
                expect(page.locator("#status")).to_contain_text(expected[case])
            assert OTHER in data
            assert len(effects) == (1 if case in ("success","unconfirmed","lost_ack") else 0)
            context.close()
        for case in ("success","unconfirmed","lost_ack","account-switch","mixed","duplicate-param","normal","no-session","no-grant"):
            trial(case)
            print("PASS",case)
        browser.close()


if __name__=="__main__":
    main()
