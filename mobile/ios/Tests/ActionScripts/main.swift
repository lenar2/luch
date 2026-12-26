import Foundation
var scripts = Dictionary(uniqueKeysWithValues: RoutePolicy.CoreAction.allCases.map { ($0.rawValue, RoutePolicy.coreActionScript($0)) })
scripts["media"] = RoutePolicy.companionMediaScript
scripts["artifact"] = RoutePolicy.artifactAction("00112233-4455-6677-8899-aabbccddeeff")!
scripts["browser-section"] = RoutePolicy.homeSectionScript(.browser)
scripts["conversation-section"] = RoutePolicy.homeSectionScript(.assistants, focus: .accountChat)
scripts["saved-files"] = RoutePolicy.homeSectionScript(.assistants, focus: .savedJobs)
scripts["ready"] = RoutePolicy.homeReadyScript
scripts["language"] = RoutePolicy.homeLanguageScript
scripts["signin"] = RoutePolicy.signInOptionsScript
scripts["account"] = RoutePolicy.accountOverviewScript
scripts["browser"] = RoutePolicy.homeSectionScript(.browser)
scripts["ai"] = RoutePolicy.homeSectionScript(.assistants, focus: .accountChat)
scripts["history"] = RoutePolicy.homeSectionScript(.activity)
scripts["home"] = RoutePolicy.homeSectionScript(.overview)
let data = try JSONSerialization.data(withJSONObject: scripts, options: [.sortedKeys])
FileHandle.standardOutput.write(data)
