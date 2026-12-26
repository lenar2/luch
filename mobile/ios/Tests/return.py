"""Compile the shipping owner/selection, pager and interruption logic without UIKit."""
import os
import subprocess
import tempfile
from pathlib import Path

src = Path(__file__).resolve().parents[1] / "Sources"
model = (src / "MobileWorkspace.swift").read_text()
app = (src / "LUCHApp.swift").read_text()
share = (src.parent / "Share/ShareController.swift").read_text()
body = "import Foundation\n" + model[model.index("struct GoalRow:"):model.index("@MainActor final class MobileWorkspace")]
body += share[share.index("struct IncomingDraft"):share.index("final class ShareController")]
body += """
final class ListProbe {
    var position:GoalPosition?
    var scope = "one"
    var items = [GoalRow]()
    var pages = HistoryPages()
    var query = "Ready"
    var refreshCount = 0
    func refresh() { refreshCount += 1; items = Array(items.prefix(1)) }
}
final class BackProbe {
    let model = ListProbe()
    var returnTo:GoalPosition?
    var signed = true
    var section = 1
    func choose(_ index:Int) { section=index }
    func press() { goBack() }
"""
body += model[model.index("    private func goBack()"):model.index("    private func inspect(")]
body += "}\n"
body += """
final class SpeechProbe {
    var id: String? = "A"
    var latest = ""
    var events = [String]()
    func complete(_ incoming: String, _ state: String, _ value: String) {
        precondition(incoming == id)
        id = nil
        events.append(state == "result" ? value : state)
    }
"""
body += app[app.index("    func interrupt()"):app.index("    func audioInterruption(")]
body += r"""
}
let uuid = "97639151-2975-430d-8fe1-04595454625a"
func row(_ version: String = "1", _ source: String = "telegram", _ result: String = "Ready") -> GoalRow {
    GoalRow(id: uuid, title: "Test", source: source, state: "VERIFIED",
            result: result, version: version, updated: "")
}
let focus = GoalPosition(scope: "one", id: uuid)
precondition(focus.item(in: [row()], owner: "two") == nil)
precondition(focus.item(in: [row()], owner: "one") == row())
precondition(focus.item(in: [], owner: "one") == nil)
for kind in ["refresh", "send", "resolve", "older", "artifact"] {
    var op: [String:Any] = ["kind": kind]
    focus.bind(to: &op)
    if kind == "refresh" {
        precondition(op["focus"] as? String == uuid && op["scope"] as? String == "one")
    } else { precondition(op.count == 1) }
}
for invalid in [GoalPosition(scope: "", id: uuid), GoalPosition(scope: "one", id: "chat:1")] {
    var op: [String:Any] = ["kind": "refresh"]
    invalid.bind(to: &op)
    precondition(op.count == 1)
}
print("PASS owner and refresh")
let note = Data("Список".utf8)
precondition(DraftText.appending(note,to:"") == "Список")
precondition(DraftText.appending(note,to:"Дело") == "Дело\nСписок")
precondition(DraftText.appending(note,to:"Дело\nСписок") == "Дело\nСписок")
precondition(DraftText.appending(Data([0]),to:"") == nil)
precondition(DraftText.appending(Data([0xff]),to:"") == nil)
precondition(DraftText.appending(Data("  ".utf8),to:"") == nil)
precondition(DraftText.appending(Data(String(repeating:"я",count:2048).utf8),to:"") != nil)
precondition(DraftText.appending(Data(String(repeating:"я",count:2048).utf8),to:"a") == nil)
print("PASS local text import, deduplication, UTF-8 and size")
precondition(focus.verifiedText(row(), from: [row()], owner: "one") == "Ready")
precondition(focus.verifiedText(row(), from: [], owner: "one") == nil)
precondition(focus.verifiedText(row(), from: [row("2")], owner: "one") == nil)
precondition(focus.verifiedText(row(), from: [row("1","telegram","Other")], owner: "one") == nil)
precondition(focus.verifiedText(row(), from: [row()], owner: "two") == nil)
precondition(focus.verifiedText(row("1","file"), from: [row("1","file")], owner: "one") == nil)
print("PASS revalidate export")
var pager = HistoryPages("A")
precondition(pager.append([row()], to: [row()], next: "B") == [row()])
precondition(pager.append([row("2")], to: [row()], next: "C") == nil)
precondition(pager.append([], to: [row()], next: "A") == nil)
precondition(pager.append([], to: [row()], next: "C", deleted: [uuid]) == [])
precondition(pager.append([row()], to: [], next: "") == nil)
print("PASS pagination, conflicts and deletion")
var library = HistoryPages("page-1",includesLibrary:true)
let other = GoalRow(id:"recent",title:"First",source:"home",state:"SAVED",result:"",version:"1",updated:"")
let next = library.append([row()],to:[other],next:"page-2")!
let filtered = next.filter { $0.result == "Ready" }
precondition(library.returnAnchor(focus,owner:"one",rows:filtered) == uuid)
precondition(library.cursor == "page-2")
precondition(library.pageCount == 2)
var reloaded = HistoryPages("new-B",includesLibrary:true,consumed:["new-A"])
precondition(reloaded.pageCount == 2)
precondition(reloaded.append([],to:next,next:"new-A") == nil)
precondition(library.returnAnchor(focus,owner:"two",rows:filtered) == nil)
precondition(HistoryPages().returnAnchor(focus,owner:"one",rows:filtered) == nil)
let nav = BackProbe()
nav.model.position=focus
nav.model.items=next
nav.model.pages=library
nav.press()
precondition(nav.returnTo == focus && nav.model.position == nil)
precondition(nav.model.items.filter { $0.result == nav.model.query } == [row()])
precondition(nav.model.pages.cursor == "page-2" && nav.model.refreshCount == 0)
nav.press()
precondition(nav.section == 0)
for mode in ["summary","other-owner","disconnected"] {
    let detail = BackProbe()
    detail.model.items=next
    detail.model.position=focus
    if mode != "summary" { detail.model.pages=library }
    if mode == "other-owner" { detail.model.scope="two" }
    if mode == "disconnected" { detail.signed=false }
    detail.press()
    precondition(detail.returnTo == nil && detail.model.refreshCount == 1)
}
print("PASS Back handler keeps a loaded list, refreshes summary or changed identity")
let pruned = library.append([],to:next,next:"",deleted:[uuid])!
precondition(library.returnAnchor(focus,owner:"one",rows:pruned) == nil)
print("PASS filtered second page, original owner, missing channels and removal")
for phrase in ["", "  ", "собери список"] {
    let probe = SpeechProbe()
    probe.latest = phrase
    probe.interrupt()
    probe.interrupt()
    precondition(probe.events == [phrase.contains("список") ? phrase : "error"])
}
print("PASS interrupted dictation with mocked completion")
for url in ["geo:51.1,13.2", "https://maps.example.test/p/1"] {
    var titleFirst = IncomingDraft(), linkFirst = IncomingDraft()
    let title = "Встреча " + url
    titleFirst.add(title)
    titleFirst.addLink(URL(string:url)!)
    linkFirst.addLink(URL(string:url)!)
    precondition(linkFirst.lines == [url])
    linkFirst.add(title)
    linkFirst.add(title + " ")
    precondition(titleFirst.lines == [title] && linkFirst.lines == [title])
}
var links = IncomingDraft()
for raw in ["file:///tmp/test", "app:open", "https://anonymous@example.test/"] {
    links.addLink(URL(string:raw)!)
}
precondition(links.lines.isEmpty)
print("PASS share title, geo, map links and deduplication in either order")
"""
with tempfile.TemporaryDirectory() as folder:
    main = Path(folder) / "main.swift"
    exe = Path(folder) / "probe"
    main.write_text(body)
    subprocess.run([os.environ.get("SWIFTC", "swiftc"), "-j1", str(main), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
