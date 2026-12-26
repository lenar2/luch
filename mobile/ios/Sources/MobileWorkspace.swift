import SwiftUI
import CoreText
import CryptoKit
import WebKit
import UniformTypeIdentifiers

enum Pearl {
    static func registerFonts() {
        for name in ["inter_400", "inter_550"] {
            if let file = Bundle.main.url(forResource:name,withExtension:"ttf") {
                CTFontManagerRegisterFontsForURL(file as CFURL,.process,nil)
            }
        }
    }
    static let paper = color(0xf3f7f5), glow = color(0xe0eeea), ink = color(0x0b2930)
    static let muted = color(0x46636a), accent = color(0x286e70), line = color(0xccdcd6), primary = color(0x143c43)
    static func color(_ rgb: Int) -> Color {
        Color(.sRGB,red:Double(rgb>>16)/255,green:Double((rgb>>8)&255)/255,blue:Double(rgb&255)/255)
    }
    static func face(_ size:CGFloat, strong:Bool=false, relative:Font.TextStyle = .body) -> Font {
        .custom(strong ? "Inter-Luch-550" : "Inter-Luch-400",size:size,relativeTo:relative)
    }
}

struct GoalRow: Identifiable, Decodable, Equatable {
    let id, title, source, state, result, version, updated: String
    var earlier:Bool? = nil
}

// Keep only a position in memory across backgrounding. Content, versions
// and authority always come from a fresh owner-scoped read.
struct GoalPosition: Equatable {
    let scope, id:String
    func item(in rows:[GoalRow], owner:String) -> GoalRow? {
        guard !scope.isEmpty, owner == scope else { return nil }
        return rows.first { $0.id == id }
    }
    func bind(to op:inout [String:Any]) {
        guard op["kind"] as? String == "refresh", !scope.isEmpty, UUID(uuidString:id) != nil else { return }
        op["scope"] = scope
        op["focus"] = id
    }
    func verifiedText(_ displayed:GoalRow, from fresh:[GoalRow], owner:String) -> String? {
        guard displayed.id == id, !displayed.result.isEmpty, displayed.source != "file",
              item(in:fresh,owner:owner) == displayed else { return nil }
        return displayed.result
    }
}

struct HistoryPages {
    private(set) var cursor = ""
    private let includesLibrary:Bool
    private var visited = Set<String>()
    private var removed = Set<String>()
    init(_ cursor:String = "", deleted:[String] = [], includesLibrary:Bool = false, consumed:[String] = []) {
        self.cursor = cursor
        self.removed = Set(deleted)
        self.includesLibrary = includesLibrary
        self.visited = Set(consumed)
    }
    var pageCount:Int { visited.count + 1 }
    // The start screen and a submit receipt omit messages and files. Only
    // a list already read for this owner can be restored without another read.
    func returnAnchor(_ selected:GoalPosition, owner:String, rows:[GoalRow]) -> String? {
        guard includesLibrary else { return nil }
        return selected.item(in:rows,owner:owner)?.id
    }
    mutating func append(_ page:[GoalRow], to rows:[GoalRow], next:String, deleted:[String] = []) -> [GoalRow]? {
        guard !cursor.isEmpty, next != cursor, !visited.contains(next) else { return nil }
        let tombstones = removed.union(deleted)
        var result = rows.filter { !tombstones.contains($0.id) }
        var byID = [String:GoalRow]()
        for row in result { byID[row.id] = row }
        for row in page {
            guard !tombstones.contains(row.id) else { return nil }
            if let current = byID[row.id] {
                guard current == row else { return nil }
            } else {
                byID[row.id] = row
                result.append(row)
            }
        }
        removed = tombstones
        visited.insert(cursor)
        cursor = next
        return result
    }
}

enum DraftText {
    static func appending(_ data:Data,to draft:String) -> String? {
        guard data.count <= 4096, var text = String(data:data,encoding:.utf8),
              !text.contains("\0") else { return nil }
        if text.first == "\u{FEFF}" { text.removeFirst() }
        guard !text.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else { return nil }
        if draft == text || draft.hasSuffix("\n" + text) { return draft }
        let next = draft.isEmpty ? text : draft + "\n" + text
        return next.utf8.count <= 4096 ? next : nil
    }
}

@MainActor final class MobileWorkspace:NSObject, ObservableObject, WKNavigationDelegate {
    @Published var language:RoutePolicy.HomeLanguage = .initial() {
        didSet { if language != oldValue { language.remember(); previewState() } }
    }
    @Published var draft = ""
    @Published var query = ""
    @Published var section = 0
    @Published var items:[GoalRow] = []
    @Published var status = "loading" { didSet { previewState() } }
    @Published var account = ""
    @Published var canSend = false
    @Published var gate = ""
    @Published var position:GoalPosition?
    @Published var telegram = false
    @Published var working = false
    @Published private(set) var pages = HistoryPages()
    func older() {
        guard status=="ready", section==1, !working, pending==nil, !scope.isEmpty, !pages.cursor.isEmpty else { return }
        read("older")
    }
    @Published var file:ExportedFile?
    private var temporary:URL?
    func finishFile() {
        if let temporary { try? FileManager.default.removeItem(at:temporary) }
        temporary = nil;file = nil
    }
    func download(_ id:String) {
        guard file == nil, !working, pending == nil, !scope.isEmpty, status=="ready",
              items.contains(where:{ $0.id=="file:"+id && $0.source=="file" }) else { return }
        read("artifact",fileID:id)
    }
    func share(_ row:GoalRow) {
        guard status=="ready", !working, pending==nil, file==nil,
              position?.item(in:items,owner:scope) == row else { return }
        read("refresh",sharing:row)
    }
    private func offer(_ data:[String:Any], id:String)->Bool {
        guard data["scope"] as? String == scope, data["id"] as? String == id,
              UIApplication.shared.applicationState == .active,
              let name=data["name"] as? String,RoutePolicy.filename(name)==name,
              let base64=data["data"] as? String,let content=Data(base64Encoded:base64),
              content.count<=2097152 else { return false }
        let folder=FileManager.default.temporaryDirectory.appendingPathComponent("luch-export-"+UUID().uuidString,isDirectory:true)
        do {
            try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:false)
            temporary=folder
            let url=folder.appendingPathComponent(name)
            try content.write(to:url,options:[.atomic,.completeFileProtection])
            file=ExportedFile(url:url,lease:key(scope))
            return true
        } catch { finishFile();return false }
    }
    @Published var chatsAvailable = false
    @Published var filesAvailable = false
    private struct Recovery:Codable { let text:String;let id:String? }
    private func key(_ value:String)->String {
        SHA256.hash(data:Data(value.utf8)).map { String(format:"%02x",$0) }.joined()
    }
    @Published var localAvailable = false
    private var localRecord:URL {
        FileManager.default.urls(for:.applicationSupportDirectory,in:.userDomainMask)[0]
            .appendingPathComponent("goal-"+key("local-guest"))
    }
    func importLocal() {
        guard status=="ready", !working, pending==nil, !scope.isEmpty,
              let data=try? Data(contentsOf:localRecord),
              let local=try? JSONDecoder().decode(Recovery.self,from:data), local.id==nil else { return }
        let previous=draft
        if draft != local.text && !draft.hasSuffix("\n"+local.text) {
            draft=[draft,local.text].filter{ !$0.isEmpty }.joined(separator:"\n")
        }
        guard persist() else { draft=previous;status="storage";return }
        do { try FileManager.default.removeItem(at:localRecord);localAvailable=false }
        catch { status="storage" }
    }
    private var record:URL {
        FileManager.default.urls(for:.applicationSupportDirectory,in:.userDomainMask)[0]
            .appendingPathComponent("goal-"+key(scope.isEmpty ? "local-guest" : scope))
    }
    @discardableResult func persist()->Bool {
        do {
            var url = record
            if draft.isEmpty && pending==nil {
                if FileManager.default.fileExists(atPath:url.path) { try FileManager.default.removeItem(at:url) }
                return true
            }
            try FileManager.default.createDirectory(at:url.deletingLastPathComponent(),withIntermediateDirectories:true)
            try JSONEncoder().encode(Recovery(text:draft,id:pending)).write(to:url,options:[.atomic,.completeFileProtection])
            var flags=URLResourceValues()
            flags.isExcludedFromBackup=true
            try url.setResourceValues(flags)
            return true
        } catch { return false }
    }
    private func restore() {
        guard let data=try? Data(contentsOf:record),let entry=try? JSONDecoder().decode(Recovery.self,from:data) else { return }
        guard !scope.isEmpty || entry.id == nil else { return }
        if draft.isEmpty || entry.id != nil { draft=entry.text; pending=entry.id }
    }
    func edit(_ text:String) {
        draft=text
        if !persist() { status="storage" }
    }
    @Published var incoming:ShareInbox.Entry?
    @Published private(set) var pending:String?
    @Published private(set) var scope = ""
    let worker:WKWebView
    private let state = URL(string:"https://luchone.com/home/api/state")!
    private var generation = 0
    private var boot: WKNavigation?
    private var deadline: Task<Void,Never>?
    private var mounted = false
    private var needsLibrary = false

    // Development launch only. One overwritten, protected enum snapshot. No
    // URL, token, identity, draft, user content, or network logging.
    private func previewState() {
        #if DEBUG || LUCH_PREVIEW
        guard ProcessInfo.processInfo.arguments.contains("--verify-p029"),
              let root = FileManager.default.urls(for:.cachesDirectory,in:.userDomainMask).first else { return }
        let value = ["loading","ready","guest","offline","link","changed","timeout","resource"].contains(status) ? status : "other"
        let line = language.rawValue + " " + value
        try? Data(line.utf8).write(to:root.appendingPathComponent("p029-check.txt"),options:[.atomic,.completeFileProtection])
        #endif
    }

    override init() {
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        worker = WKWebView(frame:.zero,configuration:config)
        super.init()
        worker.navigationDelegate = self
        restore()
    }

    func suspend() {
        generation += 1
        deadline?.cancel()
        boot = nil
        needsLibrary = false
        if worker.isLoading { mounted = false; worker.stopLoading() }
        if !scope.isEmpty || status=="guest" {
            persist()
            draft = ""; pending = nil; scope = ""
        }
        incoming = nil
        finishFile()
        canSend = false
        items = []
        pages = HistoryPages()
        account = ""
        query = ""
        status = "loading"
        working = false
    }
    private func expire(after seconds:UInt64) {
        deadline?.cancel()
        let tick = generation
        deadline = Task { @MainActor [weak self] in
            do { try await Task.sleep(nanoseconds: seconds * 1_000_000_000) } catch { return }
            guard let self, self.generation == tick else { return }
            self.generation += 1
            self.boot = nil
            self.mounted = false
            self.working = false
            self.needsLibrary = false
            self.worker.stopLoading()
            self.status = self.pending == nil ? "timeout" : "unknown"
        }
    }
    func checkAvailability() {
        guard !scope.isEmpty, mounted, worker.url == state else { refresh(); return }
        read(pending == nil ? "refresh" : "resolve",check:true)
    }
    func refresh() {
        guard boot == nil else { return }
        guard !working else {
            if section != 0 { needsLibrary = true }
            return
        }
        if scope.isEmpty && draft.isEmpty { restore() }
        if !mounted || worker.url != state || status == "offline" {
            generation += 1
            mounted = false
            status = "loading"
            boot = worker.load(URLRequest(url:state,cachePolicy:.reloadIgnoringLocalCacheData,timeoutInterval:10))
            guard boot != nil else { status = "offline";return }
            expire(after:12)
        } else { read(pending == nil ? "refresh" : "resolve") }
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard let boot, boot === navigation else { return }
        self.boot = nil
        deadline?.cancel()
        guard webView.url == state else { status = "offline";return }
        mounted = true
        read(pending == nil ? "refresh" : "resolve")
    }
    private func failed(_ navigation:WKNavigation?) {
        guard let boot, boot === navigation else { return }
        self.boot = nil
        deadline?.cancel()
        mounted = false
        status = pending == nil ? "offline" : "unknown"
    }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error:Error) { failed(navigation) }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error:Error) { failed(navigation) }
    func webViewWebContentProcessDidTerminate(_ webView:WKWebView) { mounted = false; suspend();status="offline" }

    func send() {
        guard (status == "ready" && pending == nil) || (status=="retry" && pending != nil), !working, canSend,
              !draft.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else { return }
        let original = pending
        if original == nil { pending = UUID().uuidString.lowercased() }
        guard persist() else { pending = original; status = "storage";return }
        read("send", reusing:original != nil)
    }
    private func read(_ kind:String, fileID:String? = nil, reusing:Bool = false, check:Bool=false, sharing:GoalRow? = nil) {
        guard !working else { return }
        guard mounted, worker.url == state else { status = pending == nil ? "offline" : "unknown";return }
        guard let file = Bundle.main.url(forResource:"HomeContinuity",withExtension:"js"),
              let source = try? String(contentsOf:file,encoding:.utf8) else { status = "resource";return }
        working = true
        generation += 1
        expire(after:kind == "refresh" && scope.isEmpty && section==0 ? 14 : 24)
        let tick = generation
        var operation:[String:Any] = ["kind":kind,"channels":section != 0,"reusing":reusing]
        if section == 1 {
            position?.bind(to:&operation)
            if kind == "refresh", pages.pageCount > 1, !scope.isEmpty, !account.isEmpty {
                operation["scope"] = scope
                operation["user"] = account
                operation["pageCount"] = pages.pageCount
            }
        }
        if check { operation["recheck"]=true;operation["scope"]=scope }
        if kind=="older" { operation["scope"]=scope; operation["user"]=account; operation["cursor"]=pages.cursor }
        if let fileID {
            operation["id"]=fileID;operation["scope"]=scope
            operation["version"]=items.first(where:{ $0.id=="file:"+fileID })?.version ?? ""
        }
        if let pending { operation["id"] = pending; operation["scope"] = scope; operation["text"] = draft }
        Task { @MainActor in
            let raw: Any? = await withCheckedContinuation { continuation in
                worker.callAsyncJavaScript("return await ("+source+")(op)",
                    arguments:["op":operation],in:nil,in:.defaultClient,completionHandler:{ result in
                        continuation.resume(returning:try? result.get())
                    })
            }
            guard tick == generation else { return }
            deadline?.cancel()
            working = false
            let loadLibrary = needsLibrary && operation["channels"] as? Bool != true
            needsLibrary = false
            defer {
                if loadLibrary && section != 0 && status == "ready" && pending == nil && !working { refresh() }
            }
            let data = raw as? [String:Any] ?? [:]
            if kind != "artifact" { gate = data["gate"] as? String ?? "" }
            status = data["status"] as? String ?? (pending == nil ? "offline" : "unknown")
            if let fileID, status == "artifact" {
                status = offer(data,id:fileID) ? "ready" : "missing"
                return
            }
            let next = data["scope"] as? String ?? ""
            if kind=="older" && status=="ready" && (next != scope || data["user"] as? String != account) {
                status="changed"
            }
            if ["changed","guest","link"].contains(status) || (!next.isEmpty && !scope.isEmpty && next != scope) {
                position = nil
                if !scope.isEmpty { draft = ""; pending = nil }
                scope = ""; query = ""; incoming = nil
                ShareInbox.changeOwner(to:"guest")
                restore()
                if status == "guest" { incoming = ShareInbox.next() }
            }
            if status=="retry", next==scope, pending != nil {
                canSend = data["canSend"] as? Bool == true
                account = data["user"] as? String ?? ""
                items = []
                return
            }
            if !reusing && ["invalid","unsent"].contains(status) { pending = nil;persist() }
            guard status == "ready", !next.isEmpty,
                  let rows = data["items"] as? [[String:Any]],
                  let json = try? JSONSerialization.data(withJSONObject:rows),
                  let goals = try? JSONDecoder().decode([GoalRow].self,from:json) else {
                if status == "ready" { status = "offline" }
                items = []; account = ""; canSend = false
                return
            }
            let removed = data["removed"] as? [String] ?? []
            let cursor = data["cursor"] as? String ?? ""
            if kind=="older" {
                guard let merged = pages.append(goals,to:items,next:cursor,deleted:removed) else {
                    status = "conflict"; items = []; pages = HistoryPages(); canSend = false; return
                }
                items = merged
                canSend = data["canSend"] as? Bool == true
                telegram = data["telegram"] as? Bool == true
                return
            }
            pages = HistoryPages(cursor,deleted:removed,
                                 includesLibrary:kind == "refresh" && operation["channels"] as? Bool == true,
                                 consumed:data["consumed"] as? [String] ?? [])
            let restoring = scope.isEmpty
            scope = next
            ShareInbox.changeOwner(to:key(next))
            if restoring {
                // A local draft is never silently attached to a signed-in identity.
                localAvailable = FileManager.default.fileExists(atPath:localRecord.path)
                draft = ""
                restore()
                if pending != nil { status="loading"; read("resolve");return }
            }
            let channels = data["channels"] as? [String:Bool]
            chatsAvailable = channels?["chats"]==true
            filesAvailable = channels?["files"]==true
            if pending == nil { incoming = ShareInbox.next() }
            account = data["user"] as? String ?? ""
            items = goals
            telegram = data["telegram"] as? Bool == true
            canSend = data["canSend"] as? Bool == true
            if let pending, data["focus"] as? String == pending {
                position = GoalPosition(scope:next,id:pending)
                draft = ""; self.pending = nil;persist(); section = 1
            }
            if let sharing, let position, position.id == sharing.id, section == 1 {
                guard let text=position.verifiedText(sharing,from:goals,owner:next) else {
                    status="conflict"
                    return
                }
                let payload:[String:Any]=["scope":next,"id":sharing.id,"name":"LUCH.txt",
                    "data":Data(text.utf8).base64EncodedString()]
                if !offer(payload,id:sharing.id) { status="missing" }
            }
        }
    }

    func take(_ entry:ShareInbox.Entry, add:Bool) {
        guard entry.owner == ShareInbox.owner else { incoming = nil; return }
        if add && draft != entry.text && !draft.hasSuffix("\n"+entry.text) {
            let previous = draft
            draft = [draft,entry.text].filter{ !$0.isEmpty }.joined(separator:"\n")
            position = nil
            section = 0
            guard persist() else { draft=previous;status="storage";return }
        }
        _ = ShareInbox.consume(entry)
        incoming = nil
    }
}

// Four vector outlines of the existing luchone.com/assets/luch-ray.svg.
private struct LuchLettering:Shape {
    func path(in rect:CGRect) -> Path {
        var path = Path()
        path.move(to:CGPoint(x:5.3000,y:8.8480))
        path.addLine(to:CGPoint(x:11.9893,y:8.8480))
        path.addLine(to:CGPoint(x:11.9893,y:70.8470))
        path.addCurve(to:CGPoint(x:27.0401,y:73.9990),control1:CGPoint(x:11.9893,y:72.9480),control2:CGPoint(x:17.0062,y:73.9990))
        path.addLine(to:CGPoint(x:88.9160,y:73.9990))
        path.addLine(to:CGPoint(x:88.9160,y:77.1520))
        path.addLine(to:CGPoint(x:5.3000,y:77.1520))
        path.addLine(to:CGPoint(x:5.3000,y:8.8480))
        path.closeSubpath()
        path.move(to:CGPoint(x:110.6560,y:8.3230))
        path.addLine(to:CGPoint(x:117.3450,y:8.3230))
        path.addLine(to:CGPoint(x:117.3450,y:60.1630))
        path.addCurve(to:CGPoint(x:157.4800,y:73.8240),control1:CGPoint(x:117.3450,y:70.3210),control2:CGPoint(x:134.0680,y:73.8240))
        path.addCurve(to:CGPoint(x:197.6160,y:60.1630),control1:CGPoint(x:180.8930,y:73.8240),control2:CGPoint(x:197.6160,y:70.3210))
        path.addLine(to:CGPoint(x:197.6160,y:8.3230))
        path.addLine(to:CGPoint(x:204.3050,y:8.3230))
        path.addLine(to:CGPoint(x:204.3050,y:61.5650))
        path.addCurve(to:CGPoint(x:157.4800,y:77.6770),control1:CGPoint(x:204.3050,y:73.1240),control2:CGPoint(x:182.5650,y:77.6770))
        path.addCurve(to:CGPoint(x:110.6560,y:61.5650),control1:CGPoint(x:132.3960,y:77.6770),control2:CGPoint(x:110.6560,y:73.1240))
        path.addLine(to:CGPoint(x:110.6560,y:8.3230))
        path.closeSubpath()
        path.move(to:CGPoint(x:324.7120,y:16.8850))
        path.addLine(to:CGPoint(x:319.6950,y:20.7380))
        path.addCurve(to:CGPoint(x:251.1300,y:15.1340),control1:CGPoint(x:294.6100,y:12.6820),control2:CGPoint(x:269.5250,y:10.2300))
        path.addCurve(to:CGPoint(x:229.3900,y:42.1050),control1:CGPoint(x:232.7340,y:20.3880),control2:CGPoint(x:229.3900,y:31.5970))
        path.addCurve(to:CGPoint(x:256.1470,y:71.5280),control1:CGPoint(x:229.3900,y:56.8170),control2:CGPoint(x:237.7510,y:66.2740))
        path.addCurve(to:CGPoint(x:321.3670,y:63.4720),control1:CGPoint(x:279.5590,y:77.4830),control2:CGPoint(x:307.9880,y:71.8780))
        path.addLine(to:CGPoint(x:326.3840,y:67.3250))
        path.addCurve(to:CGPoint(x:251.1300,y:74.3300),control1:CGPoint(x:311.3330,y:76.7820),control2:CGPoint(x:279.5590,y:80.6350))
        path.addCurve(to:CGPoint(x:221.0280,y:42.1050),control1:CGPoint(x:227.7170,y:68.3760),control2:CGPoint(x:221.0280,y:56.8170))
        path.addCurve(to:CGPoint(x:249.4580,y:11.9810),control1:CGPoint(x:221.0280,y:29.1450),control2:CGPoint(x:229.3900,y:18.2860))
        path.addCurve(to:CGPoint(x:324.7120,y:16.8850),control1:CGPoint(x:277.8870,y:4.6260),control2:CGPoint(x:307.9880,y:10.5800))
        path.closeSubpath()
        path.move(to:CGPoint(x:348.1240,y:8.8480))
        path.addLine(to:CGPoint(x:354.8130,y:8.8480))
        path.addLine(to:CGPoint(x:354.8130,y:40.0230))
        path.addCurve(to:CGPoint(x:410.0000,y:40.0230),control1:CGPoint(x:371.5360,y:38.6220),control2:CGPoint(x:389.9320,y:38.6220))
        path.addLine(to:CGPoint(x:410.0000,y:8.8480))
        path.addLine(to:CGPoint(x:416.6890,y:8.8480))
        path.addLine(to:CGPoint(x:416.6890,y:77.1520))
        path.addLine(to:CGPoint(x:410.0000,y:77.1520))
        path.addLine(to:CGPoint(x:410.0000,y:43.8760))
        path.addCurve(to:CGPoint(x:354.8130,y:43.8760),control1:CGPoint(x:389.9320,y:42.1240),control2:CGPoint(x:371.5360,y:42.1240))
        path.addLine(to:CGPoint(x:354.8130,y:77.1520))
        path.addLine(to:CGPoint(x:348.1240,y:77.1520))
        path.addLine(to:CGPoint(x:348.1240,y:8.8480))
        path.closeSubpath()
        return path.applying(CGAffineTransform(scaleX:rect.width/422,y:rect.height/86))
    }
}

// The quiet state, not a progress meter. No microphone session or animation
// is started by displaying the home screen.
private struct PearlLight:View {
    let diameter:CGFloat
    var body:some View {
        ZStack {
            Circle().fill(RadialGradient(colors:[.white,Pearl.glow,Pearl.glow.opacity(0)],
                center:.center,startRadius:diameter*0.16,endRadius:diameter*0.78))
                .frame(width:diameter*1.6,height:diameter*1.6)
            Circle().fill(RadialGradient(colors:[Pearl.color(0xfffef9),Pearl.color(0xfffef7),Pearl.glow,Pearl.color(0xa6ceca)],
                center:UnitPoint(x:0.63,y:0.39),startRadius:0,endRadius:diameter*0.7))
                .frame(width:diameter,height:diameter)
                .overlay(Circle().strokeBorder(.white.opacity(0.82),lineWidth:1))
                .shadow(color:Pearl.accent.opacity(0.17),radius:16,x:-4,y:12)
            ZStack {
                Ellipse().stroke(Pearl.accent.opacity(0.20),lineWidth:0.8)
                Ellipse().stroke(Pearl.accent.opacity(0.12),lineWidth:0.7).rotationEffect(.degrees(4))
                Circle().fill(Color.white).frame(width:9,height:9)
                    .overlay(Circle().stroke(Pearl.accent.opacity(0.37),lineWidth:0.6))
                    .shadow(color:.white,radius:8)
                    .offset(x:diameter*0.52,y:diameter*0.16)
            }.frame(width:diameter*1.57,height:diameter*0.43).rotationEffect(.degrees(-30))
        }.frame(width:diameter*1.66,height:diameter*1.36).accessibilityHidden(true)
    }
}

struct NativeHome: View {
    @ObservedObject var model:MobileWorkspace
    let open:(String)->Void
    @Environment(\.horizontalSizeClass) private var width
    @Environment(\.dynamicTypeSize) private var type
    @State private var review = false
    @State private var navigationOpen = false
    @State private var actionsOpen = false
    @State private var selectingText = false
    @State private var importError = false
    @State private var importOwner = ""
    @State private var returnTo:GoalPosition?
    @FocusState private var editing:Bool
    private func t(_ en:String,_ ru:String)->String { model.language.label(en,ru) }
    private var home:String { "/home/?lang=" + model.language.rawValue }
    private func accountPage() {
        editing = false
        open(signed || model.status=="link" ? home+"#permissions" : home)
    }
    private var signed:Bool { model.status == "ready" }
    private var guest:Bool { model.status == "guest" }
    private var blank:Bool { model.draft.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty }
    private var selected:GoalRow? { signed ? model.position?.item(in:model.items,owner:model.scope) : nil }
    private var labels:[String] { [t("New task","Новое поручение"),t("My tasks","Мои дела"),t("Files","Файлы"),"Live"] }
    private func choose(_ index:Int) {
        editing = false
        returnTo = nil
        if index == 3 { open("/home/telegram/oauth/agent/app/?entry=home&lang="+model.language.rawValue);return }
        model.query = ""
        model.position = nil
        model.section = index
        if index != 0 && !guest { model.refresh() }
    }
    private func goBack() {
        guard let current = model.position else { choose(0); return }
        model.position = nil
        if signed, model.pages.returnAnchor(current,owner:model.scope,rows:model.items) != nil {
            returnTo = current
        } else {
            returnTo = nil
            model.refresh()
        }
    }
    private func inspect(_ row:GoalRow) {
        guard signed, !model.working else { return }
        editing = false
        model.position = GoalPosition(scope:model.scope,id:row.id)
        model.section = row.source == "file" ? 2 : 1
    }
    private func title(_ text:String) -> some View {
        Text(text).font(Pearl.face(28,strong:true,relative:.title)).tracking(-1.26)
            .fixedSize(horizontal:false,vertical:true).accessibilityAddTraits(.isHeader)
    }
    private var toolbar:some View {
        HStack(spacing:0) {
            if model.section==0 {
                Button { editing = false; navigationOpen = true } label: {
                    Image(systemName:"line.3.horizontal").font(.title3).frame(width:48,height:48).contentShape(Rectangle())
                }.accessibilityLabel(t("Menu","Меню")).accessibilityIdentifier("menu")
                    .confirmationDialog(t("Menu","Меню"),isPresented:$navigationOpen,titleVisibility:.visible) {
                        Button(labels[1]) { choose(1) }
                        Button(labels[2]) { choose(2) }
                        Button(t("Talk in Live","Говорить в Live")) { choose(3) }
                        Button(t("Assistants","Ассистенты")) { open(home+"#assistants") }
                        Button(signed ? t("My account","Мой аккаунт") : t("Sign in","Войти")) { accountPage() }
                        Button(t("Cancel","Отмена"),role:.cancel) {}
                    }
            } else {
                Button(action:goBack) {
                    Image(systemName:"chevron.backward").frame(width:48,height:48).contentShape(Rectangle())
                }.accessibilityLabel(t("Back","Назад"))
            }
            Spacer(minLength:0)
            Button { model.language = model.language.alternate } label: {
                Text(t("РУ","EN")).font(Pearl.face(15,strong:true))
                    .frame(minWidth:44,minHeight:44).contentShape(Rectangle())
            }.accessibilityLabel(t("Переключить на русский","Switch to English"))
                .accessibilityIdentifier("language")
            Button(action:accountPage) {
                Image(systemName:"person.crop.circle").font(.title2).frame(width:48,height:48).contentShape(Rectangle())
            }.accessibilityLabel(signed ? t("My account","Мой аккаунт") : t("Sign in","Войти"))
                .accessibilityIdentifier("account")
        }.background {
            LuchLettering().fill(Pearl.ink).frame(width:84,height:17).accessibilityLabel("LUCH")
        }.padding(.horizontal,12).padding(.vertical,4)
    }
    private var actions:some View {
        Button {
            editing = false
            actionsOpen = true
        } label: {
            HStack(spacing:6) {
                Image(systemName:"plus").font(.body)
                Text(t("Actions","Действия")).font(Pearl.face(15,strong:true))
            }.frame(minWidth:44,minHeight:46).padding(.horizontal,6).contentShape(Rectangle())
        }.accessibilityIdentifier("actions")
        .confirmationDialog(t("Actions","Действия"),isPresented:$actionsOpen,titleVisibility:.visible) {
            if model.pending == nil {
                Button(t("Add text from a file","Добавить текст из файла")) {
                    importOwner = model.scope
                    selectingText = true
                }
                if signed && model.localAvailable {
                    Button(t("Add draft from this device","Добавить черновик с устройства")) { model.importLocal() }
                }
            }
            Button(t("My files","Мои файлы")) { choose(2) }
            Button(t("Talk in Live","Говорить в Live")) { choose(3) }
            Button(t("Tools","Инструменты")) { open(home+"#assistants") }
            Button(t("Cancel","Отмена"),role:.cancel) {}
        }
        .fileImporter(isPresented:$selectingText,allowedContentTypes:[.plainText]) { result in
            do {
                let url = try result.get()
                let scoped = url.startAccessingSecurityScopedResource()
                defer { if scoped { url.stopAccessingSecurityScopedResource() } }
                let file = try FileHandle(forReadingFrom:url)
                defer { try? file.close() }
                guard model.scope == importOwner, model.pending == nil,
                      try file.seekToEnd() <= 4096 else { importError = true; return }
                try file.seek(toOffset:0)
                guard let data = try file.read(upToCount:4097),
                      let newDraft = DraftText.appending(data,to:model.draft) else { importError = true; return }
                model.edit(newDraft)
                editing = true
            } catch let error as CocoaError where error.code == .userCancelled { }
            catch { importError = true }
        }
        .alert(t("Couldn’t add text","Не удалось добавить текст"),isPresented:$importError) {
            Button(t("OK","Понятно")) {}
        } message: {
            Text(t("Select a UTF-8 text file. The draft must fit in 4096 bytes.","Выберите текстовый файл UTF-8. Размер черновика — до 4096 байт."))
        }
    }
    private var message:String {
        switch model.status {
        case "ready":
            if model.section==2 { return model.filesAvailable ? t("Recent file tasks","Недавние задачи с файлами") : t("Some files could not be checked.","Часть файлов не удалось проверить.") }
            if model.section==1 && !model.chatsAvailable { return t("Some messages could not be checked.","Часть сообщений не удалось проверить.") }
            if model.section==1 && !model.telegram { return t("Telegram history unavailable.","История Telegram недоступна.") }
            if model.section==0 && !model.canSend {
                if model.gate=="unlinked" { return t("Task access is not confirmed. Your draft is here.","Доступ к поручениям не подтверждён. Черновик остаётся здесь.") }
                if model.gate=="disabled" { return t("A required operation is off. You can still edit your draft.","Для отправки нужна отключённая операция. Можно править черновик.") }
                return t("Sending is unavailable. You can edit your draft and view history.","Отправка недоступна. Можно править черновик и смотреть историю.") }
            return model.section==1 ? t("Recent tasks · ","Недавние задачи · ")+model.account : t("What result do you want?","Какой результат вам нужен?")
        case "guest":
            if model.section==1 { return t("Sign in to see your tasks and messages.","Войдите, чтобы увидеть свои дела и переписку.") }
            if model.section==2 { return t("Sign in to see files from your tasks.","Войдите, чтобы открыть файлы из ваших дел.") }
            return t("Sign in to continue. Your draft stays on this iPhone.","Войдите, чтобы продолжить. Черновик останется на iPhone.")
        case "loading":return t("Checking account…","Проверяю аккаунт…")
        case "timeout":return t("The account isn’t responding. Try again.","Аккаунт пока не отвечает. Попробуйте ещё раз.")
        case "resource":return t("Update the app to check your account.","Для проверки аккаунта обновите приложение.")
        case "changed":return t("Account changed. Refresh.","Аккаунт изменился. Обновите историю.")
        case "link":return t("Could not verify access to tasks.","Не удалось подтвердить доступ к задачам.")
        case "missing":return t("File not verified or not available.","Файл не подтверждён или недоступен.")
        case "unsent":return t("Nothing sent. Your draft is here.","Отправки не было. Текст остался в черновике.")
        case "storage":return t("Could not save your draft. Check the original task.","Не удалось сохранить черновик. Проверьте исходное дело.")
        case "invalid":return t("Check the text. Limit is 4096 bytes.","Проверьте текст. Предел — 4096 байт.")
        case "conflict":return t("Versions differ. Check the original.","Версии расходятся. Проверьте оригинал.")
        case "retry":return !model.canSend ? t("No receipt yet. Sending is unavailable.","Подтверждения нет. Отправка недоступна.") : t("No receipt yet. You can resend this same request.","Подтверждения нет. Можно повторить запрос с тем же номером.")
        case "unknown":return t("Delivery unconfirmed. Check the original.","Доставка не подтверждена. Проверьте исходную задачу.")
        default:return t("Connection lost. Refresh to check.","Связь прервалась. Обновите данные.")
        }
    }
    private var primaryLabel:String {
        if model.status=="retry" { return model.canSend ? t("Review retry","Проверить повтор") : t("Check again","Проверить снова") }
        if model.pending != nil { return t("Check delivery","Проверить отправку") }
        if guest || model.status=="loading" { return t("Sign in","Войти") }
        if model.status=="link" { return t("Account","Аккаунт") }
        if !signed { return t("Refresh","Обновить") }
        if blank { return t("Talk","Говорить") }
        return model.canSend ? t("Delegate","Поручить") : t("Check again","Проверить снова")
    }
    private var canTalk:Bool { signed && blank && model.pending == nil }
    private func primary() {
        editing=false
        if model.status=="retry" && model.canSend { review = true }
        else if model.status=="retry" { model.checkAvailability() }
        else if model.pending != nil { model.refresh() }
        else if guest || model.status=="loading" || model.status=="link" { accountPage() }
        else if !signed { model.refresh() }
        else if canTalk { choose(3) }
        else if !model.canSend { model.checkAvailability() }
        else { review = true }
    }
    private var editor:some View {
        VStack(alignment:.leading,spacing:10) {
            let placeholder=t("Type or speak…","Напишите или скажите…")
            TextField(placeholder,text:Binding(get:{model.draft},set:model.edit),axis:.vertical)
                .textFieldStyle(.plain).lineLimit(3...9).focused($editing)
                .disabled(model.pending != nil).accessibilityLabel(placeholder).accessibilityIdentifier("goal")
            let layout = type.isAccessibilitySize ? AnyLayout(VStackLayout(alignment:.leading,spacing:4)) : AnyLayout(HStackLayout(spacing:6))
            layout {
                actions
                if !type.isAccessibilitySize { Spacer(minLength:0) }
                Button(action:primary) {
                    HStack(spacing:8) {
                        if model.working && model.status != "loading" { ProgressView().tint(.white) }
                        else if canTalk { Image(systemName:"waveform") }
                        Text(primaryLabel).font(Pearl.face(15,strong:true)).fixedSize(horizontal:false,vertical:true)
                    }
                    .foregroundColor(.white).padding(.horizontal,17).padding(.vertical,8).frame(minHeight:46)
                    .background(Pearl.primary,in:Capsule())
                }.disabled(model.working && (model.status != "loading" || model.pending != nil))
                    .accessibilityIdentifier(canTalk ? "voice-first-live" : "primary")
            }
        }
        .padding(16).background(.white,in:RoundedRectangle(cornerRadius:20))
        .compositingGroup().shadow(color:Pearl.primary.opacity(0.063),radius:17,x:0,y:12)
    }

    private func detail(_ row:GoalRow)->String {
        if row.source=="chat" { return home+"#chat="+String(row.id.dropFirst(5)) }
        if row.source=="file" { return home+"#files="+String(row.id.dropFirst(5)) }
        return home+"#task="+row.id
    }
    private func rowState(_ row:GoalRow)->String {
        let translations = ["VERIFIED":t("Verified","Проверено"),"SAVED":t("Saved","Сохранено"),
            "RESULT_SAVED":t("Saved","Сохранено"),"UNKNOWN":t("Check status","Проверить статус"),
            "CANCELLED":t("Cancelled","Отменено"),"STOPPED":t("Stopped","Остановлено"),
            "ACTIVE":t("In progress","В работе"),"ACCEPTED":t("Accepted","Принято"),
            "PAUSING":t("Pausing","Пауза после текущего шага"),"STOPPING":t("Stopping","Останавливается"),
            "UNCONFIRMED":t("Checking submission","Проверяем отправку"),
            "PENDING":t("In progress","В работе"),"WAITING_INPUT":t("Needs you","Нужен ответ"),
            "REJECTED":t("Rejected","Отклонено"),"PAUSED":t("Paused","На паузе"),
            "FILE":t("Check and share","Проверить и поделиться"),"WAIT":t("Check status","Проверить статус"),
            "ANSWER":t("Reply saved","Ответ сохранён")]
        return translations[row.state] ?? t("Check status","Проверить состояние")
    }
    private func origin(_ row:GoalRow)->String {
        ["chat":t("Chat","Чат"),"file":t("File","Файл"),"telegram":"Telegram",
         "agent_web":t("Web agent","Веб-агент"),"extension":t("Extension","Расширение"),
         "home":t("Website","Сайт")][row.source] ?? "LUCH"
    }
    private func caption(_ row:GoalRow)->String {
        row.title.isEmpty ? t("File · ","Файл · ")+String(row.id.suffix(6)) : row.title
    }
    private func brief(_ row:GoalRow) -> some View {
        Button { inspect(row) } label: {
            HStack(spacing:12) {
                VStack(alignment:.leading,spacing:6) {
                    Text(origin(row)+" · "+rowState(row)).font(Pearl.face(13,strong:true,relative:.caption))
                        .foregroundColor(Pearl.accent)
                    Text(caption(row)).font(Pearl.face(16,strong:true)).lineLimit(type.isAccessibilitySize ? nil : 3)
                    if !row.result.isEmpty {
                        Text(row.result).font(Pearl.face(15)).foregroundColor(Pearl.muted).lineLimit(2)
                    }
                }.frame(maxWidth:.infinity,alignment:.leading)
                Image(systemName:"chevron.forward").font(.footnote).foregroundColor(Pearl.muted)
            }.frame(maxWidth:.infinity,minHeight:52,alignment:.leading)
             .padding(.vertical,8).contentShape(Rectangle()).multilineTextAlignment(.leading)
        }.buttonStyle(.plain).disabled(model.working)
    }
    @ViewBuilder private var connection:some View {
        if !signed || (!model.canSend && model.section==0) || model.section != 0 {
            VStack(alignment:.leading,spacing:6) {
                Text(message).font(Pearl.face(15)).foregroundColor(Pearl.muted)
                    .fixedSize(horizontal:false,vertical:true)
                if model.section != 0 || (signed && !model.canSend && blank) {
                    Button {
                        if signed && !model.canSend { model.checkAvailability() }
                        else if guest || model.status=="loading" || model.status=="link" { accountPage() }
                        else { model.refresh() }
                    } label: {
                        Text(guest || model.status=="loading" ? t("Sign in","Войти") : model.status=="link" ? t("Account","Аккаунт") : t("Refresh","Обновить"))
                            .font(Pearl.face(15,strong:true)).foregroundColor(.white)
                            .padding(.horizontal,20).frame(minHeight:44).background(Pearl.primary,in:Capsule())
                    }.disabled(model.working && model.status != "loading")
                }
            }.frame(maxWidth:.infinity,alignment:.leading)
        }
    }
    private func start(_ size:CGSize) -> some View {
        let compact = size.height < 550 || editing || type.isAccessibilitySize
        let diameter = min(180,min(size.width*0.49,size.height*0.23))
        return ScrollView {
            VStack(spacing:18) {
                if !compact { PearlLight(diameter:diameter) }
                title(t("What can I take care of?","Что взять на себя?")).multilineTextAlignment(.center)
                editor
                connection
                if signed && model.localAvailable && model.pending==nil {
                    Button(t("Add draft from this device","Добавить черновик с устройства")) { model.importLocal() }
                        .frame(minHeight:48).disabled(model.working)
                }
                if signed && !editing, let item = model.items.first(where: { $0.state=="WAITING_INPUT" }) ?? model.items.first {
                    brief(item)
                }
                if !signed && !guest && model.status != "loading" && model.status != "retry" {
                    Button(t("Open my account","Открыть аккаунт")) { accountPage() }.frame(minHeight:44)
                }
            }.padding(.horizontal,20).padding(.vertical,16).frame(maxWidth:600)
                .frame(maxWidth:.infinity,minHeight:max(0,size.height-50),alignment:compact ? .top : .center)
        }.refreshable { model.refresh() }.scrollDismissesKeyboard(.interactively)
    }
    private var library:some View {
        let files = model.section==2
        let visible = model.items.filter {
            ($0.source=="file") == files && ($0.earlier != true || !model.query.isEmpty)
                && (model.query.isEmpty || $0.title.localizedCaseInsensitiveContains(model.query)
                      || $0.result.localizedCaseInsensitiveContains(model.query))
        }
        return ScrollViewReader { reader in
          ScrollView {
            LazyVStack(alignment:.leading,spacing:12) {
                title(labels[files ? 2 : 1])
                connection
                if signed {
                    TextField(t("Search tasks and results","Поиск по делам и результатам"),text:$model.query)
                        .textFieldStyle(.roundedBorder)
                    if visible.isEmpty {
                        Text(model.query.isEmpty ? t("No recent items here.","Пока нет записей.") : t("No matches on these pages.","На этих страницах совпадений нет."))
                            .foregroundColor(Pearl.muted)
                    }
                    ForEach(visible) { row in
                        brief(row).id(row.id)
                        Divider()
                    }
                    if !files && !model.pages.cursor.isEmpty {
                        Button(t("Show earlier tasks","Показать предыдущие дела")) { model.older() }
                            .frame(minHeight:48).disabled(model.working)
                    }
                    Button(files ? t("All files","Все файлы") : t("All history and messages","Вся история и сообщения")) {
                        open(files ? home+"#files" : home)
                    }.font(Pearl.face(15,strong:true)).foregroundColor(Pearl.accent).frame(minHeight:48)
                }
            }.frame(maxWidth:640).padding(20).frame(maxWidth:.infinity)
          }.refreshable { model.refresh() }.scrollDismissesKeyboard(.interactively)
           .onAppear {
               defer { returnTo = nil }
               guard signed, let previous = returnTo,
                     let row = previous.item(in:visible,owner:model.scope) else { return }
               reader.scrollTo(row.id,anchor:.center)
           }
        }
    }
    private func task(_ row:GoalRow) -> some View {
        ScrollView {
            VStack(alignment:.leading,spacing:18) {
                Text(origin(row)+" · "+rowState(row)).font(Pearl.face(15,strong:true)).foregroundColor(Pearl.accent)
                title(caption(row))
                if !row.result.isEmpty {
                    Text(row.result).textSelection(.enabled).fixedSize(horizontal:false,vertical:true)
                        .frame(maxWidth:.infinity,alignment:.leading).padding(18)
                        .background(.white,in:RoundedRectangle(cornerRadius:20))
                    Button { model.share(row) } label: {
                        Label(t("Share text","Поделиться текстом"),systemImage:"square.and.arrow.up").frame(minHeight:44)
                    }.disabled(model.working)
                }
                Button { open(detail(row)) } label: {
                    Text(row.source=="file" ? t("Verify and share file","Проверить и передать файл")
                         : row.state=="WAITING_INPUT" ? t("Reply in the original","Ответить в исходном деле")
                         : t("Open original","Открыть оригинал"))
                        .font(Pearl.face(15,strong:true)).foregroundColor(.white).multilineTextAlignment(.center)
                        .padding(.horizontal,16).padding(.vertical,12).frame(maxWidth:.infinity,minHeight:48)
                        .background(Pearl.primary,in:Capsule())
                }.disabled(model.working)
                Button { model.refresh() } label: {
                    Label(t("Check status","Проверить состояние"),systemImage:"arrow.clockwise")
                        .frame(maxWidth:.infinity,minHeight:46)
                }.disabled(model.working)
            }.frame(maxWidth:630).padding(20).frame(maxWidth:.infinity)
        }.refreshable { model.refresh() }
    }
    private var rail:some View {
        VStack(alignment:.leading,spacing:4) {
            ForEach(0..<4,id:\.self) { i in
                Button { choose(i) } label: {
                    Label(labels[i],systemImage:["square.and.pencil","list.bullet","folder","waveform"][i])
                        .frame(maxWidth:.infinity,minHeight:48,alignment:.leading)
                        .padding(.horizontal,14)
                        .background(i==model.section ? Pearl.glow : Color.clear,in:RoundedRectangle(cornerRadius:16))
                }.accessibilityAddTraits(i==model.section ? .isSelected : [])
            }
            Divider()
            if signed {
                ScrollView {
                    LazyVStack(alignment:.leading,spacing:6) {
                        ForEach(model.items.filter { $0.earlier != true }.prefix(12)) { row in
                            brief(row)
                        }
                    }
                }
            }
            Spacer(minLength:0)
        }.padding(16)
    }
    @ViewBuilder private func workspace(_ size:CGSize)->some View {
        if model.section==0 { start(size) }
        else if let selected { task(selected).id(selected.id) }
        else if signed && model.position != nil {
            VStack(spacing:15) {
                Text(t("This item is no longer available.","Эта запись больше недоступна."))
                Button(labels[model.section==2 ? 2 : 1]) { model.position=nil }.frame(minHeight:44)
            }.padding().frame(maxWidth:.infinity,maxHeight:.infinity)
        } else { library }
    }
    var body: some View {
        GeometryReader { outside in
            HStack(spacing:0) {
                if width == .regular && outside.size.width >= 730 && !type.isAccessibilitySize {
                    rail.frame(width:min(320,outside.size.width*0.34))
                    Divider()
                }
                VStack(spacing:0) {
                    toolbar
                    GeometryReader { box in
                        workspace(box.size)
                    }
                }
            }
        }
        .background(EllipticalGradient(stops:[.init(color:Pearl.glow,location:0),.init(color:Pearl.paper,location:0.58)],center:.top).ignoresSafeArea())
        .buttonStyle(.plain)
        .font(Pearl.face(16)).foregroundColor(Pearl.ink).tint(Pearl.primary)
        .preferredColorScheme(.light)
        .alert(model.status=="retry" ? t("Retry the same request?","Повторить запрос с тем же номером?") : t("Send task?","Отправить задачу?"),isPresented:$review) {
            Button(t("Send","Отправить")) { model.send() }
            Button(t("Edit","Изменить"),role:.cancel){}
        } message: { Text(model.account+"\n\n"+model.draft) }
        .toolbar {
            if editing {
                ToolbarItemGroup(placement:.keyboard) {
                    Spacer()
                    Button(t("Done","Готово")) { editing = false }
                }
            }
        }
        .onChange(of:model.scope) { _ in review = false; editing = false; returnTo = nil }
        .alert(item:$model.incoming) { entry in
            Alert(title:Text(t("Add to your draft?","Добавить в черновик?")),message:Text(entry.text),
                  primaryButton:.default(Text(t("Add","Добавить"))){ if model.pending==nil { model.take(entry,add:true) } },
                  secondaryButton:.cancel(Text(t("Cancel","Отмена"))){ model.take(entry,add:false) })
        }
    }
}
