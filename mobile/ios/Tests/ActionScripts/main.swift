import Foundation
var scripts = Dictionary(uniqueKeysWithValues: RoutePolicy.CoreAction.allCases.map { ($0.rawValue, RoutePolicy.coreActionScript($0)) })
scripts["media"] = RoutePolicy.companionMediaScript
scripts["artifact"] = RoutePolicy.artifactAction("00112233-4455-6677-8899-aabbccddeeff")!
let data = try JSONSerialization.data(withJSONObject: scripts, options: [.sortedKeys])
FileHandle.standardOutput.write(data)
