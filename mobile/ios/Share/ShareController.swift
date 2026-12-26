import UIKit
import UniformTypeIdentifiers

// One place can arrive as the title, a text attachment and a URL, in any
// order. Keep the descriptive title and never follow a link to expand it.
struct IncomingDraft {
    private(set) var lines = [String]()
    mutating func add(_ raw:String) {
        let value = raw.trimmingCharacters(in:.whitespacesAndNewlines)
        guard !value.isEmpty, !lines.contains(value) else { return }
        func contains(_ phrase:String, _ link:String) -> Bool {
            guard let scheme = URL(string:link)?.scheme?.lowercased(),
                  ["geo","http","https"].contains(scheme) else { return false }
            return phrase.split(whereSeparator:{ $0.isWhitespace }).contains(Substring(link))
        }
        if lines.contains(where:{ contains($0,value) }) { return }
        lines.removeAll(where:{ contains(value,$0) })
        lines.append(value)
    }
    mutating func addLink(_ link:URL) {
        guard let scheme = link.scheme?.lowercased(),
              link.user == nil, link.password == nil,
              (["https","http"].contains(scheme) && link.host?.isEmpty == false)
                || (scheme == "geo" && link.host == nil && !link.path.isEmpty)
        else { return }
        add(link.absoluteString)
    }
}

final class ShareController:UIViewController {
    private let editor=UITextView()
    private let save=UIButton(type:.system)
    private let heading=UILabel()
    private let owner=ShareInbox.owner
    private var ru:Bool { Locale.preferredLanguages.first?.hasPrefix("ru")==true }
    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor=UIColor(red:243/255,green:247/255,blue:245/255,alpha:1)
        let cancel=UIButton(type:.system)
        cancel.setTitle(ru ? "Отмена":"Cancel",for:.normal)
        cancel.addTarget(self,action:#selector(cancelShare),for:.touchUpInside)
        save.setTitle(ru ? "Сохранить черновик":"Save draft",for:.normal)
        save.addTarget(self,action:#selector(saveDraft),for:.touchUpInside)
        save.isEnabled=false
        heading.text=ru ? "Черновик ЛУЧ":"LUCH draft"
        heading.font = .preferredFont(forTextStyle:.title2)
        heading.numberOfLines=0
        heading.adjustsFontForContentSizeCategory=true
        editor.font = .preferredFont(forTextStyle:.body)
        editor.adjustsFontForContentSizeCategory=true
        editor.accessibilityLabel=heading.text
        editor.layer.cornerRadius=16
        editor.textContainerInset=UIEdgeInsets(top:14,left:12,bottom:14,right:12)
        let stack=UIStackView(arrangedSubviews:[heading,editor,save,cancel])
        stack.axis = .vertical
        stack.spacing=12
        stack.translatesAutoresizingMaskIntoConstraints=false
        stack.tintColor=UIColor(red:20/255,green:60/255,blue:67/255,alpha:1)
        view.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.leadingAnchor.constraint(equalTo:view.safeAreaLayoutGuide.leadingAnchor,constant:20),
            stack.trailingAnchor.constraint(equalTo:view.safeAreaLayoutGuide.trailingAnchor,constant:-20),
            stack.topAnchor.constraint(equalTo:view.safeAreaLayoutGuide.topAnchor,constant:20),
            stack.bottomAnchor.constraint(equalTo:view.keyboardLayoutGuide.topAnchor,constant:-12),
            save.heightAnchor.constraint(greaterThanOrEqualToConstant:44),
            cancel.heightAnchor.constraint(greaterThanOrEqualToConstant:44)])
        let items=extensionContext?.inputItems.compactMap{$0 as? NSExtensionItem} ?? []
        Task { @MainActor in
            var draft=IncomingDraft()
            for item in items {
                if let title=item.attributedContentText?.string { draft.add(title) }
                for provider in item.attachments ?? [] {
                    let type=provider.hasItemConformingToTypeIdentifier(UTType.url.identifier) ? UTType.url : UTType.plainText
                    guard let value=try? await provider.loadItem(forTypeIdentifier:type.identifier,options:nil) else { continue }
                    if let link=value as? URL {
                        draft.addLink(link)
                    } else if let raw=value as? String {
                        if type == .url {
                            if let url=URL(string:raw.trimmingCharacters(in:.whitespacesAndNewlines)) { draft.addLink(url) }
                        } else { draft.add(raw) }
                    } else if type == .url, let data=value as? Data,
                              let url=URL(dataRepresentation:data,relativeTo:nil) {
                        draft.addLink(url)
                    }
                }
            }
            let lines=draft.lines
            editor.text=lines.joined(separator:"\n")
            save.isEnabled = !lines.isEmpty
            if lines.isEmpty { heading.text=ru ? "Не удалось прочитать ссылку или текст":"Could not read the link or text" }
        }
    }
    @objc private func saveDraft() {
        guard save.isEnabled else { return }
        save.isEnabled=false
        do {
            try ShareInbox.save(editor.text.trimmingCharacters(in:.whitespacesAndNewlines),for:owner)
            extensionContext?.completeRequest(returningItems:nil)
        } catch {
            heading.text=ru ? "Не удалось сохранить. Откройте ЛУЧ и проверьте аккаунт.":"Could not save. Open LUCH and check your account."
            save.isEnabled=true
        }
    }
    @objc private func cancelShare() { extensionContext?.cancelRequest(withError:CocoaError(.userCancelled)) }
}
