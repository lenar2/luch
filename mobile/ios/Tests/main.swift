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
var firstSelection = RoutePolicy.InitialHomeSelection()
check(firstSelection.take(at: RoutePolicy.home) == nil, "cold load without selection has no action")
firstSelection.select(.section(.browser, nil))
firstSelection.select(.section(.assistants, .accountChat))
check(firstSelection.take(at: RoutePolicy.home) == .section(.assistants, .accountChat), "latest initial native navigation replaces earlier tap")
check(firstSelection.take(at: RoutePolicy.home) == nil, "initial selection consumed once")
firstSelection.select(.account)
check(firstSelection.take(at: url("https://luch.lenarsalimov.ru/home/")) == .account, "account opens after current canonical redirect")
firstSelection.select(.section(.browser, nil))
check(firstSelection.take(at: url("https://axeudbiyabdqtdvjjhns.supabase.co/auth/v1/oauth/authorize")) == nil, "issuer does not execute Home navigation")
check(firstSelection.take(at: RoutePolicy.home) == nil, "issuer outcome cannot replay old selection")
firstSelection.select(.account)
firstSelection.discard()
check(firstSelection.take(at: RoutePolicy.home) == nil, "explicit departure or failed load clears selection")
firstSelection.select(.section(.activity, nil))
check(firstSelection.take(at: nil) == nil, "no document means no pending navigation replay")
firstSelection.select(.section(.check, nil))
check(firstSelection.take(at: url("https://luchone.com/home/api/state")) == nil, "API response is not a workspace")

let consentRU = url("https://luchone.com/browser-bridge-v1/oauth/consent?entry=home&lang=ru")
let consentEN = url("https://luchone.com/browser-bridge-v1/oauth/consent?entry=home&lang=en")
check(RoutePolicy.acceptsHomeLanguage(consentRU, current: consentRU), "canonical RU consent locale")
check(RoutePolicy.acceptsHomeLanguage(consentEN, current: consentEN), "canonical EN consent locale")
check(!RoutePolicy.acceptsHomeLanguage(consentRU, current: consentEN), "late RU message cannot overwrite current EN")
check(!RoutePolicy.acceptsHomeLanguage(consentEN, current: consentRU), "late EN message cannot overwrite current RU")
check(!RoutePolicy.acceptsHomeLanguage(consentRU, current: RoutePolicy.home), "consent cannot update workspace")
check(!RoutePolicy.acceptsHomeLanguage(RoutePolicy.home, current: consentRU), "workspace cannot update consent")
check(!RoutePolicy.isHomeWorkspace(consentRU), "consent is not task workspace")
check(RoutePolicy.acceptsHomeLanguage(RoutePolicy.home, current: RoutePolicy.home), "canonical Home locale")
let legacyHome = url("https://luch.lenarsalimov.ru/home/")
check(RoutePolicy.acceptsHomeLanguage(legacyHome, current: legacyHome), "legacy Home locale")
check(!RoutePolicy.acceptsHomeLanguage(legacyHome, current: RoutePolicy.home), "old origin cannot update current Home")
for invalid in [
    "https://luch.lenarsalimov.ru/browser-bridge-v1/oauth/consent?entry=home",
    "https://evil.example/browser-bridge-v1/oauth/consent?entry=home",
    "https://luchone.com/browser-bridge-v1/oauth/consent?entry=other",
    "https://luchone.com/browser-bridge-v1/oauth/consent?entry=home&authorization_id=",
    "https://luchone.com/browser-bridge-v1/oauth/consent?entry=home&entry=other",
    "https://luchone.com/browser-bridge-v1/oauth/consent?entry=home&authorization_id=x",
    "https://luchone.com/home/api/state",
    "http://luchone.com/browser-bridge-v1/oauth/consent?entry=home",
    "https://luchone.com:444/browser-bridge-v1/oauth/consent?entry=home",
    "https://luchone.com/browser-bridge-v1/oauth/consent?entry=home&entry=home"
] {
    let candidate = url(invalid)
    check(!RoutePolicy.acceptsHomeLanguage(candidate, current: candidate), "reject locale bridge for " + invalid)
}

// HEA A5: ordinary Home consent must retain the latest explicit destination,
 // not navigate away from the sign-in form or execute a task.
var consentSelection = RoutePolicy.InitialHomeSelection()
check(consentSelection.selectDuringHomeConsent(.section(.browser, nil), at: consentRU), "ordinary RU consent retains Browser")
check(consentSelection.selectDuringHomeConsent(.section(.assistants, .accountChat), at: consentEN), "latest explicit AI choice after language change")
check(consentSelection.take(at: RoutePolicy.home) == .section(.assistants, .accountChat), "return Home consumes latest selection only")
check(consentSelection.take(at: RoutePolicy.home) == nil, "no second execution")
check(consentSelection.selectDuringHomeConsent(.account, at: consentRU), "account while consent retains intent")
for invalid in [
    "https://luchone.com/browser-bridge-v1/oauth/consent?entry=home&authorization_id=x",
    "https://luchone.com/browser-bridge-v1/oauth/consent?entry=other",
    "https://luchone.com/browser-bridge-v1/oauth/consent?entry=home&entry=home",
    "https://evil.example/browser-bridge-v1/oauth/consent?entry=home",
    "https://luch.lenarsalimov.ru/browser-bridge-v1/oauth/consent?entry=home",
    "https://luchone.com/home/api/state",
    "https://luchone.com/home/",
    "https://luchone.com:444/browser-bridge-v1/oauth/consent?entry=home",
    "http://luchone.com/browser-bridge-v1/oauth/consent?entry=home"
] {
    check(!consentSelection.selectDuringHomeConsent(.section(.check, nil), at: url(invalid)), "reject navigation staging on " + invalid)
}
check(!consentSelection.selectDuringHomeConsent(.section(.check, nil), at: nil), "reject nil")
check(consentSelection.take(at: RoutePolicy.home) == .account, "rejected routes cannot replace prior intent")
check(consentSelection.selectDuringHomeConsent(.section(.activity, nil), at: consentRU), "retain History")
consentSelection.discard()
check(consentSelection.take(at: RoutePolicy.home) == nil, "departure/failure clears pending intent")
check(consentSelection.selectDuringHomeConsent(.section(.activity, nil), at: consentRU), "retain new History")
check(consentSelection.take(at: consentRU) == nil, "consent cannot execute workspace action")
check(consentSelection.take(at: RoutePolicy.home) == nil, "invalid direct consumption never replays")
// HEA A6: ordinary saved files use the existing result list, not the UUID form.
let savedFilesScript = RoutePolicy.homeSectionScript(.assistants, focus: .savedJobs)
check(savedFilesScript.contains("home-core-jobs-refresh"), "saved files focus existing recent-job control")
check(savedFilesScript.contains("home-core-panel"), "saved files focus connection panel when list is unavailable")
check(!savedFilesScript.contains("home-core-artifact-id") && !savedFilesScript.contains("home-core-artifact-download"), "no automatic file operation or UUID form")
var fileSelection = RoutePolicy.InitialHomeSelection()
check(fileSelection.selectDuringHomeConsent(.section(.assistants, .savedJobs), at: consentRU), "saved files navigation retained across consent")
check(fileSelection.take(at: RoutePolicy.home) == .section(.assistants, .savedJobs), "same saved files intent after Home return")
check(fileSelection.take(at: RoutePolicy.home) == nil, "saved files navigation consumed once")
let ordinary = url("https://luchone.com/identity/consent?entry=home&lang=ru")
check(RoutePolicy.isHomeLanguageConsent(ordinary), "December canonical identity route")
check(!RoutePolicy.acceptsHomeLanguage(ordinary, current: consentRU), "no stale cross-document language")
for suffix in ["&authorization_id=x","&entry=home"] {
    check(!RoutePolicy.isHomeLanguageConsent(url(ordinary.absoluteString + suffix)), "reject invalid consent")
}
let long = RoutePolicy.filename(String(repeating:"🌱", count:140)+".pdf")
check(long.utf8.count <= 240 && long.hasSuffix(".pdf"), "keep Unicode extension under filesystem limit")
check(RoutePolicy.isLive(url("https://luchone.com/home/telegram/oauth/agent/app/?entry=home")), "Live only on official panel")
check(!RoutePolicy.isLive(url("https://luchone.com.evil.example/home/telegram/oauth/agent/app/")), "deny foreign Live")
let suite = "P029-language-tests-" + UUID().uuidString
let preferences = UserDefaults(suiteName:suite)!
defer { preferences.removePersistentDomain(forName:suite) }
check(RoutePolicy.HomeLanguage.initial(preferences) == .ru, "Russian before Home is reachable")
RoutePolicy.HomeLanguage.ru.alternate.remember(preferences)
check(RoutePolicy.HomeLanguage.initial(preferences) == .en, "English choice survives restart")
RoutePolicy.HomeLanguage.en.alternate.remember(preferences)
check(RoutePolicy.HomeLanguage.initial(preferences) == .ru, "back to Russian")
check(RoutePolicy.accountURL(.ru).absoluteString == "https://luchone.com/home/?lang=ru", "open existing identity in Russian")
check(RoutePolicy.accountURL(.en,username:true).absoluteString == "https://luchone.com/home/?lang=en&legacy=1", "username form")
check(RoutePolicy.canFinishSignIn(at:RoutePolicy.accountURL(.ru,username:true)), "username login can finish in place")
check(RoutePolicy.canFinishSignIn(at:url("https://luchone.com/home/?login=ok&lang=ru")), "issuer returned Home")
for value in ["https://luchone.com/home/?login=failed","https://luchone.com/home/?login=ok&login=failed","https://luchone.com/home/?state=test","https://luchone.com/home/?error=rejected","https://luchone.com/home/?code=test","https://luchone.com/home/api/state","https://luchone.com/identity/consent?entry=home","https://luch.lenarsalimov.ru/home/","https://luchone.com.example/home/"] {
    check(!RoutePolicy.canFinishSignIn(at:url(value)), "ignore unverified return " + value)
}
print("\(count)/\(count) passed")
