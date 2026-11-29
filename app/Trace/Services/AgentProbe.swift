import Foundation

/// Agent availability and version facts are reported by the CLI host adapters.
enum AgentProbe {
    static func suggestProjectRoots() async -> [String] {
        guard let response = try? await TraceCLIClient().scanProjects() else { return [] }
        let projects = response.object["projects"] as? [[String: Any]] ?? []
        let discoveries = response.object["discoveries"] as? [[String: Any]] ?? []
        let paths = projects.flatMap { ($0["roots"] as? [String]) ?? [$0["path"] as? String ?? ""] }
            + discoveries.compactMap { $0["path"] as? String }
        var seen = Set<String>()
        return paths.filter { !$0.isEmpty && seen.insert($0).inserted }
    }

    static func probeAll() async -> (cursor: (String?, AgentAuthStatus), codex: (String?, AgentAuthStatus), claude: (String?, AgentAuthStatus)) {
        do {
            let response = try await TraceCLIClient().runJSON(["status", "--json"])
            let hosts = response.object["hosts"] as? [String: [String: Any]] ?? [:]
            func result(_ name: String) -> (String?, AgentAuthStatus) {
                let row = hosts[name] ?? [:]
                return (row["version"] as? String, row["detected"] as? Bool == true ? .ready : .unsupported)
            }
            return (result("cursor"), result("codex"), result("claude"))
        } catch {
            return ((nil, .unknown), (nil, .unknown), (nil, .unknown))
        }
    }
}
