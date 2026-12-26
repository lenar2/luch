import Foundation

// Local drafts only. The extension cannot read the Home cookie or send a goal.
enum ShareInbox {
    struct Entry: Identifiable, Codable {
        let id:UUID
        let text:String
        let owner:String
    }
    static let group = "group.ru.lenarsalimov.luch.mobile"
    static var directory:URL? {
#if BALI_PRODUCT || LUCH_PREVIEW
        return nil
#else
        return FileManager.default.containerURL(forSecurityApplicationGroupIdentifier:group)
#endif
    }
    static var owner:String {
        guard let file=directory?.appendingPathComponent("draft-owner") else { return "guest" }
        return (try? String(contentsOf:file,encoding:.utf8)) ?? "guest"
    }
    static func changeOwner(to value:String) {
        try? directory.map { folder in
            try Data(value.utf8).write(to:folder.appendingPathComponent("draft-owner"),options:[.atomic,.completeFileProtection])
        }
    }
    private static func file(_ id:UUID)->URL? {
        directory?.appendingPathComponent(id.uuidString+".luchdraft")
    }
    static func save(_ text:String, for expected:String) throws {
        let entry=Entry(id:UUID(),text:text,owner:expected)
        guard owner==expected, !text.isEmpty,let url=file(entry.id) else { throw CocoaError(.fileWriteUnknown) }
        try JSONEncoder().encode(entry).write(to:url,options:[.atomic,.completeFileProtection])
    }
    static func next()->Entry? {
        guard let folder=directory,let files=try? FileManager.default.contentsOfDirectory(at:folder,includingPropertiesForKeys:nil) else { return nil }
        for f in files where f.pathExtension=="luchdraft" {
            guard let id=UUID(uuidString:f.deletingPathExtension().lastPathComponent),
                  let data=try? Data(contentsOf:f),let e=try? JSONDecoder().decode(Entry.self,from:data),
                  e.id==id, e.owner==owner else { continue }
            return e
        }
        return nil
    }
    static func consume(_ entry:Entry)->Bool {
        guard let url=file(entry.id),entry.owner==owner else { return false }
        do { try FileManager.default.removeItem(at:url); return true } catch { return false }
    }
}
