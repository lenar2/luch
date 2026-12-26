"""Offscreen macOS SwiftUI check of the app's NativeHome view. Not an iOS simulator."""
from pathlib import Path
import subprocess,os,sys
root=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1]).resolve()
out.mkdir(parents=True,exist_ok=True)
if os.getloadavg()[0]>8: print('busy',os.getloadavg());sys.exit(2)
src=(root/'Sources/MobileWorkspace.swift').read_text()
# Test the shipping persistence methods in a new private temporary directory.
storage=src[src.index('    private struct Recovery:'):src.index('    @Published var incoming:ShareInbox.Entry?')]
storage=storage.replace('FileManager.default.urls(for:.applicationSupportDirectory,in:.userDomainMask)[0]','sandbox')
# Use the actual view and type styles. Inject offline UI state and the two
# UIKit traits missing from the macOS SDK, without starting WebKit or a login.
src=src[:src.index('@MainActor final class MobileWorkspace')]+r'''
enum RoutePolicy {
    enum HomeLanguage:String {
        case ru,en
        var alternate:Self { self == .ru ? .en : .ru }
        func label(_ en:String,_ ru:String)->String { self == .ru ? ru : en }
    }
}
enum ShareInbox { struct Entry:Identifiable { let text:String;let id=UUID() } }
final class MobileWorkspace:ObservableObject {
    @Published var language:RoutePolicy.HomeLanguage = .ru
    @Published var draft = ""
    @Published var query = ""
    @Published var section = 0
    @Published var items:[GoalRow] = []
    @Published var status = "guest"
    @Published var account = ""
    @Published var canSend = false
    @Published var gate = ""
    @Published var position:GoalPosition?
    @Published var telegram = false
    @Published var working = false
    @Published var pages = HistoryPages()
    func older() {}
    func share(_ row:GoalRow) {}

    @Published var chatsAvailable = true
    @Published var filesAvailable = true
    @Published var incoming:ShareInbox.Entry?
    @Published var pending:String?
    @Published var scope = ""
    func refresh() {}
    func checkAvailability() {}
    let sandbox:URL
    init(_ folder:URL = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)) {
        sandbox=folder
        restore()
    }
    func restoreForTest(_ owner:String) { scope=owner;draft="";pending=nil;restore() }
''' + storage + r'''
    func send() {}
    func take(_ entry:ShareInbox.Entry,add:Bool) {}
}
enum Layout { case compact,regular }
''' + src[src.index("private struct LuchLettering:Shape"):]
src=src.replace(r'@Environment(\.horizontalSizeClass) private var width','let width:Layout')
src=src.replace('Image("luch_wordmark")','Image(nsImage:NSImage(contentsOfFile:"Resources/luch_wordmark.png")!)')
src=src.replace('.scrollDismissesKeyboard(.interactively)','')
src=src.replace('placement:.keyboard','placement:.automatic')
src+='''
import AppKit
let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
Pearl.registerFonts()
let sample=GoalRow(id:"a",title:"A",source:"telegram",state:"SAVED",result:"",version:"1",updated:"")
let older=GoalRow(id:"b",title:"B",source:"extension",state:"SAVED",result:"",version:"1",updated:"")
let changed=GoalRow(id:"a",title:"A",source:"telegram",state:"SAVED",result:"",version:"2",updated:"")
var pages=HistoryPages("first")
precondition(pages.append([sample,older],to:[sample],next:"second")==[sample,older])
precondition(pages.append([],to:[sample],next:"first")==nil)
precondition(pages.append([changed],to:[sample],next:"third")==nil)
precondition(pages.append([],to:[sample],next:"")==[sample])
print("history pages 4/4")
func checkStorage() {
    let folder=FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
    defer { try? FileManager.default.removeItem(at:folder) }
    let first=MobileWorkspace(folder)
    first.status="offline";first.edit("Device draft")
    let next=MobileWorkspace(folder)
    precondition(next.draft=="Device draft")
    next.status="ready";next.restoreForTest("A")
    precondition(next.draft.isEmpty)
    next.edit("Account A");next.restoreForTest("B")
    precondition(next.draft.isEmpty)
    next.restoreForTest("A")
    precondition(next.draft=="Account A")
    next.importLocal()
    precondition(next.draft=="Account A"+"\\n"+"Device draft")
    let last=MobileWorkspace(folder)
    precondition(last.draft.isEmpty)
    last.restoreForTest("A")
    precondition(last.draft==next.draft)
    print("offline drafts 7/7")
}
checkStorage()
for weight in [400,550] {
    let path=URL(fileURLWithPath:"Resources/inter_\\(weight).ttf")
    CTFontManagerRegisterFontsForURL(path as CFURL,.process,nil)
}
for (w,h,shot) in [(390,844,"390"),(900,1000,"900"),(320,720,"320"),
                  (390,844,"history"),(390,844,"offline"),(390,844,"retry")] {
    let model=MobileWorkspace()
    if shot=="history" {
        model.status="ready"
        model.canSend=true
        model.account="demo"
        model.section=1
        model.telegram=true
        model.pages=HistoryPages("fixture")
        model.items=[GoalRow(id:"42763bc7-38dc-4c62-974f-bb46708335e7",title:"Составить список для поездки",
            source:"telegram",state:"VERIFIED",result:"Паспорт, билеты, зарядка",version:"1",updated:"")]
    }
    if shot=="offline" { model.status="offline";model.section=1 }
    if shot=="retry" {
        model.status="retry"
        model.canSend=true
        model.pending="42763bc7-38dc-4c62-974f-bb46708335e7"
        model.draft="Составить список для поездки"
        model.account="demo"
    }
    let content=NativeHome(model:model,open:{ _ in },width:w>680 ? .regular : .compact)
        .buttonStyle(.plain).textFieldStyle(.plain)
        .environment(\\.dynamicTypeSize,w==320 ? .accessibility2 : .large)
        .frame(width:CGFloat(w),height:CGFloat(h))
    let rect=NSRect(x:0,y:0,width:w,height:h)
    let view=NSHostingView(rootView:content)
    let window=NSWindow(contentRect:rect,styleMask:[.borderless],backing:.buffered,defer:false)
    window.contentView=view
    view.frame=rect
    view.layoutSubtreeIfNeeded()
    RunLoop.main.run(until:Date().addingTimeInterval(0.25))
    view.displayIfNeeded()
    let bitmap=view.bitmapImageRepForCachingDisplay(in:rect)!
    view.cacheDisplay(in:rect,to:bitmap)
    let data=bitmap.representation(using:.png,properties:[:])!
    try! data.write(to:URL(fileURLWithPath:CommandLine.arguments[1]+"/swiftui-host-\\(shot).png"))
    print(w,h,data.count)
}
'''
if "--agent" in sys.argv or "--iphone" in sys.argv:
    start=src.index('let sample=GoalRow')
    end=src.index('for weight in [400,550]')
    src=src[:start]+src[end:]
    start=src.index('for (w,h,shot) in')
    end=src.index('    let content=NativeHome')
    src=src[:start]+'''for (w,h,shot) in [(390,844,"agent-390"),(320,740,"agent-320"),(900,920,"agent-pad"),(390,844,"agent-result"),(390,844,"agent-access")] {
    let model=MobileWorkspace()
    model.status="ready"
    model.canSend = shot != "agent-access"
    model.gate = model.canSend ? "ready" : "disabled"
    model.scope="owner-A"
    model.account="demo"
    if w==320 || !model.canSend { model.draft="Подготовь список для похода" }
    if w==900 || shot=="agent-result" {
        model.telegram=true
        model.section=1
        let row=GoalRow(id:"42763bc7-38dc-4c62-974f-bb46708335e7",title:"Список для похода",
            source:"telegram",state:"VERIFIED",result:"Тёплая куртка, фонарь, термос.",version:"2",updated:"")
        model.items=[row]
        model.position=GoalPosition(scope:model.scope,id:row.id)
    }
'''+src[end:]
    if "--iphone" in sys.argv:
        # iPhone 11 Pro Max portrait content area (414 × 896 minus safe areas).
        # Retain the narrow Dynamic Type case. No tablet render in this mode.
        start=src.index('for (w,h,shot) in')
        end=src.index('    let content=NativeHome')
        src=src[:start]+'''for (w,h,shot) in [(414,818,"phone-home"),(414,818,"phone-history"),(414,818,"phone-result"),(320,680,"phone-large-text")] {
    let model=MobileWorkspace()
    model.status="ready"
    model.canSend=true
    model.scope="owner-A"
    model.account="demo"
    model.telegram=true
    let row=GoalRow(id:"42763bc7-38dc-4c62-974f-bb46708335e7",title:"Список для похода",
        source:"telegram",state:"VERIFIED",result:"Тёплая куртка, фонарь, термос.",version:"2",updated:"")
    model.items=[row]
    if w==320 { model.draft="Что взять с собой?" }
    if shot=="phone-history" || shot=="phone-result" { model.section=1 }
    if shot=="phone-result" { model.position=GoalPosition(scope:model.scope,id:row.id) }
'''+src[end:]
        if "--signin" in sys.argv:
            src=src[:start]+'''for (w,h,shot) in [(414,818,"guest-ru"),(414,818,"files-ru"),(320,680,"guest-en"),(414,818,"signed-in")] {
    let model=MobileWorkspace()
    if shot=="files-ru" { model.section=2 }
    if shot=="guest-en" { model.language = .en }
    if shot=="signed-in" { model.status="ready";model.canSend=true;model.scope="fixture" }
'''+src[src.index('    let content=NativeHome'):]
elif "--core-only" in sys.argv:
    # Render only the changed state. Keep untouched storage and page tests separate.
    start=src.index('let sample=GoalRow')
    end=src.index('for weight in [400,550]')
    src=src[:start]+src[end:]
    start=src.index('for (w,h,shot) in')
    end=src.index('    let content=NativeHome')
    src=src[:start]+'''var oldPages = HistoryPages("one")
let deleted = GoalRow(id:"old",title:"Old",source:"telegram",state:"VERIFIED",result:"",version:"1",updated:"")
precondition(oldPages.append([],to:[deleted],next:"two",deleted:["old"]) == [])
precondition(oldPages.append([deleted],to:[],next:"",deleted:[]) == nil)
print("tombstone 2/2")
for (w,h,shot) in [(390,844,"core-390"),(320,740,"core-320"),(900,920,"core-900")] {
    let model=MobileWorkspace()
    model.status="ready"
    model.canSend=false
    model.account="demo"
    if w != 390 { model.draft="Собрать список" }
'''+src[end:]
os.chdir(root)
(out/'main.swift').write_text(src)
cmd=['/usr/bin/nice','-n','16','/usr/bin/xcrun','swiftc','-module-cache-path',str(out/'cache'),str(out/'main.swift'),'-o',str(out/'capture')]
result=subprocess.run(cmd,capture_output=True,timeout=82)
print('compile',result.returncode,os.getloadavg(),flush=True)
if result.returncode:
    print(result.stderr.decode()[-2100:]);sys.exit(1)
if os.getloadavg()[0]>8: print('capture deferred');sys.exit(2)
result=subprocess.run(['/usr/bin/nice','-n','16',str(out/'capture'),str(out)],capture_output=True,timeout=16)
print(result.returncode,result.stdout.decode(),result.stderr.decode()[-480:],os.getloadavg())

if result.returncode: sys.exit(1)
