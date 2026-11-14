import Foundation

// Standalone acceptance checks: compile with Models.swift + Activity.swift, no app or user data.
@main
struct ActivityChecks {
    static func main() throws {
        let oldJSON = """
        {"id":"old","selectionId":"s","path":"/fixture/build","fingerprintAtConfirm":"f","outcome":"moved","at":"2026-11-14T12:00:00Z"}
        """
        let old = try JSONDecoder().decode(JournalEntry.self, from: Data(oldJSON.utf8))
        precondition(old.bytes == nil && old.restoredAt == nil, "Old journals must still decode")
        let known = JournalEntry(id: "known", selectionId: "s", path: "/fixture/cache", fingerprintAtConfirm: "f",
                                 outcome: "moved", at: "2026-11-14T12:00:00Z", bytes: 100, projectId: "a")
        let skipped = JournalEntry(id: "skipped", selectionId: "s", path: "/fixture/keep", fingerprintAtConfirm: "f",
                                   outcome: "skipped", at: "2026-11-14T12:00:00Z", bytes: 999)
        var restored = known
        restored.id = "restored"
        restored.restoredAt = "2026-11-14T13:00:00Z"
        let notes = [
            note("artifact", "artifact", bytes: 900_000),
            note("receipt", "coverage_receipt", bytes: 900_000),
            note("cleanup", "cleanup_outcome", bytes: 900_000),
            note("setup", "setup_change"),
            note("setup", "setup_change"), // Shared event appears in two project logs.
        ]
        let result = ActivitySummary.make(events: notes, journal: [old, known, known, skipped, restored])
        precondition(result.movedCount == 3, "Skipped items and duplicate records must not inflate totals")
        precondition(result.recordedMovedBytes == 200 && result.unknownSizeCount == 1,
                     "Prose, artifact size and unknown legacy bytes must not become cleanup savings")
        precondition(result.items.filter { $0.kind == .setup }.count == 1, "Shared notes must deduplicate")
        precondition(result.items.first?.kind == .restored, "Activity must sort by actual ISO date")
        precondition(result.items.first?.journal?.restoredAt != nil, "Restored items must not offer another restore")
        precondition(!result.items.contains { $0.id == "memory:artifact" || $0.id == "memory:receipt" },
                     "Internal records must not appear as activity")
        var corrected = note("replacement", "setup_change")
        corrected.correction_of = "setup"
        let correction = ActivitySummary.make(events: notes + [corrected], journal: [])
        precondition(!correction.items.contains { $0.id == "memory:setup" }, "Superseded notes must disappear")
        precondition(correction.items.contains { $0.id == "memory:replacement" })
        var skillMove = note("skill-move", "cleanup_outcome", bytes: 500)
        skillMove.claim = "observed"
        skillMove.what?.completeness = "known"
        skillMove.cleanup = .init(outcome: "moved", operation_id: "skill-op", trash_destination: "/fixture/Trash/build")
        var mirrored = skillMove
        mirrored.event_id = "mirror"
        let skillResult = ActivitySummary.make(events: [skillMove, mirrored], journal: [])
        precondition(skillResult.movedCount == 1 && skillResult.recordedMovedBytes == 500)
        skillMove.cleanup?.operation_id = known.id
        let journalWins = ActivitySummary.make(events: [skillMove], journal: [known])
        precondition(journalWins.movedCount == 1 && journalWins.recordedMovedBytes == 100)
        var reviewed = note("review", "cleanup_outcome")
        reviewed.claim = "verified"
        reviewed.cleanup = .init(outcome: "nothing_to_clean", operation_id: "review", scope_complete: true, reviewed_paths: ["/fixture"])
        let review = ActivitySummary.make(events: [reviewed], journal: [])
        precondition(review.items.first?.kind == .reviewed && review.movedCount == 0)
        reviewed.cleanup?.scope_complete = false
        precondition(ActivitySummary.make(events: [reviewed], journal: []).items.first?.kind == .cleanupUpdate)
        let empty = ActivitySummary.make(events: [], journal: [])
        precondition(empty.movedCount == 0 && empty.items.isEmpty)
        print("Activity acceptance checks passed")
    }

    static func note(_ id: String, _ type: String, bytes: Int? = nil) -> MemoryEvent {
        MemoryEvent(event_id: id, event_type: type,
                    what: .init(id: id, kind: "build", location: "/fixture/build", bytes: bytes),
                    why: "Recorded outcome", project: .init(id: "a"),
                    created: .init(at: "2026-11-14T11:00:00.000Z"))
    }
}
