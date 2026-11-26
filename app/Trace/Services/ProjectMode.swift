import Foundation

/// Per-project Trace mode. Canonical store: `.trace/preferences.json`.
///
/// default: find, research, record; enact only after explicit user approval for the exact removal.
/// record_only: preview explicitly user-directed pre-existing changes without enactment; eligible session-owned processes still stop.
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
            return "Review and record resources. For an explicitly requested, evidence-backed pre-existing change, report “Would retire” with the evidence and reason; do not enact it. Eligible session-owned processes still stop at session end."
        case .standard:
            return "Research informs cleanup decisions; it does not authorize removal. Coding agents must get your explicit yes for the exact change, then recheck identity and safety. Files move to Trash."
        }
    }

}
