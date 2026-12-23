import SwiftUI
import CoreText
import CryptoKit
import WebKit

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

struct HistoryPages {
    private(set) var cursor = ""
    private var visited = Set<String>()
    private var removed = Set<String>()
    init(_ cursor:String = "", deleted:[String] = []) { self.cursor = cursor; self.removed = Set(deleted) }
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

@MainActor final class MobileWorkspace:NSObject, ObservableObject, WKNavigationDelegate {
    @Published var language:RoutePolicy.HomeLanguage = Locale.preferredLanguages.first?.hasPrefix("ru") == true ? .ru : .en
    @Published var draft = ""
    @Published var query = ""
    @Published var section = 0
    @Published var items:[GoalRow] = []
    @Published var status = "loading"
    @Published var account = ""
    @Published var canSend = false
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
    private let worker = WKWebView(frame:.zero)
    private let state = URL(string:"https://luchone.com/home/api/state")!
    private var generation = 0

    override init() {
        super.init()
        worker.navigationDelegate = self
        restore()
    }

    func suspend() {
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
        generation += 1
        working = false
    }
    func checkAvailability() {
        guard !scope.isEmpty, worker.url == state else { refresh(); return }
        read(pending == nil ? "refresh" : "resolve",check:true)
    }
    func refresh() {
        guard !working else { return }
        if scope.isEmpty && draft.isEmpty { restore() }
        if worker.url != state || status == "offline" {
            status = "loading"
            if !worker.isLoading { worker.load(URLRequest(url:state,cachePolicy:.reloadIgnoringLocalCacheData)) }
        } else { read(pending == nil ? "refresh" : "resolve") }
    }
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard webView.url == state else { status = "offline";return }
        if UIApplication.shared.applicationState != .background { read(pending == nil ? "refresh" : "resolve") }
    }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error:Error) { status = "offline" }
    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error:Error) { status = "offline" }
    func webViewWebContentProcessDidTerminate(_ webView:WKWebView) { suspend();status="offline" }

    func send() {
        guard (status == "ready" && pending == nil) || (status=="retry" && pending != nil), !working, canSend,
              !draft.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty else { return }
        let original = pending
        if original == nil { pending = UUID().uuidString.lowercased() }
        guard persist() else { pending = original; status = "storage";return }
        read("send", reusing:original != nil)
    }
    private func read(_ kind:String, fileID:String? = nil, reusing:Bool = false, check:Bool=false) {
        guard !working, worker.url == state,
              let file = Bundle.main.url(forResource:"HomeContinuity",withExtension:"js"),
              let source = try? String(contentsOf:file,encoding:.utf8) else { return }
        working = true
        generation += 1
        let tick = generation
        var operation:[String:Any] = ["kind":kind,"channels":section != 0,"reusing":reusing]
        if check { operation["recheck"]=true;operation["scope"]=scope }
        if kind=="older" { operation["scope"]=scope; operation["user"]=account; operation["cursor"]=pages.cursor }
        if let fileID {
            operation["id"]=fileID;operation["scope"]=scope
            operation["version"]=items.first(where:{ $0.id=="file:"+fileID })?.version ?? ""
        }
        if let pending { operation["id"] = pending; operation["scope"] = scope; operation["text"] = draft }
        Task { @MainActor in
            let raw = try? await worker.callAsyncJavaScript("return await ("+source+")(op)",
                arguments:["op":operation],in:nil,in:.defaultClient)
            guard tick == generation else { return }
            working = false
            let data = raw as? [String:Any] ?? [:]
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
            pages = HistoryPages(cursor,deleted:removed)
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
                draft = ""; self.pending = nil;persist(); section = 1
            }
        }
    }

    func take(_ entry:ShareInbox.Entry, add:Bool) {
        guard entry.owner == ShareInbox.owner else { incoming = nil; return }
        if add && draft != entry.text && !draft.hasSuffix("\n"+entry.text) {
            let previous = draft
            draft = [draft,entry.text].filter{ !$0.isEmpty }.joined(separator:"\n")
            section = 0
            guard persist() else { draft=previous;status="storage";return }
        }
        _ = ShareInbox.consume(entry)
        incoming = nil
    }
}

struct NativeHome: View {
    @ObservedObject var model:MobileWorkspace
    let open:(String)->Void
    @Environment(\.horizontalSizeClass) private var width
    @Environment(\.dynamicTypeSize) private var type
    @State private var review = false
    @FocusState private var editing:Bool
    private func t(_ en:String,_ ru:String)->String { model.language.label(en,ru) }
    private var home:String { "/home/?lang=" + model.language.rawValue }
    private var signed:Bool { model.status == "ready" }
    private var guest:Bool { model.status == "guest" }
    private var labels:[String] { [t("Task","Задача"),t("History","История"),t("Files","Файлы"),"Live"] }
    private var message:String {
        switch model.status {
        case "ready":
            if model.section==2 { return model.filesAvailable ? t("Recent file tasks","Недавние задачи с файлами") : t("Some files could not be checked.","Часть файлов не удалось проверить.") }
            if model.section==1 && !model.chatsAvailable { return t("Some messages could not be checked.","Часть сообщений не удалось проверить.") }
            if model.section==1 && !model.telegram { return t("Telegram history unavailable.","История Telegram недоступна.") }
            if model.section==0 && !model.canSend { return t("Sending is unavailable. You can edit your draft and view history.","Отправка недоступна. Можно править черновик и смотреть историю.") }
            return model.section==1 ? t("Recent tasks · ","Недавние задачи · ")+model.account : t("What result do you want?","Какой результат вам нужен?")
        case "guest":return t("First task free. No sign-up.","Первая задача бесплатно. Без регистрации.")
        case "loading":return t("Checking account…","Проверяю аккаунт…")
        case "changed":return t("Account changed. Refresh.","Аккаунт изменился. Обновите историю.")
        case "link":return t("Could not verify access to tasks.","Не удалось подтвердить доступ к задачам.")
        case "missing":return t("File not verified or not available.","Файл не подтверждён или недоступен.")
        case "unsent":return t("Nothing sent. Your draft is here.","Отправки не было. Текст остался в черновике.")
        case "storage":return t("Draft could not be saved. Nothing sent.","Не удалось сохранить черновик. Отправки не было.")
        case "invalid":return t("Check the text. Limit is 4096 bytes.","Проверьте текст. Предел — 4096 байт.")
        case "conflict":return t("Versions differ. Check the original.","Версии расходятся. Проверьте оригинал.")
        case "retry":return !model.canSend ? t("No receipt yet. Sending is unavailable.","Подтверждения нет. Отправка недоступна.") : t("No receipt yet. You can resend this same request.","Подтверждения нет. Можно повторить запрос с тем же номером.")
        case "unknown":return t("Delivery unconfirmed. Check the original.","Доставка не подтверждена. Проверьте исходную задачу.")
        default:return t("Connection lost. Refresh to check.","Связь прервалась. Обновите данные.")
        }
    }
    private func choose(_ i:Int) {
        editing = false
        switch i {
        case 3: open("/home/telegram/oauth/agent/app/?entry=home&lang="+model.language.rawValue)
        default:model.section=i; if i != 0 { model.refresh() }
        }
    }
    private func tabs(_ rail:Bool) -> some View {
        let layout = rail ? AnyLayout(VStackLayout(spacing:16)) : AnyLayout(HStackLayout(spacing:0))
        return layout {
            ForEach(0..<4,id:\.self) { i in
                Button { choose(i) } label: {
                    VStack(spacing:5) {
                        Image(systemName:["square.and.pencil","clock","folder","waveform"][i]).font(.title3)
                        if !type.isAccessibilitySize || rail {
                            Text(labels[i]).font(Pearl.face(11,strong:true,relative:.caption2))
                        }
                    }.frame(maxWidth:.infinity,minHeight:52).contentShape(Rectangle())
                }
                .foregroundColor(i==model.section ? Pearl.accent : Pearl.muted)
                .accessibilityLabel(labels[i])
                .accessibilityAddTraits(i==model.section ? .isSelected : [])
            }
        }
    }
    private var action:String {
        if model.status=="retry" { return model.canSend ? t("Review retry","Проверить повтор") : t("Check again","Проверить снова") }
        if model.pending != nil { return t("Check delivery","Проверить отправку") }
        if guest { return t("Start","Начать") }
        if !signed { return t("Refresh","Обновить") }
        return model.canSend ? t("Review","Проверить") : t("Check again","Проверить снова")
    }
    private var editor:some View {
        VStack(alignment:.trailing,spacing:8) {
            let placeholder = t("Describe a task…","Опишите задачу…")
            TextField(placeholder,text:Binding(get:{model.draft},set:model.edit),axis:.vertical)
                .lineLimit(3...9).focused($editing).accessibilityLabel(placeholder)
                .disabled(model.pending != nil).accessibilityIdentifier("goal")
            Button(action) {
                editing = false
                if model.status=="retry" && model.canSend { review = true }
                else if model.status=="retry" { model.checkAvailability() }
                else if model.pending != nil { model.refresh() }
                else if guest { open(t("/","/ru/")) }
                else if !signed { model.refresh() }
                else if !model.canSend { model.checkAvailability() }
                else { review = true }
            }
            .font(Pearl.face(15,strong:true)).foregroundColor(.white)
            .padding(.horizontal,18).frame(minHeight:46)
            .background(Pearl.primary,in:Capsule())
            .disabled(model.working || (signed && model.canSend && model.draft.trimmingCharacters(in:.whitespacesAndNewlines).isEmpty && model.pending==nil))
            .accessibilityIdentifier("primary")
        }
        .padding(16).background(.white,in:RoundedRectangle(cornerRadius:20))
        .overlay(RoundedRectangle(cornerRadius:20).stroke(Pearl.line,lineWidth:1))
        .compositingGroup()
        .shadow(color:Pearl.primary.opacity(0.063),radius:17,x:0,y:12)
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
            "ACTIVE":t("In progress","В работе"),"ACCEPTED":t("In progress","В работе"),
            "PENDING":t("In progress","В работе"),"WAITING_INPUT":t("Needs you","Нужен ответ"),
            "REJECTED":t("Rejected","Отклонено"),"PAUSED":t("Paused","На паузе"),
            "FILE":t("Check and share","Проверить и поделиться"),"WAIT":t("Check status","Проверить статус"),
            "ANSWER":t("Reply saved","Ответ сохранён")]
        return translations[row.state] ?? row.state
    }
    private var goals:some View {
        let visible = model.section==0 ? Array(model.items.prefix(1)) : model.items.filter {
            ($0.source=="file") == (model.section==2) && ($0.earlier != true || !model.query.isEmpty) && (model.query.isEmpty || $0.title.localizedCaseInsensitiveContains(model.query) || $0.result.localizedCaseInsensitiveContains(model.query))
        }
        return VStack(alignment:.leading,spacing:12) {
            if model.section != 0 && visible.isEmpty { Text(t("No matching recent tasks.","Нет подходящих недавних задач.")) }
            ForEach(visible) { row in
                Divider()
                Button { open(detail(row)) } label: {
                    VStack(alignment:.leading,spacing:6) {
                        let source = ["chat":t("Chat","Чат"),"file":t("File","Файл"),"telegram":"Telegram","extension":t("Extension","Расширение")][row.source] ?? "LUCH"
                        let state = rowState(row)
                        Text(source+" · "+state).font(Pearl.face(13,strong:true,relative:.caption)).foregroundColor(Pearl.accent)
                        Text(row.title.isEmpty ? t("File task · ","Задача с файлом · ")+String(row.id.suffix(6)) : row.title).font(Pearl.face(16,strong:true)).lineLimit(3)
                        if !row.result.isEmpty { Text(row.result).foregroundColor(Pearl.muted).lineLimit(4) }
                    }.frame(maxWidth:.infinity,minHeight:48,alignment:.leading).multilineTextAlignment(.leading)
                }.buttonStyle(.plain)
            }
            if model.section == 2 { Button(t("All files","Все файлы")) { open(home+"#files") }.frame(minHeight:44) }
            if model.section == 1 && !model.pages.cursor.isEmpty {
                Button(t("Show earlier tasks","Показать предыдущие задачи")) { model.older() }
                    .frame(minHeight:48).disabled(model.working)
            }
            if model.section == 1 { Button(t("All history and messages","Вся история и сообщения")) { open(home) }.frame(minHeight:44) }
        }
    }
    private var dashboard:some View {
        ScrollView {
            VStack(alignment:.leading,spacing:0) {
                HStack(spacing:10) {
                    Image("luch_wordmark").resizable().interpolation(.high).frame(width:48,height:48)
                        .clipShape(RoundedRectangle(cornerRadius:11)).accessibilityLabel("LUCH")
                    if !type.isAccessibilitySize {
                        Text(t("You live. LUCH works.","Ты живёшь — ЛУЧ работает.")).font(Pearl.face(12,relative:.caption)).foregroundColor(Pearl.muted).frame(maxWidth:116,alignment:.leading)
                    }
                    Spacer()
                    Button((signed || model.status=="retry") ? t("Account","Аккаунт") : t("Sign in","Войти")) { open(home+"#permissions") }
                        .font(Pearl.face(14,strong:true)).padding(.horizontal,14).frame(minHeight:44)
                        .overlay(RoundedRectangle(cornerRadius:22).strokeBorder(Pearl.line,lineWidth:1))
                }
                Text(model.section==0 ? t("How can I help?","Чем вам помочь?") : model.section==2 ? labels[2] : t("Your history","Ваша история"))
                    .font(Pearl.face(28,strong:true,relative:.title)).tracking(-1.26)
                    .padding(.top,model.section==0 && !editing && !type.isAccessibilitySize ? 94 : 24).accessibilityAddTraits(.isHeader)
                Text(message).font(Pearl.face(15)).foregroundColor(Pearl.muted).padding(.top,10).padding(.bottom,20)
                if model.section==0 {
                    editor
                    if guest { Button(t("Open browser","Открыть браузер")) { open("/home/guest-browser/?lang="+model.language.rawValue) }.frame(minHeight:48) }
                    if signed && model.localAvailable && model.pending==nil {
                        Button(t("Add draft from this device","Добавить черновик с устройства")) { model.importLocal() }
                            .frame(minHeight:48).disabled(model.working)
                    }
                    if signed { Button(t("Resume a task","Продолжить задачу")) { choose(1) }.frame(minHeight:48) }
                } else {
                    if signed { TextField(t("Search recent","Поиск по недавним"),text:$model.query).textFieldStyle(.roundedBorder) }
                    Button(t("Refresh","Обновить")) { model.refresh() }.frame(minHeight:48)
                }
                if signed { goals }
            }.padding(.horizontal,20).padding(.vertical,12).frame(maxWidth:680)
            .frame(maxWidth:.infinity)
        }.refreshable { model.refresh() }.scrollDismissesKeyboard(.interactively)
    }
    var body: some View {
        HStack(spacing:0) {
            if width == .regular { tabs(true).frame(width:110); Divider() }
            VStack(spacing:0) {
                dashboard
                if width != .regular && !editing { tabs(false).padding(.vertical,6) }
            }
        }
        .background(EllipticalGradient(stops:[.init(color:Pearl.glow,location:0),.init(color:Pearl.paper,location:0.58)],center:.top).ignoresSafeArea())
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
        .onChange(of:model.scope) { _ in review = false }
        .alert(item:$model.incoming) { entry in
            Alert(title:Text(t("Add to your draft?","Добавить в черновик?")),message:Text(entry.text),
                  primaryButton:.default(Text(t("Add","Добавить"))){ if model.pending==nil { model.take(entry,add:true) } },
                  secondaryButton:.cancel(Text(t("Cancel","Отмена"))){ model.take(entry,add:false) })
        }
    }
}
