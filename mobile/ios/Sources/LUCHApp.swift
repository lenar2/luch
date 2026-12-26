import SwiftUI
import WebKit
import UIKit
import AVFoundation
import Speech

struct ExportedFile: Identifiable {
    let id = UUID()
    let url: URL
    let lease: String
}


@MainActor
final class VoiceBridge: NSObject, WKScriptMessageHandler {
    weak var web: WKWebView?
    private var id: String?
    private var engine: AVAudioEngine?
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var task: SFSpeechRecognitionTask?
    private var recognizer: SFSpeechRecognizer?
    private var latest = ""
    private var tap = false
    private var audioActive = false
    private var stopping = false
    private var deadline: Task<Void, Never>?

    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame,
              let source = message.frameInfo.request.url, RoutePolicy.isHomeWorkspace(source),
              let current = web?.url, RoutePolicy.isHomeWorkspace(current),
              let body = message.body as? [String: String], let action = body["action"],
              let incoming = body["id"], UUID(uuidString: incoming) != nil else { return }
        if action == "start", let language = body["lang"], ["ru-RU", "en-US"].contains(language) {
            guard id == nil else { return }
            id = incoming; latest = ""; stopping = false
            Task { @MainActor [weak self] in await self?.begin(incoming, language) }
        } else if id == incoming {
            if action == "stop" { stop(incoming) }
            else if action == "cancel" { cancel() }
        }
    }

    private func emit(_ incoming: String, _ state: String, _ value: String = "") {
        guard let web, let url = web.url, RoutePolicy.isHomeWorkspace(url) else { return }
        web.callAsyncJavaScript("window.LUCHVoice?.receive(id,state,value)", arguments: ["id":incoming,"state":state,"value":value], in: nil, in: .page, completionHandler: nil)
    }

    private func begin(_ incoming: String, _ language: String) async {
        let authorized = await withCheckedContinuation { (c: CheckedContinuation<SFSpeechRecognizerAuthorizationStatus, Never>) in
            SFSpeechRecognizer.requestAuthorization { c.resume(returning: $0) }
        }
        guard id == incoming, !stopping else { return }
        guard authorized == .authorized else { complete(incoming, "error", "Speech recognition permission denied / Нет разрешения на распознавание речи"); return }
        let audio = AVAudioSession.sharedInstance()
        let microphone = await withCheckedContinuation { (c: CheckedContinuation<Bool,Never>) in
            audio.requestRecordPermission { c.resume(returning: $0) }
        }
        guard id == incoming, !stopping else { return }
        guard microphone else { complete(incoming, "error", "Microphone permission denied / Нет разрешения на микрофон"); return }
        guard let speech = SFSpeechRecognizer(locale: Locale(identifier: language)), speech.isAvailable else {
            complete(incoming, "error", "Speech service unavailable / Распознавание недоступно"); return
        }
        do {
            try audio.setCategory(.record, mode: .measurement, options: [])
            try audio.setActive(true); audioActive = true
            let e = AVAudioEngine()
            let r = SFSpeechAudioBufferRecognitionRequest()
            r.shouldReportPartialResults = true
            if speech.supportsOnDeviceRecognition { r.requiresOnDeviceRecognition = true }
            engine=e; request=r; recognizer=speech
            let input=e.inputNode, format=input.outputFormat(forBus:0)
            guard format.sampleRate > 0, format.channelCount > 0 else {
                complete(incoming, "error", "No microphone input / Нет входа микрофона"); return
            }
            input.installTap(onBus:0,bufferSize:1024,format:format) { buffer,_ in r.append(buffer) }
            tap=true
            task=speech.recognitionTask(with:r) { [weak self] result,error in
                let value=result?.bestTranscription.formattedString
                let final=result?.isFinal == true
                let failed=error != nil
                Task { @MainActor [weak self] in
                    guard let self, self.id == incoming else { return }
                    if let value { self.latest=value }
                    if final || (failed && self.stopping && !self.latest.isEmpty) { self.complete(incoming,"result",self.latest) }
                    else if failed { self.complete(incoming,"error","Speech recognition failed / Ошибка распознавания") }
                }
            }
            e.prepare(); try e.start(); emit(incoming,"listening")
        } catch { complete(incoming,"error","Could not start microphone / Не удалось включить микрофон") }
    }

    private func stop(_ incoming: String) {
        guard id == incoming, !stopping else { return }
        stopping=true
        guard let request else { complete(incoming,"error","Recording canceled / Запись отменена"); return }
        stopAudio(); request.endAudio()
        deadline = Task { @MainActor [weak self] in
            try? await Task.sleep(nanoseconds: 4_000_000_000)
            guard !Task.isCancelled, let self, self.id == incoming else { return }
            if self.latest.isEmpty { self.complete(incoming,"error","No speech recognized / Речь не распознана") }
            else { self.complete(incoming,"result",self.latest) }
        }
    }
    private func stopAudio() {
        engine?.stop()
        if tap { engine?.inputNode.removeTap(onBus:0); tap=false }
    }
    private func complete(_ incoming: String, _ state: String, _ value: String) {
        guard id == incoming else { return }
        cancel(); emit(incoming,state,value)
    }
    func cancel() {
        id=nil; deadline?.cancel(); deadline=nil
        stopAudio(); request?.endAudio(); task?.cancel()
        task=nil; request=nil; engine=nil; recognizer=nil
        if audioActive { try? AVAudioSession.sharedInstance().setActive(false,options:.notifyOthersOnDeactivation); audioActive=false }
        latest=""; stopping=false
    }
    func interrupt() {
        guard let incoming=id else { return }
        // The original Home editor validates its active recording and input
        // before inserting the result. A partial phrase is never submitted.
        if latest.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty {
            complete(incoming,"error","Recording interrupted / Запись прервана")
        } else {
            complete(incoming,"result",latest)
        }
    }
    func audioInterruption(_ notification: Notification) {
        let type = (notification.userInfo?[AVAudioSessionInterruptionTypeKey] as? NSNumber)?.uintValue
        guard RoutePolicy.voiceShouldInterrupt(audioInterruptionBegan: type == AVAudioSession.InterruptionType.began.rawValue, audioActive: audioActive) else { return }
        interrupt()
    }
}

@MainActor
final class HomeLanguageBridge: NSObject, WKScriptMessageHandler {
    weak var session: BrowserSession?
    func userContentController(_ userContentController: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame,
              let source = message.frameInfo.request.url,
              let session, let current = session.web.url,
              let value = message.body as? String else { return }
        if message.name == "luchWebSignIn", value == "website",
           source == current, current.host == RoutePolicy.homeHost,
           RoutePolicy.isHomeLanguageConsent(current) || RoutePolicy.isHomeWorkspace(current) {
            session.webSignInChoice = true
            return
        }
        if message.name == "luchGuestOffer", value == "changed", source == current,
           RoutePolicy.isHomeWorkspace(current) || RoutePolicy.isHomeLanguageConsent(current) {
            session.refreshGuestOffer()
            return
        }
        if message.name == "luchHomeReady", value == "ready",
           RoutePolicy.isHomeWorkspace(source), RoutePolicy.isHomeWorkspace(current),
           source.host == current.host {
            if !session.loading && RoutePolicy.canFinishSignIn(at:current) { session.readyCount += 1 }
            session.resumePostLoginSelection()
            return
        }
        if message.name == "luchLanguage", RoutePolicy.acceptsHomeLanguage(source, current: current),
           let language = RoutePolicy.HomeLanguage(rawValue: value) {
            session.updateHomeLanguage(language)
        }
    }
}

// A cold Home load can navigate to canonical consent before its finish callback.
// This stores only the latest explicit destination, never a task or auth action.
private struct NativeHomeLoadIntent {
    private var pending: RoutePolicy.HomeDestination?
    private(set) var consentTarget: URL?
    mutating func select(_ destination: RoutePolicy.HomeDestination) { pending = destination }
    mutating func discardChoice() { pending = nil }
    mutating func clearConsentTarget() { consentTarget = nil }
    mutating func discard() { discardChoice(); clearConsentTarget() }
    mutating func carryToConsent(at url: URL?) -> RoutePolicy.HomeDestination? {
        guard let url, RoutePolicy.isHomeLanguageConsent(url) else { return nil }
        consentTarget = url
        defer { discardChoice() }
        return pending
    }
    mutating func take(at url: URL?) -> RoutePolicy.HomeDestination? {
        defer { discardChoice() }
        guard let url, RoutePolicy.isHomeWorkspace(url) else { return nil }
        return pending
    }
}

@MainActor
final class BrowserSession: NSObject, ObservableObject, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    @Published var status: (en: String, ru: String)? = nil
    @Published private(set) var homeLanguage: RoutePolicy.HomeLanguage = .initial()
    @Published var webSignInChoice = false
    @Published var readyCount = 0
    @Published var usernameMode = false
    @Published var canGoBack = false
    func updateHomeLanguage(_ language: RoutePolicy.HomeLanguage) { homeLanguage = language }
    @Published var loading = false
    @Published private(set) var offersGuestTask = false
    private var guestOfferGeneration = 0

    // Only the visible ordinary sign-in surface offers the existing public task.
    // No new native task, account, browser session or submission is created.
    private static let guestOfferProbe = """
    (()=>{const visible=x=>!!x&&!x.closest('[hidden]')&&!!x.getClientRects().length;const home=['https://luchone.com','https://luch.lenarsalimov.ru'].includes(location.origin)&&location.pathname==='/home/';const p=new URLSearchParams(location.search);const consent=location.origin==='https://luchone.com'&&['/identity/consent','/browser-bridge-v1/oauth/consent'].includes(location.pathname)&&p.getAll('entry').length===1&&p.get('entry')==='home'&&!p.has('authorization_id');if(home)return !visible(document.getElementById('workspace'))&&(visible(document.getElementById('google-signin'))||visible(document.getElementById('login-pane')));if(consent)return visible(document.getElementById('login-panel'))&&!visible(document.getElementById('consent-panel'));return false;})()
    """

    private func clearGuestOffer() {
        guestOfferGeneration += 1
        offersGuestTask = false
    }
    private static let guestOfferObserver = """
    (() => {
      const probe = () => \(guestOfferProbe);
      let previous, scheduled = false;
      const inspect = () => {
        scheduled = false;
        const next = probe();
        if (next === previous) return;
        previous = next;
        window.webkit?.messageHandlers?.luchGuestOffer?.postMessage('changed');
      };
      const schedule = () => {
        if (!scheduled) { scheduled = true; Promise.resolve().then(inspect); }
      };
      const home = ['https://luchone.com','https://luch.lenarsalimov.ru'].includes(location.origin) && location.pathname === '/home/';
      const q = new URLSearchParams(location.search);
      const consent = location.origin === 'https://luchone.com' && ['/identity/consent','/browser-bridge-v1/oauth/consent'].includes(location.pathname) && q.getAll('entry').length === 1 && q.get('entry') === 'home' && !q.has('authorization_id');
      if (!home && !consent) return;
      new MutationObserver(schedule).observe(document.documentElement, {subtree:true, childList:true, attributes:true, attributeFilter:['hidden','class','style']});
      schedule();
    })()
    """

    func refreshGuestOffer() {
        guard !loading, let current = web.url,
              RoutePolicy.isHomeWorkspace(current) || RoutePolicy.isHomeLanguageConsent(current) else { return }
        guestOfferGeneration += 1
        let generation = guestOfferGeneration
        web.evaluateJavaScript(Self.guestOfferProbe) { [weak self] value, error in
            guard let self, self.guestOfferGeneration == generation, !self.loading,
                  self.web.url == current else { return }
            self.offersGuestTask = error == nil && (value as? Bool) == true
        }
    }

    @Published var exported: ExportedFile?
    private var destinations: [ObjectIdentifier: ExportedFile] = [:]
    private var exportEpoch = 0

    // A non-secret document nonce is all the native layer sees. Check the
    // current Home login before creating the destination and before each sheet.
    private func exportLease(_ expected: String? = nil, response: URL? = nil) async -> String? {
        guard let current = web.url else { return nil }
        if RoutePolicy.isCompanionWorkspace(current) {
            // The public Shortcuts template contains no account data.
            // Private exports must always obtain a validated Home binding.
            let template = "public-template-" + String(exportEpoch)
            if let expected { return expected == template ? template : nil }
            guard response?.absoluteString == "https://api.lenarsalimov.ru/browser-bridge-v1/iphone/LUCH-iPhone-Sync.shortcut" else { return nil }
            return template
        }
        guard RoutePolicy.isHomeWorkspace(current) || RoutePolicy.isLive(current) else { return nil }
        let js = """
        const r = await fetch('/home/api/state',{credentials:'same-origin',cache:'no-store',redirect:'error'});
        if(!r.ok) return null;
        const s = await r.json();
        if(!s.authenticated || !s.username || !s.csrf) return null;
        const proof = await fetch('/home/api/core/tasks/history',{method:'POST',
            headers:{'Content-Type':'application/json','X-LUCH-CSRF':s.csrf},
            credentials:'same-origin',cache:'no-store',redirect:'error',body:'{}'});
        if(!proof.ok) return null;
        const h = await proof.json();
        if(!h.scope) return null;
        const account = JSON.stringify([s.username,s.csrf,h.scope]);
        if(!window.__luchExport || window.__luchExport.account !== account) {
            window.__luchExport={account,nonce:crypto.randomUUID()};
        }
        return window.__luchExport.nonce;
        """
        let value: Any? = await withCheckedContinuation { continuation in
            web.callAsyncJavaScript(js, arguments:[:], in:nil, in:.defaultClient,completionHandler:{ result in
                continuation.resume(returning:try? result.get())
            })
        }
        guard let lease = value as? String, expected == nil || expected == lease else { return nil }
        return lease
    }

    func clearExports() {
        exportEpoch += 1
        for item in waiting + Array(destinations.values) { cleanup(item.url) }
        waiting.removeAll()
        destinations.removeAll()
        exported = nil
        if let sharing { cleanup(sharing) }
        sharing = nil
    }
    private var checkingExport = false
    private func offerNext() {
        guard sharing == nil, !waiting.isEmpty, !checkingExport else { return }
        let item = waiting.removeFirst(), epoch = exportEpoch
        checkingExport = true
        Task { @MainActor in
            let lease = await exportLease(item.lease)
            checkingExport = false
            guard epoch == exportEpoch, lease == item.lease else {
                cleanup(item.url)
                status = ("File owner could not be verified.", "Владелец файла не подтверждён.")
                offerNext()
                return
            }
            sharing = item.url
            exported = item
            status = ("File received. Choose where to save or share it.", "Файл получен. Выберите, где его сохранить.")
        }
    }

    func stopLive(background:Bool=false) {
        voice.interrupt()
        web.evaluateJavaScript("window.LUCHLive?.instance?.stop(undefined,\(background ? "true" : "false"))")
        web.setMicrophoneCaptureState(.none, completionHandler: nil)
    }

    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        guard type == .microphone, frame.isMainFrame, origin.protocol == "https",
              origin.host == RoutePolicy.homeHost, [0,443].contains(origin.port),
              let url = webView.url, RoutePolicy.isLive(url),
              UIApplication.shared.applicationState == .active else { decisionHandler(.deny); return }
        decisionHandler(.prompt)
    }
    var guestDraft: String?
    func prepareGuestDraft() {
        guard let draft = guestDraft, let current = web.url, current.host == RoutePolicy.homeHost,
              ["/","/ru/"].contains(current.path) else { return }
        guestDraft = nil
        web.callAsyncJavaScript("""
        if (location.origin !== 'https://luchone.com' || !['/','/ru/'].includes(location.pathname)) return false;
        const input = document.getElementById('guest-text');
        if(!input || input.value || input.disabled || draft.length>input.maxLength) return false;
        input.value=draft;
        input.dispatchEvent(new Event('input',{bubbles:true}));
        return true;
        """, arguments:["draft":draft], in:nil, in:.page) { [weak self] result in
            if (try? result.get() as? Bool) != true {
                self?.status = ("Draft kept on your phone.", "Черновик остался на телефоне.")
            }
        }
    }
    private var waiting: [ExportedFile] = []
    private var sharing: URL?
    private var revealMediaAfterLoad = false
    private var sectionRequest = 0
    private var homeLoad: WKNavigation?
    private var initialHomeSelection = NativeHomeLoadIntent()
    private var postLoginSelection = RoutePolicy.InitialHomeSelection()
    private var activeNavigation: WKNavigation?
    private var consentPredecessor: WKNavigation?
    private var waitingForInitialWorkspace = false
    func discardPendingHomeSelection() {
        initialHomeSelection.discard()
        postLoginSelection.discard()
        consentPredecessor = nil
        waitingForInitialWorkspace = false
        sectionRequest += 1
    }
    func probeHomeReady() {
        guard let current = web.url, RoutePolicy.isHomeWorkspace(current) else { return }
        web.evaluateJavaScript(RoutePolicy.homeReadyProbe, completionHandler: nil)
    }
    func resumePostLoginSelection() {
        clearGuestOffer()
        guard !loading, initialHomeSelection.consentTarget == nil,
              let current = web.url, RoutePolicy.isHomeWorkspace(current),
              let destination = postLoginSelection.take(at: current) else { return }
        waitingForInitialWorkspace = false
        switch destination {
        case .section(let section, let focus): openSection(section, focus: focus)
        case .account: openAccountOverview()
        }
    }
    // The canonical first sign-in screen is already the user's current work.
    // Choosing another section there must not reload Home or restart sign-in.
    private func retainConsentSelection(_ destination: RoutePolicy.HomeDestination) -> Bool {
        guard postLoginSelection.selectDuringHomeConsent(destination, at: initialHomeSelection.consentTarget ?? web.url) else { return false }
        initialHomeSelection.discardChoice()
        sectionRequest += 1
        status = (en: "Continue signing in to open the selected section.", ru: "Продолжите вход, чтобы открыть выбранный раздел.")
        return true
    }
    private func retainHomeSelection(_ destination: RoutePolicy.HomeDestination) -> Bool {
        if waitingForInitialWorkspace, let current = web.url,
           current.host?.lowercased() == RoutePolicy.homeHost, RoutePolicy.isHomeWorkspace(current) {
            postLoginSelection.select(destination)
            probeHomeReady()
            return true
        }
        guard homeLoad != nil else { return false }
        initialHomeSelection.select(destination)
        return true
    }
    private func clearHomeLoad() {
        homeLoad = nil
        initialHomeSelection.discardChoice()
    }
    private func carryInitialSelectionToConsent(at url: URL?) {
        if let destination = initialHomeSelection.carryToConsent(at: url) {
            postLoginSelection.select(destination)
        }
    }
    let web: WKWebView
    let voice: VoiceBridge

    init(initial: URL? = RoutePolicy.home) {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.defaultWebpagePreferences.allowsContentJavaScript = true
        let bridge = VoiceBridge()
        voice = bridge
        config.userContentController.add(bridge, name: "luchVoice")
        let languageBridge = HomeLanguageBridge()
        config.userContentController.add(languageBridge, name: "luchLanguage")
        config.userContentController.add(languageBridge, name: "luchHomeReady")
        config.userContentController.add(languageBridge, name: "luchGuestOffer")
        config.userContentController.add(languageBridge, name: "luchWebSignIn")
        config.userContentController.addUserScript(WKUserScript(source: RoutePolicy.signInOptionsScript, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        config.userContentController.addUserScript(WKUserScript(source: Self.guestOfferObserver, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        config.userContentController.addUserScript(WKUserScript(source: RoutePolicy.homeReadyScript, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        config.userContentController.addUserScript(WKUserScript(source: RoutePolicy.homeLanguageScript, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        web = WKWebView(frame: .zero, configuration: config)
        super.init()
        bridge.web = web
        languageBridge.session = self
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsBackForwardNavigationGestures = true
        if let initial { open(initial) }
    }

    func open(_ url: URL) {
        guard RoutePolicy.trusted(url) else { return }
        sectionRequest += 1
        status = nil
        discardPendingHomeSelection()
        clearHomeLoad()
        let navigation = web.load(URLRequest(url: url))
        activeNavigation = navigation
        if RoutePolicy.isHomeWorkspace(url), let navigation {
            homeLoad = navigation
            loading = true
        }
    }

    func openSection(_ section: RoutePolicy.HomeSection, focus: RoutePolicy.HomeFocus? = nil) {
        let destination = RoutePolicy.HomeDestination.section(section, focus)
        if retainConsentSelection(destination) { return }
        postLoginSelection.discard()
        if retainHomeSelection(destination) { return }
        let current = web.url
        let target = RoutePolicy.homeSection(section, current: current)
        guard let current, RoutePolicy.isHomeWorkspace(current) else {
            open(target)
            _ = retainHomeSelection(destination)
            return
        }
        guard !loading else {
            status = (en: "Home is opening. Choose the section again when ready.", ru: "Главная открывается. Выберите раздел, когда загрузка завершится.")
            return
        }
        sectionRequest += 1
        let request = sectionRequest
        status = nil
        // Home changes its fragment synchronously. Comparing the complete old URL
        // incorrectly discards the callback after a successful section change.
        web.evaluateJavaScript(RoutePolicy.homeSectionScript(section, focus: focus)) { [weak self] value, error in
            guard let self, self.sectionRequest == request,
                  let latest = self.web.url, RoutePolicy.isHomeWorkspace(latest) else { return }
            if error == nil, let outcome = value as? String {
                if outcome == "ready" { return }
                if outcome == "signin" {
                    self.postLoginSelection.select(destination)
                    self.probeHomeReady()
                    return
                }
                if outcome == "section-only" {
                    if focus == .savedJobs {
                        self.status = (en: "Saved files aren’t available yet. Check your account connection below.", ru: "Сохранённые файлы пока недоступны. Проверьте подключение аккаунта в этом разделе.")
                    } else {
                        self.status = (en: "The section is open. The requested panel is not available yet.", ru: "Раздел открыт. Нужная панель пока недоступна.")
                    }
                    return
                }
            }
            self.status = (en: "Open the desired section in Home after signing in.", ru: "Войдите в аккаунт и откройте нужный раздел на главной.")
        }
    }

    func openAccountOverview() {
        if retainConsentSelection(.account) { return }
        postLoginSelection.discard()
        if retainHomeSelection(.account) { return }
        guard !loading, let current = web.url, RoutePolicy.isHomeWorkspace(current) else {
            if !loading {
                open(RoutePolicy.home)
                if retainHomeSelection(.account) { return }
            }
            status = (en: "Open Home, then choose Account & credits.", ru: "Откройте главную, затем выберите «Аккаунт и кредиты».")
            return
        }
        sectionRequest += 1
        let request = sectionRequest
        status = nil
        web.evaluateJavaScript(RoutePolicy.accountOverviewScript) { [weak self] value, error in
            guard let self, self.sectionRequest == request, let latest = self.web.url,
                  RoutePolicy.isHomeWorkspace(latest) else { return }
            if error == nil, let result = value as? String {
                if result == "account" { return }
                if result == "signin" {
                    self.postLoginSelection.select(.account)
                    self.probeHomeReady()
                    return
                }
            }
            self.status = (en: "The account panel is not available yet. Open Home and try again.", ru: "Панель аккаунта пока недоступна. Откройте главную и попробуйте снова.")
        }
    }

    func performCoreAction(_ action: RoutePolicy.CoreAction) {
        discardPendingHomeSelection()
        guard !loading, let current = web.url, RoutePolicy.isHomeWorkspace(current) else {
            if !loading { openSection(.assistants) }
            status = (en: "Open Home and sign in first. Choose the action again when ready.", ru: "Откройте главную и войдите в аккаунт. Затем выберите действие.")
            return
        }
        // One explicit native menu choice -> one existing Home control; no new API,
        // new consent, background submission, or automatic retry.
        sectionRequest += 1
        let request = sectionRequest
        web.evaluateJavaScript(RoutePolicy.coreActionScript(action)) { [weak self] value, error in
            guard let self, self.sectionRequest == request else { return }
            guard error == nil, let latest = self.web.url, RoutePolicy.isHomeWorkspace(latest), let outcome = value as? String else {
                self.status = (en: "Action outcome not confirmed. Check recent Core jobs or saved Home status; do not repeat the task automatically.", ru: "Результат действия не подтверждён. Проверьте недавние задачи Core или сохранённый статус. Не повторяйте задачу автоматически.")
                return
            }
            switch outcome {
            case "activated": self.status = nil
            case "unavailable": self.status = (en: "Connect your own Core account and wait for any active request. No new action was started.", ru: "Подключите свой аккаунт Core и дождитесь завершения активного запроса. Новое действие не запускалось.")
            default: self.status = (en: "Action outcome not confirmed. Check saved Home status.", ru: "Результат действия не подтверждён. Проверьте сохранённый статус.")
            }
        }
    }

    func showMediaPicker() {
        if loading, let url = web.url, RoutePolicy.isCompanionWorkspace(url) {
            revealMediaAfterLoad = true
            return
        }
        if !loading, let url = web.url, RoutePolicy.isCompanionWorkspace(url) {
            revealExistingMediaCard()
            return
        }
        // An explicit choice opens only the ordinary existing companion route.
        revealMediaAfterLoad = true
        open(RoutePolicy.companion)
    }

    private func revealExistingMediaCard() {
        guard let current = web.url, RoutePolicy.isCompanionWorkspace(current) else { return }
        web.evaluateJavaScript(RoutePolicy.companionMediaScript) { [weak self] value, error in
            guard let self, self.web.url == current else { return }
            if error == nil, (value as? Bool) == true {
                self.status = (en: "Choose photos or videos, then use the existing Sync button. Only metadata and previews are synced.", ru: "Выберите фото или видео, затем нажмите кнопку синхронизации. Передаются только метаданные и миниатюры.")
            } else {
                self.status = (en: "Connect this app using the existing one-time pairing code or account. Then open Photos & video again.", ru: "Подключите приложение с помощью имеющегося одноразового кода или аккаунта. Затем снова откройте «Фото и видео».")
            }
        }
    }

    func downloadArtifact(_ raw: String) {
        discardPendingHomeSelection()
        guard let script = RoutePolicy.artifactAction(raw) else { status = (en: "Enter a valid Core job UUID.", ru: "Введите действительный UUID задачи Core."); return }
        guard !loading, let current = web.url, RoutePolicy.isHomeWorkspace(current) else {
            status = (en: "Open Home and connect your own Core account first.", ru: "Откройте главную и подключите свой аккаунт Core."); return
        }
        // Enter the exact existing form only while the Home document remains current.
        // Never navigate away or replay an uncertain download.
        sectionRequest += 1
        let request = sectionRequest
        web.evaluateJavaScript(script) { [weak self] value, error in
            guard let self, self.sectionRequest == request else { return }
            guard error == nil, let latest = self.web.url, RoutePolicy.isHomeWorkspace(latest), let activated = value as? Bool else {
                self.status = (en: "Download outcome not confirmed. Check the existing Home result before trying again.", ru: "Скачивание не подтверждено. Перед повторной попыткой проверьте существующий результат на главной.")
                return
            }
            self.status = activated ? nil : (en: "Open Assistants, connect Core and wait for any active task before downloading.", ru: "Откройте раздел «Ассистенты», подключите Core и дождитесь завершения активной задачи перед скачиванием.")
        }
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { decisionHandler(.cancel); return }
        if action.shouldPerformDownload && RoutePolicy.downloadAllowed(url) {
            decisionHandler(.download); return
        }
        if RoutePolicy.trusted(url) {
            if action.targetFrame?.isMainFrame == true {
                if action.navigationType == .backForward {
                    discardPendingHomeSelection()
                } else if RoutePolicy.isHomeLanguageConsent(url) {
                    // Carry the latest destination before a distinct provisional navigation
                    // clears the predecessor's native Home load.
                    if initialHomeSelection.consentTarget == nil { consentPredecessor = activeNavigation }
                    carryInitialSelectionToConsent(at: url)
                } else {
                    initialHomeSelection.clearConsentTarget()
                    consentPredecessor = nil
                }
            }
            decisionHandler(.allow); return
        }
        // Embedded documents have no native bridge. Main-frame external links are explicit only.
        if action.targetFrame?.isMainFrame == false { decisionHandler(.allow); return }
        decisionHandler(.cancel)
        if action.navigationType == .linkActivated && RoutePolicy.externalHTTPS(url) {
            UIApplication.shared.open(url)
        } else {
            status = (en: "This navigation cannot be completed inside LUCH. Return to Home.", ru: "Не удалось открыть эту страницу внутри LUCH. Вернитесь на главную.")
        }
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if action.targetFrame == nil, let url = action.request.url, RoutePolicy.trusted(url) {
            webView.load(action.request)
        }
        return nil
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        guard let url = response.response.url else { decisionHandler(.cancel); return }
        guard response.isForMainFrame else { decisionHandler(.allow); return }
        if !RoutePolicy.downloadAllowed(url) && !RoutePolicy.trusted(url) {
            status = (en: "Unexpected page address. Return to Home.", ru: "Неожиданный адрес страницы. Вернитесь на главную."); loading = false
            decisionHandler(.cancel); return
        }
        if let http = response.response as? HTTPURLResponse {
            if RoutePolicy.isArtifact(url) {
                let disposition = http.value(forHTTPHeaderField: "Content-Disposition")?.lowercased() ?? ""
                guard http.statusCode == 200, disposition.hasPrefix("attachment") else {
                    status = (en: "Saved file unavailable (HTTP \(http.statusCode)). Check the Core connection and job ID.", ru: "Сохранённый файл недоступен (HTTP \(http.statusCode)). Проверьте подключение Core и UUID задачи.")
                    loading = false; decisionHandler(.cancel); return
                }
                decisionHandler(.download); return
            }
            if http.statusCode >= 400 { status = (en: "Server returned HTTP \(http.statusCode). No new result confirmed.", ru: "Сервер вернул HTTP \(http.statusCode). Новый результат не подтверждён.") }
            if (200..<300).contains(http.statusCode), RoutePolicy.downloadAllowed(url),
               http.value(forHTTPHeaderField: "Content-Disposition")?.lowercased().hasPrefix("attachment") == true {
                decisionHandler(.download); return
            }
        }
        if !response.canShowMIMEType && RoutePolicy.downloadAllowed(url) {
            decisionHandler(.download); return
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) {
        clearExports()
        activeNavigation = navigation
        if let homeLoad, homeLoad !== navigation { clearHomeLoad() }
        clearGuestOffer()
        voice.cancel(); sectionRequest += 1; loading = true; status = nil
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        // A superseded callback must not consume the latest choice.
        if let activeNavigation, activeNavigation !== navigation { return }
        if let homeLoad, homeLoad !== navigation { return }
        loading = false
        homeLoad = nil
        canGoBack = webView.canGoBack
        usernameMode = web.url.flatMap { URLComponents(url:$0,resolvingAgainstBaseURL:false) }?
            .queryItems?.contains(where:{ $0.name == "legacy" && $0.value == "1" }) == true
        prepareGuestDraft()
        if let current = web.url, RoutePolicy.isHomeLanguageConsent(current) {
            // Covers a same-navigation redirect as well as a distinct document load.
            carryInitialSelectionToConsent(at: current)
            initialHomeSelection.clearConsentTarget()
            consentPredecessor = nil
        }
        let selection = initialHomeSelection.take(at: web.url)
        if let selection, let current = web.url, RoutePolicy.isHomeWorkspace(current),
           current.host?.lowercased() == RoutePolicy.homeHost {
            // Canonical Home can finish before its login.js redirects. Wait for
            // the existing workspace-ready signal rather than clicking a hidden page.
            postLoginSelection.select(selection)
            waitingForInitialWorkspace = true
        } else {
            switch selection {
            case .section(let section, let focus): openSection(section, focus: focus)
            case .account: openAccountOverview()
            case nil: break
            }
        }
        refreshGuestOffer()
        probeHomeReady()
        if revealMediaAfterLoad {
            revealMediaAfterLoad = false
            revealExistingMediaCard()
        }
    }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { failed(error, navigation: navigation) }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { failed(error, navigation: navigation) }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        clearExports()
        clearHomeLoad()
        discardPendingHomeSelection()
        clearGuestOffer()
        voice.cancel(); revealMediaAfterLoad = false
        loading = false; status = (en: "The web process stopped. Open Home again; tasks are not automatically resubmitted.", ru: "Веб-процесс остановился. Снова откройте главную. Задачи не отправляются повторно автоматически.")
    }
    private func failed(_ error: Error, navigation: WKNavigation?) {
        if let activeNavigation, activeNavigation !== navigation { return }
        if let homeLoad, homeLoad !== navigation { return }
        if (error as NSError).code == NSURLErrorCancelled,
           let consentPredecessor, consentPredecessor === navigation,
           initialHomeSelection.consentTarget != nil {
            // location.replace may cancel the old navigation before didStart
            // for the approved ordinary consent page. Its intent was carried already.
            clearHomeLoad()
            loading = false
            return
        }
        clearHomeLoad()
        discardPendingHomeSelection()
        revealMediaAfterLoad = false
        clearGuestOffer()
        loading = false
        let failure = error as NSError
        if (failure.domain == NSURLErrorDomain && failure.code == NSURLErrorCancelled)
            || (failure.domain == "WebKitErrorDomain" && failure.code == 102) { return }
        status = (en: "The page couldn’t load. Check your connection and try again.", ru: "Не удалось загрузить страницу. Проверьте соединение и попробуйте ещё раз.")
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        clearHomeLoad()
        loading = false; download.delegate = self
    }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        clearHomeLoad()
        loading = false; download.delegate = self
    }
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        guard let url = response.url, RoutePolicy.downloadAllowed(url) else { completionHandler(nil); return }
        if let http = response as? HTTPURLResponse, !(200..<300).contains(http.statusCode) {
            status = (en: "File response failed (HTTP \(http.statusCode)).", ru: "Ошибка получения файла (HTTP \(http.statusCode))."); completionHandler(nil); return
        }
        let epoch = exportEpoch
        Task { @MainActor in
        guard let lease = await exportLease(response:url), epoch == exportEpoch else {
            status = ("Sign in again before downloading.", "Перед скачиванием войдите заново.")
            completionHandler(nil)
            return
        }
        do {
            let dir = FileManager.default.temporaryDirectory.appendingPathComponent("luch-export-\(UUID().uuidString)", isDirectory: true)
            try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false)
            let target = dir.appendingPathComponent(RoutePolicy.filename(suggestedFilename))
            destinations[ObjectIdentifier(download)] = ExportedFile(url:target,lease:lease)
            completionHandler(target)
        } catch { status = (en: "Could not prepare the file export.", ru: "Не удалось подготовить файл к экспорту."); completionHandler(nil) }
    }
    }
    func downloadDidFinish(_ download: WKDownload) {
        guard let item = destinations.removeValue(forKey: ObjectIdentifier(download)) else { return }
        guard FileManager.default.fileExists(atPath:item.url.path) else {
            cleanup(item.url)
            status = ("File receipt not confirmed.", "Получение файла не подтверждено.")
            return
        }
        waiting.append(item)
        offerNext()
    }
    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if let url = destinations.removeValue(forKey: ObjectIdentifier(download)) { cleanup(url.url) }
        status = (en: "File download failed. Recheck the existing job; no task was resubmitted.", ru: "Не удалось скачать файл. Проверьте существующую задачу. Повторная отправка не выполнялась.")
    }
    private func cleanup(_ url: URL) { try? FileManager.default.removeItem(at: url.deletingLastPathComponent()) }
    func finishSharing() {
        if let url = sharing { cleanup(url) }
        sharing = nil
        offerNext()
    }
}

struct WebSurface: UIViewRepresentable {
    let web: WKWebView
    func makeUIView(context: Context) -> WKWebView { web }
    func updateUIView(_ uiView: WKWebView, context: Context) {}
}
struct ShareSheet: UIViewControllerRepresentable {
    let url: URL
    func makeUIViewController(context: Context) -> UIActivityViewController {
        UIActivityViewController(activityItems: [url], applicationActivities: nil)
    }
    func updateUIViewController(_ controller: UIActivityViewController, context: Context) {}
}

struct WorkspaceView: View {
    @Environment(\.scenePhase) private var scenePhase
    @StateObject private var session = BrowserSession(initial: nil)
    @StateObject private var mobile = MobileWorkspace()
    @State private var pageVisible = false
    @State private var signingIn = false
    @State private var checkingReturn = false
    @StateObject private var companion = BrowserSession(initial: nil)
    @State private var showingCompanion = false
    @State private var showFile = false
    @State private var jobID = ""
    private func tr(_ english: String, _ russian: String) -> String { mobile.language.label(english, russian) }
    private func openPage(_ path: String) {
        guard let url = URL(string:"https://luchone.com"+path), RoutePolicy.trusted(url) else { return }
        if let fragment = url.fragment, fragment.hasPrefix("files=") {
            mobile.download(String(fragment.dropFirst(6)))
            return
        }
        session.guestDraft = ["/","/ru/"].contains(path) ? mobile.draft : nil
        signingIn = RoutePolicy.isHomeWorkspace(url) && url.fragment == nil && mobile.scope.isEmpty
        checkingReturn = false
        session.updateHomeLanguage(mobile.language)
        session.webSignInChoice = false
        session.usernameMode = false
        session.canGoBack = false
        mobile.suspend()
        showingCompanion = false
        pageVisible = true
        session.open(url)
    }
    private func closePage(verified:Bool = false) {
        signingIn = false
        checkingReturn = false
        session.webSignInChoice = false
        session.stopLive()
        companion.stopLive()
        session.web.stopLoading()
        session.clearExports()
        companion.clearExports()
        session.guestDraft = nil
        showingCompanion = false
        pageVisible = false
        if !verified {
            mobile.suspend()
            mobile.refresh()
        }
    }
    private func restartSignIn(username:Bool) {
        checkingReturn = false
        mobile.suspend()
        session.open(RoutePolicy.accountURL(mobile.language,username:username))
    }
    private var active: BrowserSession { showingCompanion ? companion : session }
    private func home(_ section: RoutePolicy.HomeSection, focus: RoutePolicy.HomeFocus? = nil) {
        showingCompanion = false
        session.openSection(section, focus: focus)
    }
    private func showCompanion() {
        showingCompanion = true
        if companion.web.url == nil && !companion.loading { companion.open(RoutePolicy.companion) }
    }
    var body: some View {
        VStack(spacing: 0) {
            if !pageVisible {
                NativeHome(model:mobile, open:openPage)
                    .sheet(item:$mobile.file, onDismiss:mobile.finishFile) { ShareSheet(url:$0.url) }
            } else {
            HStack(spacing:8) {
                Button { closePage() } label: { Image(systemName:"xmark").frame(width:44,height:44) }
                    .accessibilityLabel(tr("Close","Закрыть"))
                Spacer()
                if signingIn {
                    Text(tr("Sign in","Вход")).font(Pearl.face(17,strong:true))
                    Spacer()
                    Button(session.usernameMode ? tr("Email","По почте") : tr("Username","По логину")) {
                        restartSignIn(username:!session.usernameMode)
                    }.frame(minHeight:44)
                } else {
                Menu(tr("More", "Ещё")) {
                    Button(tr("Account & credits", "Аккаунт и кредиты")) { showingCompanion = false; session.openAccountOverview() }
                    Button(tr("Assistants & Core", "Ассистенты и Core")) { home(.assistants) }
                    Button(tr("Website check", "Проверка сайта")) { home(.check) }
                    Button(tr("Permissions", "Разрешения")) { home(.permissions) }
                    Button(tr("Activity & results", "История и результаты")) { home(.activity) }
                    Button(tr("Read my devices", "Мои устройства")) { showingCompanion = false; session.performCoreAction(.readDevices) }
                    Button(tr("Saved files", "Сохранённые файлы")) { openPage("/home/?lang="+mobile.language.rawValue+"#files") }
                    Button(tr("Refresh recent tasks", "Обновить недавние задачи")) { showingCompanion = false; session.performCoreAction(.recentJobs) }
                    Button(tr("Download by task ID", "Скачать по ID задачи")) {
                        showingCompanion = false
                        if let url = session.web.url, RoutePolicy.isHomeWorkspace(url) {
                            // The explicit download action will reveal the pane, without a separate race.
                        } else { session.openSection(.assistants) }
                        jobID = ""; showFile = true
                    }
                    Button(tr("Photos & video", "Фото и видео")) { showingCompanion = true; companion.showMediaPicker() }
                    Button(tr("iPhone / iPad Companion", "Компаньон iPhone / iPad")) { showCompanion() }
                }
                Spacer()
                if active.canGoBack {
                    Button { active.discardPendingHomeSelection(); if active.web.canGoBack { active.web.goBack() } } label: {
                        Image(systemName: "chevron.backward").frame(width:44,height:44)
                    }.accessibilityLabel(tr("Back", "Назад"))
                }
                }
            }.padding(.horizontal).padding(.vertical,4).font(Pearl.face(16)).tint(Pearl.accent)
            if active.loading || checkingReturn { ProgressView().progressViewStyle(.linear).tint(Pearl.accent) }
            if let status = active.status {
                Text(tr(status.en, status.ru)).font(.footnote).padding(10).frame(maxWidth: .infinity, alignment: .leading)
                    .accessibilityIdentifier("luch-status")
                if signingIn {
                    Button(tr("Reopen sign-in","Снова открыть вход")) {
                        restartSignIn(username:session.usernameMode)
                    }.frame(minHeight:44)
                }
            }
            ZStack {
                WebSurface(web: session.web)
                    .opacity(showingCompanion ? 0 : 1)
                    .allowsHitTesting(!showingCompanion)
                    .accessibilityHidden(showingCompanion)
                WebSurface(web: companion.web)
                    .opacity(showingCompanion ? 1 : 0)
                    .allowsHitTesting(showingCompanion)
                    .accessibilityHidden(!showingCompanion)
                    .sheet(item: $companion.exported, onDismiss: companion.finishSharing) { ShareSheet(url: $0.url) }
            }
            }
        }
        .background {
            // Host the private JSON worker on the current scene. It has no
            // interaction or accessibility surface.
            WebSurface(web:mobile.worker).frame(width:1,height:1).clipped()
                .allowsHitTesting(false).accessibilityHidden(true)
        }
        .onAppear { if !pageVisible { mobile.refresh() } }
        .onChange(of:session.homeLanguage) { language in
            if pageVisible && !showingCompanion { mobile.language = language }
        }
        .onChange(of:session.readyCount) { _ in
            guard pageVisible, signingIn, !checkingReturn, !showingCompanion,
                  RoutePolicy.canFinishSignIn(at:session.web.url), scenePhase == .active else { return }
            mobile.suspend()
            checkingReturn = true
            mobile.refresh()
        }
        .onChange(of:mobile.status) { value in
            guard signingIn, pageVisible, checkingReturn, value != "loading" else { return }
            checkingReturn = false
            if value == "ready" && !mobile.scope.isEmpty && RoutePolicy.canFinishSignIn(at:session.web.url) {
                closePage(verified:true)
            } else if value != "guest" {
                session.status = (en:"Open the app again to check access to your tasks.",ru:"Вернитесь в приложение, чтобы проверить доступ к делам.")
            }
        }
        .alert(tr("Google on the website","Google на сайте"),isPresented:$session.webSignInChoice) {
            Button(tr("Open website","Открыть сайт")) {
                let url = URL(string:"https://luchone.com/home/?lang="+mobile.language.rawValue+"&signin=google")!
                UIApplication.shared.open(url)
            }
            Button(tr("Stay in the app","Остаться в приложении"),role:.cancel) {}
        } message: {
            Text(tr("Google will open LUCH in your browser. This won’t sign in to the app. To sign in here, use your existing LUCH email and password or username.",
                    "Вход через Google действует только в браузере. Для входа в приложение используйте почту и пароль ЛУЧ или свой логин ЛУЧ."))
        }
        .onChange(of:scenePhase) { phase in
            if phase == .active && !pageVisible { mobile.refresh() }
            if phase == .active && pageVisible && signingIn { session.probeHomeReady() }
            if phase == .background { checkingReturn = false; mobile.suspend() }
        }
        // System permission sheets may make the scene inactive during the first
        // dictation request. Only backgrounding or an actual audio interruption
        // ends it; otherwise granting permission can cancel the pending start.
        .onChange(of: scenePhase) { phase in
            if RoutePolicy.voiceShouldInterrupt(sceneIsBackground: phase == .background) {
                session.stopLive(background:true); companion.stopLive(background:true)
            }
        }
        .onReceive(NotificationCenter.default.publisher(for: AVAudioSession.interruptionNotification)) { notification in
            session.voice.audioInterruption(notification); companion.voice.audioInterruption(notification)
        }
        .onChange(of: showingCompanion) { visible in
            if visible { session.discardPendingHomeSelection(); session.stopLive() }
        }
        .alert(tr("Download saved file", "Скачать сохранённый файл"), isPresented: $showFile) {
            TextField(tr("Core job UUID", "UUID задачи Core"), text: $jobID).textInputAutocapitalization(.never).autocorrectionDisabled()
            Button(tr("Download", "Скачать")) { session.downloadArtifact(jobID) }
            Button(tr("Cancel", "Отмена"), role: .cancel) {}
        } message: { Text(tr("Use the native job ID from your own Core result. Home must already be linked to Core.", "Укажите UUID своей задачи из результата Core. Home должен быть подключён к Core.")) }
        .sheet(item: $session.exported, onDismiss: session.finishSharing) { ShareSheet(url: $0.url) }
    }
}

@main
struct LUCHApp: App {
    init() { Pearl.registerFonts() }
    var body: some Scene { WindowGroup { WorkspaceView() } }
}
