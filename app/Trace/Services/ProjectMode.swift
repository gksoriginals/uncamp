import Foundation

/// Per-project Discovery vs Full mode. Canonical store: `.trace/preferences.json`.
///
/// Discovery: investigate and populate Item / Actions only — never Trash anything.
/// Full: coding agents may enact after harness ask / exact path+fingerprint; the app does not Trash.
enum ProjectMode: String, Codable, CaseIterable, Identifiable {
    case discovery
    case full

    var id: String { rawValue }

    var title: String {
        switch self {
        case .discovery: return "Discovery"
        case .full: return "Full"
        }
    }

    var allowsCleanup: Bool { self == .full }

    var helpText: String {
        switch self {
        case .discovery:
            return "Investigate and write Item / Actions only. Never Trash."
        case .full:
            return "Coding agents may clean up after you approve in the harness."
        }
    }

    /// Legacy path retained for migrate-on-read markers.
    static let relativePath = ProjectPreferences.legacyModePath

    static func read(projectRoot: String, fileManager: FileManager = .default) -> ProjectMode {
        let raw = ProjectPreferences.load(projectRoot: projectRoot, fileManager: fileManager).mode
        return ProjectMode(rawValue: raw) ?? .discovery
    }

    static func write(_ mode: ProjectMode, projectRoot: String, fileManager: FileManager = .default) throws {
        try ProjectPreferences.update(projectRoot: projectRoot, mode: mode, fileManager: fileManager)
    }
}
