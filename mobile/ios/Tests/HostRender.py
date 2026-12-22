"""Offscreen macOS SwiftUI check of the app's NativeHome view. Not an iOS simulator."""
from pathlib import Path
import subprocess,os,sys
root=Path(__file__).resolve().parents[1]
out=Path(sys.argv[1]).resolve()
out.mkdir(parents=True,exist_ok=True)
if os.getloadavg()[0]>8: print('busy',os.getloadavg());sys.exit(2)
src=(root/'Sources/MobileWorkspace.swift').read_text()
# Use the actual view and type styles. Inject offline UI state and the two
# UIKit traits missing from the macOS SDK, without starting WebKit or a login.
src=src[:src.index('@MainActor final class MobileWorkspace')]+r'''
enum RoutePolicy {
    enum HomeLanguage:String {
        case ru,en
        func label(_ en:String,_ ru:String)->String { self == .ru ? ru : en }
    }
}
enum ShareInbox { struct Entry:Identifiable { let text:String;let id=UUID() } }
final class MobileWorkspace:ObservableObject {
    var language:RoutePolicy.HomeLanguage = .ru
    @Published var draft = ""
    @Published var query = ""
    @Published var section = 0
    @Published var items:[GoalRow] = []
    @Published var status = "guest"
    @Published var account = ""
    @Published var canSend = false
    @Published var telegram = false
    @Published var working = false
    @Published var chatsAvailable = true
    @Published var filesAvailable = true
    @Published var incoming:ShareInbox.Entry?
    @Published var pending:String?
    @Published var scope = ""
    func refresh() {}
    func edit(_ text:String) { draft=text }
    func send() {}
    func take(_ entry:ShareInbox.Entry,add:Bool) {}
}
enum Layout { case compact,regular }
''' + src[src.index("struct NativeHome: View"):]
src=src.replace(r'@Environment(\.horizontalSizeClass) private var width','let width:Layout')
src=src.replace('Image("luch_wordmark")','Image(nsImage:NSImage(contentsOfFile:"Resources/luch_wordmark.png")!)')
src=src.replace('.scrollDismissesKeyboard(.interactively)','')
src=src.replace('placement:.keyboard','placement:.automatic')
src+='''
import AppKit
let app = NSApplication.shared
app.setActivationPolicy(.prohibited)
Pearl.registerFonts()
for weight in [400,550] {
    let path=URL(fileURLWithPath:"Resources/inter_\\(weight).ttf")
    CTFontManagerRegisterFontsForURL(path as CFURL,.process,nil)
}
for (w,h) in [(390,844),(900,1000),(320,720)] {
    let model=MobileWorkspace()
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
    try! data.write(to:URL(fileURLWithPath:CommandLine.arguments[1]+"/swiftui-host-\\(w).png"))
    print(w,h,data.count)
}
'''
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
