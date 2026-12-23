import UIKit
import UniformTypeIdentifiers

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
            var lines=[String]()
            for item in items {
                if let title=item.attributedContentText?.string, !title.isEmpty { lines.append(title) }
                for provider in item.attachments ?? [] {
                    let type=provider.hasItemConformingToTypeIdentifier(UTType.url.identifier) ? UTType.url : UTType.plainText
                    guard let value=try? await provider.loadItem(forTypeIdentifier:type.identifier,options:nil) else { continue }
                    // Never expand a map short link or trigger a navigation here.
                    let text:String
                    if let link=value as? URL {
                        guard ((link.scheme=="https" || link.scheme=="http") && link.host != nil && link.user==nil && link.password==nil)
                            || link.scheme=="geo" else { continue }
                        text=link.absoluteString
                    } else { text=(value as? String)?.trimmingCharacters(in:.whitespacesAndNewlines) ?? "" }
                    if !text.isEmpty && !lines.contains(where:{
                        $0==text || $0.split(whereSeparator:{ $0.isWhitespace }).contains(Substring(text))
                    }) { lines.append(text) }
                }
            }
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
