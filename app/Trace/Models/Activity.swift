import Foundation

/// Local presentation only. A run receipt, proposed size or plain-text note is never reclaimed space.
struct TraceActivity: Identifiable, Equatable {
    enum Kind: Equatable { case cleaned, restored, cleanupUpdate, reviewed, setup, decision, attention }
    let id: String
    let kind: Kind
    let title: String
    let detail: String
    let projectId: String?
    let at: String?
    let path: String?
    let bytes: Int?
    let journal: JournalEntry?
}

struct ActivitySummary {
    let items: [TraceActivity]
    let movedCount: Int
    let recordedMovedBytes: Int64
    let unknownSizeCount: Int

    static func make(events: [MemoryEvent], journal: [JournalEntry]) -> ActivitySummary {
        let corrected = Set(events.compactMap(\.correction_of))
        var seen = Set<String>()
        let notes = events.filter { seen.insert($0.id).inserted && !corrected.contains($0.id) }
        seen = []
        let entries = journal.filter { seen.insert($0.id).inserted }
        // The app journal wins when a skill mirrors the same native action receipt.
        var operations = Set(entries.map(\.id))
        var movedCount = 0
        var movedBytes: Int64 = 0
        var unknownSizes = 0
        var items: [TraceActivity] = []
        for event in notes {
            var kind: TraceActivity.Kind
            var title: String
            var bytes: Int?
            switch event.event_type {
            case "cleanup_outcome":
                kind = .cleanupUpdate; title = "Cleanup update"
                if let cleanup = event.cleanup,
                   !cleanup.operation_id.isEmpty,
                   event.claim == "observed" || event.claim == "verified" {
                    guard operations.insert(cleanup.operation_id).inserted else { continue }
                    switch cleanup.outcome {
                    case "moved" where cleanup.trash_destination?.isEmpty == false:
                        kind = .cleaned; title = "Moved to Trash"
                        movedCount += 1
                        if event.what?.completeness == "known", let size = event.what?.bytes, size >= 0 {
                            bytes = size
                            movedBytes += Int64(size)
                        } else { unknownSizes += 1 }
                    case "restored": kind = .restored; title = "Restored"
                    case "kept": kind = .decision; title = "Kept"
                    case "skipped", "failed": kind = .attention; title = "Cleanup needs attention"
                    case "nothing_to_clean" where cleanup.scope_complete == true && cleanup.reviewed_paths?.isEmpty == false:
                        kind = .reviewed; title = "Reviewed · nothing to clean"
                    default: break
                    }
                }
            case "setup_change": kind = .setup; title = "Setup changed"
            case "decision": kind = .decision; title = "Storage decision"
            default: continue
            }
            guard let detail = event.why, !detail.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty else { continue }
            items.append(TraceActivity(id: "memory:\(event.id)", kind: kind, title: title,
                                       detail: detail, projectId: event.project?.id, at: event.created?.at,
                                       path: event.what?.location, bytes: bytes, journal: nil))
        }
        let moved = entries.filter { $0.outcome == "moved" }
        for entry in entries {
            let restored = entry.restoredAt != nil
            let kind: TraceActivity.Kind = restored ? .restored : entry.outcome == "moved" ? .cleaned : .attention
            items.append(TraceActivity(
                id: "journal:\(entry.id)", kind: kind,
                title: restored ? "Restored" : entry.outcome == "moved" ? "Moved to Trash" : "Cleanup needs attention",
                detail: URL(fileURLWithPath: entry.path).lastPathComponent,
                projectId: entry.projectId, at: entry.restoredAt ?? entry.at, path: entry.path,
                bytes: entry.outcome == "moved" ? entry.bytes : nil, journal: entry
            ))
        }
        let known = moved.compactMap(\.bytes).filter { $0 >= 0 }
        return ActivitySummary(
            items: items.sorted {
                let left = date($0.at) ?? .distantPast
                let right = date($1.at) ?? .distantPast
                return left == right ? $0.id < $1.id : left > right
            },
            movedCount: moved.count + movedCount,
            recordedMovedBytes: known.reduce(movedBytes) { $0 + Int64($1) },
            unknownSizeCount: moved.count - known.count + unknownSizes
        )
    }

    static func date(_ value: String?) -> Date? {
        guard let value else { return nil }
        let parser = ISO8601DateFormatter()
        parser.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = parser.date(from: value) { return date }
        parser.formatOptions = [.withInternetDateTime]
        return parser.date(from: value)
    }
}
