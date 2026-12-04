import SwiftUI
import WebKit
import UIKit

struct ExportedFile: Identifiable {
    let id = UUID()
    let url: URL
}

@MainActor
final class BrowserSession: NSObject, ObservableObject, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    @Published var status = ""
    @Published var loading = false
    @Published var exported: ExportedFile?
    private var destinations: [ObjectIdentifier: URL] = [:]
    private var waiting: [ExportedFile] = []
    private var sharing: URL?
    let web: WKWebView

    override init() {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.defaultWebpagePreferences.allowsContentJavaScript = true
        web = WKWebView(frame: .zero, configuration: config)
        super.init()
        web.navigationDelegate = self
        web.uiDelegate = self
        web.allowsBackForwardNavigationGestures = true
        open(RoutePolicy.home)
    }

    func open(_ url: URL) {
        guard RoutePolicy.trusted(url) else { return }
        status = ""
        web.load(URLRequest(url: url))
    }

    func openSection(_ section: RoutePolicy.HomeSection) {
        let current = web.url
        let target = RoutePolicy.homeSection(section, current: current)
        guard let current, RoutePolicy.isHomeWorkspace(current) else { open(target); return }
        // Home reads the hash on startup only. Use its existing visible navigation button
        // to retain the current session, running task state and selected language.
        let script = """
        (() => { const b = document.querySelector('button[data-go="\(section.rawValue)"]');
        if (!b || b.disabled || !b.getClientRects().length) return false;
        b.click(); return true; })()
        """
        web.evaluateJavaScript(script) { [weak self] value, _ in
            guard let self, self.web.url == current else { return }
            if (value as? Bool) != true { self.open(target) }
        }
    }

    func downloadArtifact(_ raw: String) {
        guard let url = RoutePolicy.artifact(raw) else { status = "Enter a valid Core job UUID."; return }
        // Same WKWebView session, same Home cookie, existing receipt-verified GET.
        open(url)
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { decisionHandler(.cancel); return }
        if action.shouldPerformDownload && RoutePolicy.downloadAllowed(url) {
            decisionHandler(.download); return
        }
        if RoutePolicy.trusted(url) {
            decisionHandler(.allow); return
        }
        // Embedded documents have no native bridge. Main-frame external links are explicit only.
        if action.targetFrame?.isMainFrame == false { decisionHandler(.allow); return }
        decisionHandler(.cancel)
        if action.navigationType == .linkActivated && RoutePolicy.externalHTTPS(url) {
            UIApplication.shared.open(url)
        } else {
            status = "This navigation cannot be completed inside LUCH. Return to Home."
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
            status = "Unexpected page address. Return to Home."; loading = false
            decisionHandler(.cancel); return
        }
        if let http = response.response as? HTTPURLResponse {
            if RoutePolicy.isArtifact(url) {
                let disposition = http.value(forHTTPHeaderField: "Content-Disposition")?.lowercased() ?? ""
                guard http.statusCode == 200, disposition.hasPrefix("attachment") else {
                    status = "Saved file unavailable (HTTP \(http.statusCode)). Check the Core connection and job ID."
                    loading = false; decisionHandler(.cancel); return
                }
                decisionHandler(.download); return
            }
            if http.statusCode >= 400 { status = "Server returned HTTP \(http.statusCode). No new result confirmed." }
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

    func webView(_ webView: WKWebView, didStartProvisionalNavigation navigation: WKNavigation!) { loading = true; status = "" }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) { loading = false }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) { failed(error) }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { failed(error) }
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        loading = false; status = "The web process stopped. Open Home again; tasks are not automatically resubmitted."
    }
    private func failed(_ error: Error) {
        loading = false
        if (error as NSError).code == NSURLErrorCancelled { return }
        status = "Page not confirmed. Check the connection and reopen Home. No task was automatically retried."
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        loading = false; download.delegate = self
    }
    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        loading = false; download.delegate = self
    }
    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        guard let url = response.url, RoutePolicy.downloadAllowed(url) else { completionHandler(nil); return }
        if let http = response as? HTTPURLResponse, !(200..<300).contains(http.statusCode) {
            status = "File response failed (HTTP \(http.statusCode))."; completionHandler(nil); return
        }
        do {
            let dir = FileManager.default.temporaryDirectory.appendingPathComponent("luch-export-\(UUID().uuidString)", isDirectory: true)
            try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: false)
            let target = dir.appendingPathComponent(RoutePolicy.filename(suggestedFilename))
            destinations[ObjectIdentifier(download)] = target
            completionHandler(target)
        } catch { status = "Could not prepare the file export."; completionHandler(nil) }
    }
    func downloadDidFinish(_ download: WKDownload) {
        guard let url = destinations.removeValue(forKey: ObjectIdentifier(download)),
              FileManager.default.fileExists(atPath: url.path) else { status = "File receipt not confirmed."; return }
        let item = ExportedFile(url: url)
        if sharing == nil { sharing = url; exported = item } else { waiting.append(item) }
        status = "File received. Choose where to save or share it."
    }
    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if let url = destinations.removeValue(forKey: ObjectIdentifier(download)) { cleanup(url) }
        status = "File download failed. Recheck the existing job; no task was resubmitted."
    }
    private func cleanup(_ url: URL) { try? FileManager.default.removeItem(at: url.deletingLastPathComponent()) }
    func finishSharing() {
        if let url = sharing { cleanup(url) }
        sharing = nil
        if !waiting.isEmpty { let next = waiting.removeFirst(); sharing = next.url; exported = next }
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
    @StateObject private var session = BrowserSession()
    @State private var showFile = false
    @State private var jobID = ""
    var body: some View {
        VStack(spacing: 0) {
            HStack {
                Button("Home") { session.openSection(.overview) }
                Spacer()
                Menu("Workspace") {
                    Button("Assistants & Core") { session.openSection(.assistants) }
                    Button("Activity & results") { session.openSection(.activity) }
                    Button("Saved file") { jobID = ""; showFile = true }
                    Button("iPhone / iPad Companion") { session.open(RoutePolicy.companion) }
                }
                Spacer()
                Button { if session.web.canGoBack { session.web.goBack() } } label: { Image(systemName: "chevron.backward") }
                    .accessibilityLabel("Back")
            }.padding(.horizontal).padding(.vertical, 10)
            if session.loading { ProgressView().progressViewStyle(.linear) }
            if !session.status.isEmpty {
                Text(session.status).font(.footnote).padding(10).frame(maxWidth: .infinity, alignment: .leading)
                    .accessibilityIdentifier("luch-status")
            }
            WebSurface(web: session.web)
        }
        .alert("Download saved file", isPresented: $showFile) {
            TextField("Core job UUID", text: $jobID).textInputAutocapitalization(.never).autocorrectionDisabled()
            Button("Download") { session.downloadArtifact(jobID) }
            Button("Cancel", role: .cancel) {}
        } message: { Text("Use the native job ID from your own Core result. Home must already be linked to Core.") }
        .sheet(item: $session.exported, onDismiss: session.finishSharing) { ShareSheet(url: $0.url) }
    }
}

@main
struct LUCHApp: App {
    var body: some Scene { WindowGroup { WorkspaceView() } }
}
