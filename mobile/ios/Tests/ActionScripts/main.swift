import Foundation
let scripts = Dictionary(uniqueKeysWithValues: RoutePolicy.CoreAction.allCases.map { ($0.rawValue, RoutePolicy.coreActionScript($0)) })
let data = try JSONSerialization.data(withJSONObject: scripts, options: [.sortedKeys])
FileHandle.standardOutput.write(data)
