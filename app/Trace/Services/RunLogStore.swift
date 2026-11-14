import Foundation

/// Append-only run logs under Application Support. Never shown in the UI.
enum RunLogStore {
    private static let fm = FileManager.default
    private static let maxMessageBytes = 4_000
    private static let lock = NSLock()

    static var rootURL: URL {
        let base = fm.urls(for: .applicationSupportDirectory, in: .userDomainMask).first!
            .appendingPathComponent("Trace/logs", isDirectory: true)
        try? fm.createDirectory(at: base, withIntermediateDirectories: true)
        return base
    }

    static func logURL(runId: String) -> URL {
        rootURL.appendingPathComponent("run-\(runId).jsonl")
    }

    static func append(runId: String, kind: String, message: String, projectId: String? = nil) {
        guard !runId.isEmpty else { return }
        // Skip bulky assistant dumps; keep a short marker so transcripts stay recoverable without multi-MB files.
        let body: String
        if kind == "assistant" {
            let trimmed = message.trimmingCharacters(in: .whitespacesAndNewlines)
            guard !trimmed.isEmpty else { return }
            body = trimmed.count <= 240 ? trimmed : String(trimmed.prefix(240)) + "…"
        } else {
            body = clip(message)
        }
        var payload: [String: Any] = [
            "at": ISO8601DateFormatter().string(from: Date()),
            "kind": kind,
            "message": body,
        ]
        if let projectId { payload["project_id"] = projectId }
        guard JSONSerialization.isValidJSONObject(payload),
              let data = try? JSONSerialization.data(withJSONObject: payload),
              var line = String(data: data, encoding: .utf8) else { return }
        line.append("\n")
        let url = logURL(runId: runId)
        lock.lock()
        defer { lock.unlock() }
        if !fm.fileExists(atPath: url.path) {
            try? Data(line.utf8).write(to: url, options: .atomic)
            return
        }
        guard let handle = try? FileHandle(forWritingTo: url) else { return }
        defer { try? handle.close() }
        do {
            try handle.seekToEnd()
            try handle.write(contentsOf: Data(line.utf8))
        } catch {
            // Logging must never crash a Run.
        }
    }

    private static func clip(_ message: String) -> String {
        guard message.utf8.count > maxMessageBytes else { return message }
        let end = message.index(message.startIndex, offsetBy: maxMessageBytes, limitedBy: message.endIndex) ?? message.endIndex
        return String(message[..<end]) + "…"
    }
}
