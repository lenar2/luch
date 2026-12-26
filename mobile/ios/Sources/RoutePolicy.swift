import Foundation

// Keep the ordinary account routes separate from the protected public MCP release.
enum RoutePolicy {
    static let homeHost = "luchone.com"
    static let legacyHomeHost = "luch.lenarsalimov.ru"
    static let homeHosts = [homeHost, legacyHomeHost]
    static let apiHost = "api.lenarsalimov.ru"
    static let issuerHost = "axeudbiyabdqtdvjjhns.supabase.co"
    static let home = URL(string: "https://\(homeHost)/home/")!
    static let assistants = URL(string: "https://\(homeHost)/home/#assistants")!
    static let activity = URL(string: "https://\(homeHost)/home/#activity")!
    // Ordinary canonical route is live after the 2026-12-04 common release.
    static let companion = URL(string: "https://\(apiHost)/browser-bridge-v1/iphone/?brand=39")!

    static func voiceShouldInterrupt(sceneIsBackground: Bool = false, audioInterruptionBegan: Bool = false, audioActive: Bool = false) -> Bool {
        sceneIsBackground || (audioInterruptionBegan && audioActive)
    }

    // Mirror Home's language, including before the first network response.
    enum HomeLanguage: String {
        case en, ru
        static let preference = "luch.website.language"
        static func initial(_ store: UserDefaults = .standard) -> Self {
            store.string(forKey: preference).flatMap(Self.init(rawValue:)) ?? .ru
        }
        func remember(_ store: UserDefaults = .standard) {
            store.set(rawValue, forKey: Self.preference)
        }
        var alternate: Self { self == .ru ? .en : .ru }
        func label(_ english: String, _ russian: String) -> String { self == .ru ? russian : english }
    }

    static func accountURL(_ language: HomeLanguage, username: Bool = false) -> URL {
        var parts = URLComponents(url: home, resolvingAgainstBaseURL: false)!
        parts.queryItems = [URLQueryItem(name:"lang",value:language.rawValue)]
        if username { parts.queryItems?.append(URLQueryItem(name:"legacy",value:"1")) }
        return parts.url!
    }

    static func canFinishSignIn(at url:URL?) -> Bool {
        guard let url, isHomeWorkspace(url), url.host == homeHost,
              let parts = URLComponents(url:url,resolvingAgainstBaseURL:false) else { return false }
        let items = parts.queryItems ?? []
        return !items.contains { ["code","state","authorization_id","error"].contains($0.name)
            || ($0.name == "login" && $0.value != "ok") }
    }

    // The deployed Google flow is browser-bound. Do not start it inside WKWebView
    // or forward a partly completed OAuth URL into another cookie store.
    static let signInOptionsScript = """
    (() => {
      if (location.origin !== 'https://luchone.com') return;
      const p = new URLSearchParams(location.search);
      if (['code','state','authorization_id','error'].some(k => p.has(k))) return;
      const consent = ['/identity/consent','/browser-bridge-v1/oauth/consent'].includes(location.pathname) &&
        p.getAll('entry').length === 1 && p.get('entry') === 'home';
      const legacy = location.pathname === '/home/' && p.get('legacy') === '1';
      if (!consent && !legacy) return;
      const button = document.getElementById(consent ? 'google-button' : 'google-signin');
      if (!button) return;
      // Put the existing in-app form first. Never touch form values, submit,
      // or modify an issuer grant, permission choice or callback page.
      if (consent) {
        const panel = document.getElementById('login-panel');
        const fields = panel?.querySelector('details.email-options');
        const separator = panel?.querySelector('.separator');
        if (fields && separator && button.parentElement === panel &&
            fields.parentElement === panel && separator.parentElement === panel) {
          fields.open = true;
          fields.after(separator,button);
        }
      }
      const text = button.querySelector('span') || button;
      const setLabel = () => {
        const ru = document.documentElement.lang === 'ru';
        text.textContent = ru ? 'Google · открыть сайт' : 'Google · open website';
        text.dataset.ru = 'Google · открыть сайт';
        text.dataset.en = 'Google · open website';
        button.setAttribute('aria-label', text.textContent);
      };
      setLabel();
      new MutationObserver(setLabel).observe(document.documentElement, {attributes:true,attributeFilter:['lang']});
      button.addEventListener('click', event => {
        event.preventDefault();
        event.stopImmediatePropagation();
        if (event.isTrusted && !button.disabled)
          window.webkit?.messageHandlers?.luchWebSignIn?.postMessage('website');
      }, true);
    })()
    """

    static func isHomeLanguageConsent(_ url: URL) -> Bool {
        guard trusted(url), url.host?.lowercased() == homeHost,
              let c = URLComponents(url: url, resolvingAgainstBaseURL: false),
              ["/identity/consent","/browser-bridge-v1/oauth/consent"].contains(c.percentEncodedPath) else { return false }
        let items = c.queryItems ?? []
        let entries = items.filter { $0.name == "entry" }
        return entries.count == 1 && entries.first?.value == "home" && !items.contains { $0.name == "authorization_id" }
    }

    static func acceptsHomeLanguage(_ source: URL, current: URL) -> Bool {
        if isHomeWorkspace(source) && isHomeWorkspace(current) {
            return source.host?.lowercased() == current.host?.lowercased()
        }
        guard isHomeLanguageConsent(source), isHomeLanguageConsent(current) else { return false }
        // A late message from the previous language-specific consent document must not win.
        return source.path == current.path && URLComponents(url: source, resolvingAgainstBaseURL: false)?.percentEncodedQuery ==
            URLComponents(url: current, resolvingAgainstBaseURL: false)?.percentEncodedQuery
    }

    static let homeLanguageScript = """
    (() => {
      const home = ['https://luchone.com','https://luch.lenarsalimov.ru'].includes(location.origin) && location.pathname === '/home/';
      const p = new URLSearchParams(location.search);
      const entries = p.getAll('entry');
      const consent = location.origin === 'https://luchone.com' && ['/identity/consent','/browser-bridge-v1/oauth/consent'].includes(location.pathname) && entries.length === 1 && entries[0] === 'home' && !p.has('authorization_id');
      if (!home && !consent) return;
      const root = document.documentElement;
      let previous;
      const requested = p.get('lang');
      const sync = () => {
        const lang = root.lang;
        if (!previous && ['en','ru'].includes(requested) && requested !== lang) return;
        if ((lang !== 'en' && lang !== 'ru') || lang === previous) return;
        const bridge = window.webkit?.messageHandlers?.luchLanguage;
        if (!bridge) return;
        bridge.postMessage(lang);
        previous = lang;
      };
      new MutationObserver(sync).observe(root, {attributes:true, attributeFilter:['lang']});
      sync();
    })()
    """

    // Retain navigation across either the existing in-document or standalone sign-in.
    // The existing Home owns authentication; no credentials or tasks are retained.
    static let homeReadyProbe = "window.__luchHomeReadyProbe?.()"
    static let homeReadyScript = """
    (() => {
      if (!['https://luchone.com','https://luch.lenarsalimov.ru'].includes(location.origin) || location.pathname !== '/home/') return;
      const visible = x => !!x && !x.closest('[hidden]') && !!x.getClientRects().length;
      let wasReady = false, frame = null, forced = false;
      const inspect = () => {
        frame = null;
        const ready = visible(document.getElementById('workspace')) &&
          Array.from(document.querySelectorAll('#workspace [data-page]')).some(visible);
        const notify = ready && (!wasReady || forced);
        wasReady = ready; forced = false;
        if (notify) window.webkit?.messageHandlers?.luchHomeReady?.postMessage('ready');
      };
      const schedule = () => { if (frame === null) frame = requestAnimationFrame(inspect); };
      window.__luchHomeReadyProbe = () => { forced = true; schedule(); };
      new MutationObserver(schedule).observe(document.documentElement, {subtree:true, childList:true, attributes:true, attributeFilter:['hidden','class','style']});
      schedule();
    })()
    """

    enum HomeSection: String { case overview, browser, assistants, activity, check, permissions }
    enum HomeFocus: String {
        case accountChat = "account-chat-panel"
        case savedJobs = "home-core-jobs-refresh"
    }

    // One explicit, latest navigation choice during a native Home load.
    // No task, download, cloud-control or Send action can be retained here.
    enum HomeDestination: Equatable {
        case section(HomeSection, HomeFocus?)
        case account
    }
    struct InitialHomeSelection {
        private var pending: HomeDestination?
        mutating func select(_ destination: HomeDestination) { pending = destination }
        mutating func discard() { pending = nil }
        mutating func selectDuringHomeConsent(_ destination: HomeDestination, at url: URL?) -> Bool {
            guard let url, RoutePolicy.isHomeLanguageConsent(url) else { return false }
            select(destination)
            return true
        }
        mutating func take(at url: URL?) -> HomeDestination? {
            defer { discard() }
            guard let url, RoutePolicy.isHomeWorkspace(url) else { return nil }
            return pending
        }
    }

    // Navigation stays in the existing authenticated Home document. The mobile
    // sidebar can be collapsed, so a fixed native choice may use its nav-link.
    // Never click Open browser, give control, Send, or any task operation here.
    static func homeSectionScript(_ section: HomeSection, focus: HomeFocus? = nil) -> String {
        let focusID = focus?.rawValue ?? ""
        let fallbackID = focus == .savedJobs ? "home-core-panel" : ""
        // The guest Home landing stays visible for Home itself. Other explicit
        // workspace choices reveal the existing login, not a second auth flow.
        let guestSignIn = section == .overview ? "" : """
        if (!visible(document.getElementById('workspace')) && (visible(document.getElementById('guest')) || visible(document.getElementById('login-pane')))) { return \(accountOverviewScript); }
        """
        return """
        (() => {
          const visible = x => !!x && !x.closest('[hidden]') && !!x.getClientRects().length;
          \(guestSignIn)
          if (visible(document.getElementById('google-signin'))) return 'signin';
          const pane = document.querySelector('[data-page="\(section.rawValue)"]');
          if (!visible(pane)) {
            const candidates = Array.from(document.querySelectorAll('button[data-go="\(section.rawValue)"]'));
            const nav = candidates.find(x => !x.disabled && visible(x))
                     || candidates.find(x => !x.disabled && x.classList.contains('nav-link'));
            if (!nav) return 'unavailable';
            nav.click();
          }
          if (!visible(pane)) return 'unavailable';
          const focusID = '\(focusID)';
          if (focusID) {
            const target = document.getElementById(focusID);
            if (!visible(target) || !pane.contains(target)) {
              const fallback = '\(fallbackID)' ? document.getElementById('\(fallbackID)') : null;
              if (visible(fallback) && pane.contains(fallback)) fallback.scrollIntoView({block:'start'});
              return 'section-only';
            }
            target.scrollIntoView({block:'start'});
          }
          return 'ready';
        })()
        """
    }

    // Reveal the existing account/credits card or the ordinary Home sign-in.
    // Never submit credentials, refresh credits, or open a second account flow.
    static let accountOverviewScript = """
    (() => {
      const visible = x => !!x && !x.closest('[hidden]') && !!x.getClientRects().length;
      const workspace = document.getElementById('workspace');
      if (visible(workspace)) {
        const pane = workspace.querySelector('[data-page="overview"]');
        if (!visible(pane)) {
          const navs = Array.from(document.querySelectorAll('button[data-go="overview"]'));
          const nav = navs.find(x => !x.disabled && visible(x))
            || navs.find(x => !x.disabled && x.classList.contains('nav-link'));
          if (!nav) return 'unavailable';
          nav.click();
        }
        const card = pane?.querySelector('[data-workspace-connection]');
        if (!visible(pane) || !visible(card) || !visible(card.querySelector('[data-credit-balance]'))) return 'unavailable';
        card.scrollIntoView({block:'start'});
        return 'account';
      }
      const google = document.getElementById('google-signin');
      if (visible(google)) { google.scrollIntoView({block:'start'}); return 'signin'; }
      const login = document.getElementById('login-pane');
      if (visible(login)) { login.scrollIntoView({block:'start'}); return 'signin'; }
      const shortcut = Array.from(document.querySelectorAll('button[data-login-shortcut], button#show-login'))
        .find(x => !x.disabled && visible(x));
      if (!shortcut) return 'unavailable';
      shortcut.click();
      if (!visible(login)) return 'unavailable';
      login.scrollIntoView({block:'start'});
      return 'signin';
    })()
    """

    enum CoreAction: String, CaseIterable {
        case readDevices = "home-core-read"
        case recentJobs = "home-core-jobs-refresh"
    }
    static func coreActionScript(_ action: CoreAction) -> String {
        return """
        (() => {
          const visible = x => !!x && !x.disabled && !x.closest('[hidden]') && !!x.getClientRects().length;
          const pane = document.querySelector('[data-page="assistants"]');
          if (!pane || !visible(pane)) {
            const candidates = Array.from(document.querySelectorAll('button[data-go="assistants"]'));
            const nav = candidates.find(visible) || candidates.find(x => !x.disabled && x.classList?.contains('nav-link'));
            if (!nav) return 'unavailable';
            nav.click();
          }
          if (!visible(pane)) return 'unavailable';
          const button = document.getElementById('\(action.rawValue)');
          if (!visible(button) || !pane.contains(button)) return 'unavailable';
          button.click();
          return 'activated';
        })()
        """
    }

    static func isHomeWorkspace(_ url: URL) -> Bool {
        return trusted(url) && homeHosts.contains(url.host?.lowercased() ?? "") && URLComponents(url: url, resolvingAgainstBaseURL: false)?.path == "/home/"
    }

    static func isCompanionWorkspace(_ url: URL) -> Bool {
        guard trusted(url), url.host?.lowercased() == apiHost,
              let path = URLComponents(url: url, resolvingAgainstBaseURL: false)?.path else { return false }
        return ["/browser-bridge-v1/iphone", "/browser-bridge-v1/iphone/"].contains(path)
    }

    // Only reveal the existing picker. A real user gesture in WebKit opens it;
    // selection, metadata processing, authentication and explicit sync remain in PWA.
    static let companionMediaScript = """
    (() => {
      const card = document.getElementById('quickMediaCard');
      const input = document.getElementById('quickFiles');
      const button = document.getElementById('quickSync');
      const visible = x => !!x && !x.closest('[hidden]') && !!x.getClientRects().length;
      if (!visible(card) || !visible(input) || !visible(button) ||
          input.disabled || button.disabled || input.type !== 'file' ||
          !card.contains(input) || !card.contains(button)) return false;
      card.scrollIntoView({block:'start'});
      return true;
    })()
    """

    static func homeSection(_ section: HomeSection, current: URL?) -> URL {
        var c = URLComponents(url: home, resolvingAgainstBaseURL: false)!
        // Preserve the currently authenticated origin during the domain transition.
        if let current, isHomeWorkspace(current) {
            c.host = current.host?.lowercased()
            if let language = URLComponents(url: current, resolvingAgainstBaseURL: false)?.queryItems?.first(where: { $0.name == "lang" })?.value,
               ["en", "ru"].contains(language) {
                c.queryItems = [URLQueryItem(name: "lang", value: language)]
            }
        }
        c.fragment = section == .overview ? nil : section.rawValue
        return c.url!
    }

    static func trusted(_ url: URL) -> Bool {
        guard let c = URLComponents(url: url, resolvingAgainstBaseURL: false),
              c.scheme?.lowercased() == "https", c.user == nil, c.password == nil,
              c.port == nil || c.port == 443, let host = c.host?.lowercased() else { return false }
        return (homeHosts + [apiHost, issuerHost]).contains(host)
    }

    static func externalHTTPS(_ url: URL) -> Bool {
        guard let c = URLComponents(url: url, resolvingAgainstBaseURL: false) else { return false }
        return c.scheme?.lowercased() == "https" && c.host != nil && c.user == nil && c.password == nil
    }

    static func downloadAllowed(_ url: URL) -> Bool {
        if url.scheme == "blob", let nested = URL(string: String(url.absoluteString.dropFirst(5))) {
            return trusted(nested) && homeHosts.contains(nested.host?.lowercased() ?? "")
        }
        return trusted(url) && url.host?.lowercased() != issuerHost
    }

    // Invoke the existing Home UI, not an independent request. The web app owns the
    // account epoch, permission, busy state, receipt validation and blob creation.
    static func artifactAction(_ value: String) -> String? {
        guard let id = UUID(uuidString: value.trimmingCharacters(in: .whitespacesAndNewlines)) else { return nil }
        return """
        (() => {
          const visible = x => !!x && !x.closest('[hidden]') && !!x.getClientRects().length;
          const pane = document.querySelector('[data-page="assistants"]');
          if (!visible(pane)) {
            const candidates = Array.from(document.querySelectorAll('button[data-go="assistants"]'));
            const nav = candidates.find(x => visible(x) && !x.disabled) || candidates.find(x => !x.disabled && x.classList?.contains('nav-link'));
            if (!nav) return false;
            nav.click();
          }
          if (!visible(pane)) return false;
          const form = document.getElementById('home-core-artifact');
          const input = document.getElementById('home-core-artifact-id');
          const button = document.getElementById('home-core-artifact-download');
          if (!form || form.hidden || !visible(form) || !visible(input) || !visible(button) ||
              input.disabled || !pane.contains(form) || !form.contains(input) || !form.contains(button)) return false;
          const previous = input.value;
          input.value = '\(id.uuidString.lowercased())';
          input.dispatchEvent(new Event('input', {bubbles:true}));
          if (button.disabled || !button.getClientRects().length) {
            input.value = previous;
            input.dispatchEvent(new Event('input', {bubbles:true}));
            return false;
          }
          button.click(); return true;
        })()
        """
    }

    static func artifact(_ value: String) -> URL? {
        guard let id = UUID(uuidString: value.trimmingCharacters(in: .whitespacesAndNewlines)) else { return nil }
        return home.appendingPathComponent("api/core/artifacts/\(id.uuidString.lowercased())")
    }

    static func isArtifact(_ url: URL) -> Bool {
        guard trusted(url), homeHosts.contains(url.host?.lowercased() ?? "") else { return false }
        let prefix = "/home/api/core/artifacts/"
        guard url.path.hasPrefix(prefix) else { return false }
        return UUID(uuidString: String(url.path.dropFirst(prefix.count))) != nil
    }

    static func filename(_ suggested: String) -> String {
        let forbidden = CharacterSet.controlCharacters.union(CharacterSet(charactersIn: "/\\:"))
        let cleaned = suggested.unicodeScalars.map { forbidden.contains($0) ? "_" : String($0) }.joined()
        let name = cleaned.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !name.isEmpty, name != ".", name != ".." else { return "LUCH-file" }
        let suffix = (name as NSString).pathExtension
        let ext = suffix.isEmpty || suffix.utf8.count > 32 ? "" : "." + suffix
        var short = ""
        for character in name.dropLast(ext.count) {
            guard short.utf8.count + character.utf8.count + ext.utf8.count <= 240 else { break }
            short.append(character)
        }
        return (short.isEmpty ? "LUCH-file" : short) + ext
    }

    static func isLive(_ url: URL) -> Bool {
        trusted(url) && url.host == homeHost &&
            URLComponents(url: url, resolvingAgainstBaseURL: false)?.percentEncodedPath == "/home/telegram/oauth/agent/app/"
    }
}
