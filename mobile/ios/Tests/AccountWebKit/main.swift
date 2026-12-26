// Run on macOS with Sources/RoutePolicy.swift. Read-only, memory-only public sign-in check.
// This test opens the existing ordinary forms. It never clicks, types, submits or signs in.
import AppKit
import WebKit

@MainActor final class Check:NSObject, WKNavigationDelegate, WKScriptMessageHandler {
    let win:NSWindow
    var web: WKWebView!
    var step=0
    var language=""
    var attempts=0
    let size=NSRect(x:0,y:0,width:414,height:738)
    override init() {
        win=NSWindow(contentRect:size,styleMask:[.borderless],backing:.buffered,defer:false)
        super.init()
        let config=WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.userContentController.add(self,name:"luchLanguage")
        config.userContentController.add(self,name:"luchWebSignIn")
        for script in [RoutePolicy.signInOptionsScript,RoutePolicy.homeLanguageScript] {
            config.userContentController.addUserScript(WKUserScript(source:script,injectionTime:.atDocumentEnd,forMainFrameOnly:true))
        }
        web=WKWebView(frame:size,configuration:config)
        web.navigationDelegate=self
        win.contentView=web
    }
    func userContentController(_ controller:WKUserContentController,didReceive message:WKScriptMessage) {
        guard message.frameInfo.isMainFrame, let source=message.frameInfo.request.url,
              let current=web.url,RoutePolicy.acceptsHomeLanguage(source,current:current) else { return }
        guard message.name=="luchLanguage",let lang=message.body as? String,["en","ru"].contains(lang)
        else { print("FAIL unexpected native action"); exit(2) }
        language=lang
    }
    func webView(_ webView:WKWebView,decidePolicyFor action:WKNavigationAction,
                 decisionHandler:@escaping(WKNavigationActionPolicy)->Void) {
        guard action.request.httpMethod=="GET",let link=action.request.url,link.host==RoutePolicy.homeHost,
              RoutePolicy.isHomeWorkspace(link) || RoutePolicy.isHomeLanguageConsent(link)
        else { decisionHandler(.cancel);return }
        decisionHandler(.allow)
    }
    func start() {
        language=""
        attempts=0
        web.load(URLRequest(url:RoutePolicy.accountURL(.ru,username:step==1)))
        inspect()
    }
    func inspect() {
        attempts+=1
        guard attempts<=45 else {print("FAIL timeout stage",step);exit(3)}
        DispatchQueue.main.asyncAfter(deadline:.now()+0.4) { [self] in
            guard let u=web.url,!web.isLoading,language=="ru",
                  step==0 ? RoutePolicy.isHomeLanguageConsent(u) : RoutePolicy.isHomeWorkspace(u) else {
                inspect();return
            }
            let probe="""
            (() => {
              const visible = e => !!e && !e.disabled && !e.closest('[hidden]') && !!e.getClientRects().length;
              const q = s => document.querySelector(s);
              const russian = document.documentElement.lang === 'ru';
              const panel = q('#login-panel');
              const google = q('#google-button');
              const email = visible(panel) && visible(q('#email')) && visible(q('#password')) &&
                visible(q('#password-submit')) && visible(google) &&
                google.innerText.includes('открыть сайт') &&
                q('#password-submit').getBoundingClientRect().top < google.getBoundingClientRect().top;
              const username = visible(q('#login-pane')) && visible(q('#login-form [name=username]')) &&
                visible(q('#login-form [name=password]')) && visible(q('#login-form button[type=submit]'));
              return [russian, email, username, document.documentElement.scrollWidth <= innerWidth+1];
            })()
            """
            web.evaluateJavaScript(probe) { [self] result,error in
                guard let flags=result as? [Bool], flags.count==4 else { print("FAIL probe");exit(4) }
                if !flags[0] || !flags[step+1] || !flags[3] {
                    if attempts%6==0 {print("waiting",step,flags)}
                    inspect();return
                }
                print("PASS",step==0 ? "Home → email" : "Home → username","lang=ru, visible and enabled, no horizontal overflow")
                if step==1 { exit(0) }
                step=1
                start()
            }
        }
    }
}
@main struct AccountWebKit {
    @MainActor static func main() {
        let app=NSApplication.shared
        app.setActivationPolicy(.prohibited)
        let check=Check()
        check.start()
        withExtendedLifetime(check) { app.run() }
    }
}
