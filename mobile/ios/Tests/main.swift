import Foundation

var count = 0
func check(_ value: @autoclosure () -> Bool, _ label: String) {
    guard value() else { fatalError("FAIL \(label)") }
    count += 1
    print("PASS \(label)")
}
func url(_ value: String) -> URL { URL(string: value)! }
let id = "00112233-4455-6677-8899-aabbccddeeff"
check(RoutePolicy.trusted(RoutePolicy.home), "existing Home")
check(RoutePolicy.trusted(RoutePolicy.assistants), "Home task pane")
check(RoutePolicy.trusted(RoutePolicy.activity), "Home activity pane")
check(RoutePolicy.trusted(RoutePolicy.companion), "ordinary canonical companion")
check(RoutePolicy.companion.absoluteString == "https://api.lenarsalimov.ru/browser-bridge-v1/iphone/?brand=39", "direct deployed canonical route")
check(RoutePolicy.isCompanionWorkspace(RoutePolicy.companion), "canonical companion workspace")
check(RoutePolicy.isCompanionWorkspace(url("https://api.lenarsalimov.ru/browser-bridge-v1/iphone?brand=39")), "legacy callback remains accepted")
check(!RoutePolicy.isCompanionWorkspace(url("https://api.lenarsalimov.ru/browser-bridge-v1/iphone/app.js")), "not a companion asset")
check(!RoutePolicy.isCompanionWorkspace(url("https://evil.example/browser-bridge-v1/iphone/")), "not a foreign companion")
check(RoutePolicy.companionMediaScript.contains("quickFiles") && RoutePolicy.companionMediaScript.contains("quickSync"), "exact existing PWA controls")
check(!RoutePolicy.companionMediaScript.contains(".click(") && !RoutePolicy.companionMediaScript.contains("fetch("), "no automatic file selection or upload")
check(RoutePolicy.trusted(url("https://api.lenarsalimov.ru/browser-bridge-v1/iphone/?brand=39&x=a%2Bb#anchor")), "canonical redirect")
check(RoutePolicy.trusted(url("https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1/oauth/authorize?state=synthetic")), "existing issuer")
check(RoutePolicy.trusted(url("https://luch.lenarsalimov.ru/home/api/core/callback?code=synthetic")), "existing callback")
check(!RoutePolicy.trusted(url("http://luch.lenarsalimov.ru/home/")), "no plaintext")
check(!RoutePolicy.trusted(url("https://luch.lenarsalimov.ru.example.org/home/")), "no lookalike")
check(!RoutePolicy.trusted(url("https://luch.lenarsalimov.ru@evil.example/")), "no userinfo confusion")
check(!RoutePolicy.trusted(url("https://user@luch.lenarsalimov.ru/home/")), "no embedded userinfo")
check(!RoutePolicy.trusted(url("https://luch.lenarsalimov.ru:444/home/")), "no alternate port")
check(RoutePolicy.externalHTTPS(url("https://example.org/")), "external link")
check(!RoutePolicy.externalHTTPS(url("javascript:alert(1)")), "no script link")
check(RoutePolicy.artifact(id)?.absoluteString == "https://luchone.com/home/api/core/artifacts/" + id, "exact account-owned file route")
check(RoutePolicy.artifact("../other") == nil, "reject non-job identifier")
check(RoutePolicy.artifact("  " + id.uppercased() + "\n") == RoutePolicy.artifact(id), "normalize UUID only")
check(RoutePolicy.isArtifact(RoutePolicy.artifact(id)!), "recognize artifact response")
check(!RoutePolicy.isArtifact(url("https://evil.example/home/api/core/artifacts/" + id)), "no foreign receipt")
check(RoutePolicy.downloadAllowed(url("blob:https://luch.lenarsalimov.ru/" + id)), "existing Home blob link")
check(!RoutePolicy.downloadAllowed(url("blob:https://evil.example/" + id)), "no foreign blob")
check(!RoutePolicy.downloadAllowed(url("https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1/oauth/authorize")), "issuer not file source")
check(RoutePolicy.filename("report.pdf") == "report.pdf", "normal filename")
check(RoutePolicy.filename("../a\\b:c\n") == ".._a_b_c_", "filename confined")
check(RoutePolicy.filename("..") == "LUCH-file", "invalid name fallback")
check(RoutePolicy.isHomeWorkspace(RoutePolicy.home), "exact workspace page")
check(!RoutePolicy.isHomeWorkspace(url("https://luch.lenarsalimov.ru/home/api/state")), "not a workspace API")
check(RoutePolicy.homeSection(.assistants, current: url("https://luch.lenarsalimov.ru/home/?lang=ru&code=synthetic")).absoluteString == "https://luch.lenarsalimov.ru/home/?lang=ru#assistants", "retain language only")
check(RoutePolicy.homeSection(.overview, current: RoutePolicy.activity) == RoutePolicy.home, "return to overview")
check(RoutePolicy.homeSection(.activity, current: url("https://evil.example/?lang=ru")) == RoutePolicy.activity, "no foreign route state")
check(RoutePolicy.homeSection(.check, current: RoutePolicy.home).fragment == "check", "existing website task section")
check(RoutePolicy.homeSection(.permissions, current: RoutePolicy.home).fragment == "permissions", "existing permissions section")
check(RoutePolicy.artifactAction(id)?.contains(id) == true, "canonical job passed to existing form")
check(RoutePolicy.artifactAction("');alert(1);//") == nil, "no script interpolation from invalid ID")
check(RoutePolicy.artifactAction(id)?.contains("button.disabled") == true, "existing disabled state honored")
check(RoutePolicy.artifactAction(id)?.contains("form.hidden") == true, "existing hidden form honored")
check(RoutePolicy.artifactAction(id)?.contains("fetch(") == false, "no parallel independent file request")
for action in RoutePolicy.CoreAction.allCases {
    let script = RoutePolicy.coreActionScript(action)
    check(script.contains(action.rawValue), "exact existing Home action \(action.rawValue)")
    check(script.contains("!pane.contains(button)") && script.contains("!x.disabled"), "visible enabled owned pane \(action.rawValue)")
    check(!script.contains("fetch("), "no second task submission path \(action.rawValue)")
}
check(RoutePolicy.homeSection(.browser, current: RoutePolicy.home).absoluteString == "https://luchone.com/home/#browser", "canonical direct browser entry")
check(RoutePolicy.homeSection(.browser, current: url("https://luch.lenarsalimov.ru/home/?lang=ru&code=synthetic#assistants")).absoluteString == "https://luch.lenarsalimov.ru/home/?lang=ru#browser", "browser keeps supported language only")
check(RoutePolicy.isHomeWorkspace(RoutePolicy.homeSection(.browser, current: RoutePolicy.home)), "browser same trusted Home document")
check(RoutePolicy.homeSectionScript(.browser).contains("data-go=\"browser\""), "exact existing browser navigation control")
check(!RoutePolicy.homeSectionScript(.browser).contains("db-open") && !RoutePolicy.homeSectionScript(.browser).contains("db-control"), "no automatic cloud open or control transfer")
check(RoutePolicy.homeSectionScript(.assistants, focus: .accountChat).contains("account-chat-panel"), "existing account chat panel")
check(!RoutePolicy.homeSectionScript(.assistants, focus: .accountChat).contains("account-chat-send"), "no automatic AI send")
for background in [false, true] {
    for began in [false, true] {
        for active in [false, true] {
            let expected = background || (began && active)
            check(RoutePolicy.voiceShouldInterrupt(sceneIsBackground: background, audioInterruptionBegan: began, audioActive: active) == expected, "voice lifecycle background=\(background) began=\(began) active=\(active)")
        }
    }
}
check(RoutePolicy.home.absoluteString == "https://luchone.com/home/", "canonical initial Home")
check(RoutePolicy.isHomeWorkspace(url("https://luch.lenarsalimov.ru/home/")), "current legacy redirect accepted")
check(RoutePolicy.homeSection(.activity, current: url("https://luchone.com/home/?lang=ru&code=synthetic")).absoluteString == "https://luchone.com/home/?lang=ru#activity", "canonical same-origin navigation retains language only")
check(RoutePolicy.homeSection(.overview, current: url("https://luch.lenarsalimov.ru/home/#browser")).absoluteString == "https://luch.lenarsalimov.ru/home/", "legacy same-origin navigation retains account origin")
check(RoutePolicy.isArtifact(url("https://luch.lenarsalimov.ru/home/api/core/artifacts/" + id)), "legacy artifact response remains valid")
check(RoutePolicy.downloadAllowed(url("blob:https://luchone.com/" + id)), "canonical Home blob link")
check(!RoutePolicy.trusted(url("https://luchone.com.evil.example/home/")), "no canonical lookalike")
check(!RoutePolicy.trusted(url("https://user@luchone.com/home/")), "no canonical userinfo")
check(!RoutePolicy.trusted(url("https://luchone.com:444/home/")), "no canonical alternate port")
check(!RoutePolicy.isHomeWorkspace(url("https://luchone.com/home/api/state")), "canonical API is not a workspace")
check(!RoutePolicy.downloadAllowed(url("blob:https://luchone.com.evil.example/" + id)), "no foreign canonical blob")
check(RoutePolicy.homeLanguageScript.contains("'https://luchone.com','https://luch.lenarsalimov.ru'"), "both exact Home language origins")
print("\(count)/\(count) passed")
