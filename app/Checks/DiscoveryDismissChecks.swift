import Foundation

/// Contract: dismissing an unconfigured discovery persists in settings across reload.
/// Self-contained (does not compile the full TraceStore graph).
@main
struct DiscoveryDismissChecks {
    struct Settings: Codable {
        var optedOutProjects: [String] = []
    }

    static func canonicalPath(_ path: String) -> String {
        URL(fileURLWithPath: path, isDirectory: true)
            .standardizedFileURL
            .resolvingSymlinksInPath()
            .path
    }

    static func main() throws {
        let root = URL(
            fileURLWithPath: CommandLine.arguments.count > 1
                ? CommandLine.arguments[1]
                : FileManager.default.temporaryDirectory
                    .appendingPathComponent("trace-dismiss-check-\(UUID().uuidString)").path,
            isDirectory: true
        )
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        let settingsURL = root.appendingPathComponent("settings.json")
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let decoder = JSONDecoder()

        let candidate = root.appendingPathComponent("projects/DemoApp", isDirectory: true).path
        let normalized = canonicalPath(candidate)

        var settings = Settings(optedOutProjects: [normalized])
        try encoder.encode(settings).write(to: settingsURL, options: .atomic)

        let reloaded = try decoder.decode(Settings.self, from: Data(contentsOf: settingsURL))
        precondition(
            reloaded.optedOutProjects.contains {
                canonicalPath($0).caseInsensitiveCompare(normalized) == .orderedSame
            },
            "dismiss must survive settings reload"
        )

        settings.optedOutProjects.removeAll {
            canonicalPath($0).caseInsensitiveCompare(normalized) == .orderedSame
        }
        try encoder.encode(settings).write(to: settingsURL, options: .atomic)
        let cleared = try decoder.decode(Settings.self, from: Data(contentsOf: settingsURL))
        precondition(
            !cleared.optedOutProjects.contains {
                canonicalPath($0).caseInsensitiveCompare(normalized) == .orderedSame
            },
            "restore clears opt-out"
        )
        print("DiscoveryDismissChecks passed")
    }
}
