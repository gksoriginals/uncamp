import Foundation

/// Discovery→Full wake-up flag at `.trace/reconcile-hint.json`.
/// Mode flip allows cleanup under Full rules; it is not Trash consent.
enum ReconcileHint {
    static let relativePath = ".trace/reconcile-hint.json"

    static func request(
        projectRoot: String,
        fromMode: ProjectMode = .discovery,
        toMode: ProjectMode = .full,
        reason: String = "mode-changed",
        fileManager: FileManager = .default
    ) throws {
        let url = URL(fileURLWithPath: projectRoot, isDirectory: true)
            .appendingPathComponent(relativePath)
        try fileManager.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
        let payload: [String: Any] = [
            "schema_version": 1,
            "status": "pending",
            "reason": reason,
            "from_mode": fromMode.rawValue,
            "to_mode": toMode.rawValue,
            "requested_at": ISO8601DateFormatter().string(from: Date()),
            "note": "Mode flip allows Full harness enact; it is not Trash consent. Re-read Item / Actions, recheck identity, ask in the coding harness, enact there — the Trace app does not Trash."
        ]
        let data = try JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted, .sortedKeys])
        try data.write(to: url, options: .atomic)
    }
}
