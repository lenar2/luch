"""Run the compiled WebKit user scripts in isolated, network-free iPhone-sized fixtures."""
from pathlib import Path
import tempfile, os, json, subprocess
from playwright.sync_api import sync_playwright
base=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as tmp:
    tool=Path(tmp)/"actions"
    subprocess.run([os.environ.get("SWIFTC","swiftc"),"-j1",base/"Sources/RoutePolicy.swift",
                    base/"Tests/ActionScripts/main.swift","-o",tool],check=True)
    scripts=json.loads(subprocess.check_output([tool]))
html="""<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width, initial-scale=1"></head>
<body><section id="login-panel">
<button id="google-button"><svg width="12" height="12"></svg><span data-ru="Войти через Google">Continue with Google</span></button>
<div class="separator">or</div><details class="email-options" open><summary>Email</summary>
<button id="password-submit">Sign in</button></details></section><button id="google-signin">Google</button>
<section id="workspace" hidden><div data-page="overview">Home</div></section>
<script>
window.events=[];
window.webkit={messageHandlers:{luchWebSignIn:{postMessage:v=>events.push(v)},
luchLanguage:{postMessage:v=>events.push(v)},luchHomeReady:{postMessage:v=>events.push(v)}}};
for(const id of ['google-button','google-signin','password-submit'])
document.getElementById(id).addEventListener('click',()=>events.push(id));
</script></body></html>"""
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=os.environ.get('CHROMIUM','/usr/bin/chromium'),headless=True)
    page=browser.new_page(viewport={"width":414,"height":818},has_touch=True,is_mobile=True)
    unexpected=[]
    def intercept(route):
        if route.request.resource_type=='document' and route.request.method=='GET':
            route.fulfill(status=200,content_type='text/html',body=html)
        else:
            unexpected.append(route.request.resource_type)
            route.abort()
    page.route("**/*",intercept)
    def enter(path):
        page.goto("https://luchone.com"+path if path.startswith("/") else path)
        for k in ["language","ready","signin"]:
            page.evaluate(scripts[k])
    for path in ["/identity/consent?entry=home&lang=ru","/browser-bridge-v1/oauth/consent?entry=home&lang=ru","/home/?lang=ru&legacy=1"]:
        enter(path)
        assert page.evaluate("events")==[]
        page.evaluate("document.documentElement.lang='ru'")
        button='#google-signin' if 'legacy' in path else '#google-button'
        if button=='#google-button':
            assert page.locator('#password-submit').bounding_box()['y'] < page.locator(button).bounding_box()['y']
        assert 'открыть сайт' in page.locator(button).inner_text()
        page.evaluate("s=>document.querySelector(s).click()",button)
        assert page.evaluate("events")==['ru']
        page.tap(button)
        assert page.evaluate("events")==['ru','website']
        assert page.locator(button).is_enabled()
        page.tap("#password-submit")
        assert page.evaluate("events.at(-1)")=='password-submit'
        page.evaluate("document.documentElement.lang='en'")
        assert page.evaluate("events.at(-1)")=='en'
        print("PASS ordinary form, language, Google choice, enabled password",path)
    for path in ["/identity/consent?entry=home&authorization_id=fixture","/identity/consent?entry=home&entry=home",
                 "/identity/consent?entry=home&code=fixture","https://luchone.com.example/identity/consent?entry=home",
                 "/home/api/state","/home/?lang=ru"]:
        enter(path)
        page.tap("#google-button")
        assert page.evaluate("events.at(-1)")=='google-button'
        print("PASS no intervention",path)
    enter("/home/?lang=ru&login=ok")
    page.evaluate("document.documentElement.lang='ru'")
    assert page.evaluate("events")==['ru']
    page.evaluate("document.getElementById('workspace').hidden=false")
    page.wait_for_function("events.includes('ready')",timeout=1200)
    assert page.evaluate("events")==['ru','ready']
    assert unexpected==[]
    print("PASS workspace ready only after visible section. No login, network, grants or submission.")
    browser.close()
