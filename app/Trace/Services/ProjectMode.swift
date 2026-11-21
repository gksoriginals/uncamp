import Foundation

/// Per-project Trace mode. Canonical store: `.trace/preferences.json`.
///
/// default: find, decide, record; coding agents may enact after harness consent.
/// record_only: same recording; never Trash (ADR-0059).
enum ProjectMode: String, Codable, CaseIterable, Identifiable {
    case recordOnly = "record_only"
    case standard = "default"

    /// Legacy raw values still accepted on read.
    static func parse(_ raw: String?) -> ProjectMode {
        switch (raw ?? "").lowercased() {
        case "record_only", "discovery":
            return .recordOnly
        case "default", "full":
            return .standard
        default:
            return .standard
        }
    }

    var id: String { rawValue }

    /// Compact toggle label on Home project cards.
    var title: String {
        switch self {
        case .recordOnly: return "Record only"
        case .standard: return "Clean up"
        }
    }

    /// Longer label for confirmations and accessibility.
    var detailTitle: String {
        switch self {
        case .recordOnly: return "Record only"
        case .standard: return "Clean up with consent"
        }
    }

    var allowsCleanup: Bool { self == .standard }

    var helpText: String {
        switch self {
        case .recordOnly:
            return "Find, decide, and record Item / Actions. Never Trash."
        case .standard:
            return "Find, decide, and record. Coding agents may clean up after you approve in the harness (or with an exact path + fingerprint approval)."
        }
    }

    /// Legacy path retained for migrate-on-read markers.
    static let relativePath = ProjectPreferences.legacyModePath

    static func read(projectRoot: String, fileManager: FileManager = .default) -> ProjectMode {
        parse(ProjectPreferences.load(projectRoot: projectRoot, fileManager: fileManager).mode)
    }

    static func write(_ mode: ProjectMode, projectRoot: String, fileManager: FileManager = .default) throws {
        try ProjectPreferences.update(projectRoot: projectRoot, mode: mode, fileManager: fileManager)
    }
}
