import Foundation

/// Per-project Trace mode. Canonical store: `.trace/preferences.json`.
///
/// default: find, research, record; coding agents may enact a clear lifecycle decision.
/// record_only: no disk/tool retirement; eligible session-owned processes still stop.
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
        case .standard: return "Clean up"
        }
    }

    var allowsCleanup: Bool { self == .standard }

    var helpText: String {
        switch self {
        case .recordOnly:
            return "Record resources only. Eligible session-owned processes still stop at session end; disk and tool-managed resources are not retired."
        case .standard:
            return "Coding agents may retire resources when current project evidence or your instruction establishes the exact lifecycle. Files move to Trash after safety and fingerprint checks."
        }
    }

}
