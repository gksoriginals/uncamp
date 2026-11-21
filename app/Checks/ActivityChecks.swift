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
        precondition(result.cards.first?.kind == .restored, "Cards must keep newest-first order")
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
        var stopped = note("stopped-process", "cleanup_outcome")
        stopped.action = "Stopped"
        stopped.claim = "verified"
        stopped.what?.id = "dev-server-session-42"
        stopped.what?.kind = "process"
        stopped.what?.name = "Project development server"
        stopped.what?.location = "process://pid/4242/start/2026-11-21T12:00:00Z"
        stopped.what?.bytes = nil
        stopped.cleanup = .init(outcome: "stopped", operation_id: "stop-op-1")
        stopped.why = "Stopped the session-owned development server after checking that the project has no current consumer. Restart it with the project dev task."
        let stoppedResult = ActivitySummary.make(events: [stopped, stopped], journal: [])
        precondition(stoppedResult.items.count == 1 && stoppedResult.items.first?.kind == .stopped,
                     "Verified workload stops appear once as a distinct activity")
        precondition(stoppedResult.items.first?.title == "Stopped" && stoppedResult.movedCount == 0
                     && stoppedResult.recordedMovedBytes == 0,
                     "Stopping a workload is not reclaimed storage")
        precondition(stoppedResult.cards.first?.steps.first?.showsCleanupActions == false,
                     "A recorded stop remains informational in the app")
        let empty = ActivitySummary.make(events: [], journal: [])
        precondition(empty.movedCount == 0 && empty.items.isEmpty && empty.cards.isEmpty)
        var proposal = note("proposal", "cleanup_proposal", bytes: 140_506_951)
        proposal.claim = "verified"
        proposal.proposal = .init(action: "move_to_trash", reason: "Superseded DerivedData")
        let proposed = ActivitySummary.make(events: [proposal], journal: [])
        precondition(proposed.items.first?.kind == .proposal && proposed.items.first?.title == "Suggested cleanup",
                     "Verified cleanup proposals must appear as Actions")
        precondition(proposed.items.first?.showsCleanupActions == false, "App must not offer Trash/Execute on proposals")
        precondition(proposed.cards.first?.showsCleanupActions == false, "Proposal cards are informational only")
        precondition(proposed.cards.first?.title == "Suggested cleanup")
        precondition(proposed.cards.first?.steps.first?.shortCaption == "build",
                     "Step captions use basename, not full paths")
        precondition(proposed.items.first?.detail.contains("Superseded DerivedData") == true,
                     "Proposal copy should use the structured reason in plain language")
        proposal.claim = "observed"
        precondition(ActivitySummary.make(events: [proposal], journal: []).items.isEmpty,
                     "Unverified proposals must not become Actions")
        // Skipped journal rows are noise — Actions keeps durable moved/restored only.
        precondition(!result.items.contains { $0.kind == .attention && $0.journal?.outcome == "skipped" },
                     "Skipped journal attempts must not appear as Actions cards")
        precondition(result.items.filter { $0.kind == .cleaned || $0.kind == .restored }.allSatisfy { !$0.showsCleanupActions },
                     "Finished cleanup cards must not show cleanup action buttons")
        // A moved journal path suppresses a live proposal for the same location.
        proposal.claim = "verified"
        proposal.what?.location = known.path
        let afterMove = ActivitySummary.make(events: [proposal], journal: [known])
        precondition(!afterMove.items.contains { $0.kind == .proposal },
                     "Moved paths must not keep a Proposed cleanup card")

        // Same agent session collapses into one card with ordered steps.
        var coverage = note("cov", "coverage_receipt")
        coverage.agent = .init(harness: "cursor", session_id: "run-1")
        coverage.created = .init(at: "2026-11-14T15:00:00Z")
        coverage.review = .init(status: "completed", inspected: ["/fixture"], unreviewed: [])
        coverage.why = "Checked the project build folders and recorded coverage."
        var keep = note("keep", "decision")
        keep.agent = .init(harness: "cursor", session_id: "run-1")
        keep.created = .init(at: "2026-11-14T15:00:01Z")
        keep.why = "Active compiler cache is still needed for rebuilds."
        var suggest = note("suggest", "cleanup_proposal", bytes: 695_024)
        suggest.claim = "verified"
        suggest.agent = .init(harness: "cursor", session_id: "run-1")
        suggest.created = .init(at: "2026-11-14T15:00:02Z")
        suggest.proposal = .init(action: "move_to_trash", reason: "Finished verification binary")
        suggest.what?.location = "/fixture/activity-checks"
        suggest.what?.completeness = "known"
        let grouped = ActivitySummary.make(events: [coverage, keep, suggest], journal: [])
        precondition(grouped.items.count == 3, "Flat items remain available for metrics")
        precondition(grouped.cards.count == 1, "One session must become one Actions card")
        precondition(grouped.cards.first?.steps.count == 3, "Session card must keep a step per outcome")
        precondition(grouped.cards.first?.steps.map(\.label) == ["Reviewed", "Kept", "Suggested"],
                     "Stepper order is chronological")
        precondition(grouped.cards.first?.title == "Suggested cleanup")
        precondition(grouped.cards.first?.summary.contains("Finished verification binary") == true ||
                     grouped.cards.first?.summary.contains("activity-checks") == true,
                     "Card summary is one primary paragraph, not joined logs")
        precondition(grouped.cardID(matching: "memory:suggest", preferring: .proposal) == grouped.cards.first?.id)

        // After a harness/journal move, that proposal disappears; app never offered Trash buttons.
        let movedSuggest = JournalEntry(
            id: "moved-suggest", selectionId: "s", path: "/fixture/activity-checks",
            fingerprintAtConfirm: "f", outcome: "moved", at: "2026-11-14T15:01:00Z", bytes: 695_024, projectId: "a"
        )
        let afterSuggestMove = ActivitySummary.make(events: [coverage, keep, suggest], journal: [movedSuggest])
        precondition(!afterSuggestMove.items.contains { $0.kind == .proposal },
                     "Moved suggestion path must clear the live proposal")
        precondition(afterSuggestMove.cards.count == 1,
                     "Move receipt updates the session card checklist — not a separate Moved card")
        precondition(afterSuggestMove.cards.allSatisfy { !$0.showsCleanupActions },
                     "App never shows Move to Trash controls")
        precondition(afterSuggestMove.cards.contains { card in
            card.steps.contains { $0.kind == .cleaned && $0.shortCaption == "activity-checks" }
        }, "Journal move must join the session checklist as Trashed")
        precondition(!afterSuggestMove.cards[0].summary.lowercased().hasPrefix("moved "),
                     "Session story stays the review narrative; trash is only a checklist step")

        // Artifact sessions must not hijack a trash into its own Moved card.
        var artifact = note("art", "artifact", bytes: 10)
        artifact.agent = .init(harness: "cursor", session_id: "artifact-session")
        artifact.what?.location = "/fixture/activity-checks"
        artifact.created = .init(at: "2026-11-14T15:00:03Z")
        let hijack = ActivitySummary.make(events: [coverage, keep, suggest, artifact], journal: [movedSuggest])
        precondition(hijack.cards.count == 1, "Artifact session must not create a trash-only Actions card")
        precondition(!hijack.cards.contains { $0.title == "Moved to Trash" && $0.steps.count == 1 },
                     "No standalone Moved to Trash card for a session trash")

        // Memory cleanup_outcome moved also clears a stale live proposal (already dealt with).
        var memoryMoved = note("mem-moved", "cleanup_outcome", bytes: 100)
        memoryMoved.claim = "verified"
        memoryMoved.what?.location = "/fixture/old-cache"
        memoryMoved.cleanup = .init(outcome: "moved", operation_id: "mem-op", trash_destination: "/fixture/Trash/old-cache")
        var staleProposal = note("stale-prop", "cleanup_proposal", bytes: 100)
        staleProposal.claim = "verified"
        staleProposal.what?.location = "/fixture/old-cache"
        staleProposal.proposal = .init(action: "move_to_trash", reason: "Already gone")
        let dealt = ActivitySummary.make(events: [memoryMoved, staleProposal], journal: [])
        precondition(!dealt.items.contains { $0.kind == .proposal },
                     "Memory moved receipt must clear a live proposal for the same path")
        precondition(dealt.cards.allSatisfy { !$0.showsCleanupActions },
                     "App never shows Move to Trash controls")

        // Journal skipped/missing (path already gone) also clears the proposal.
        let missing = JournalEntry(
            id: "missing", selectionId: "s", path: "/fixture/old-cache",
            fingerprintAtConfirm: "f", outcome: "skipped", reason: "missing", at: "2026-11-14T16:00:00Z"
        )
        let gone = ActivitySummary.make(events: [staleProposal], journal: [missing])
        precondition(!gone.items.contains { $0.kind == .proposal },
                     "Missing-path skip must clear the live proposal")

        // Establishing an instruction from a legacy item must not erase a real move receipt.
        memoryMoved.what?.completeness = "known"
        var instruction = memoryMoved
        instruction.event_id = "item-plan"
        instruction.event_type = "item_instruction"
        instruction.action = "Ask before removing future replacements."
        instruction.cleanup = nil
        instruction.correction_of = memoryMoved.id
        let migratedHistory = ActivitySummary.make(events: [memoryMoved, instruction], journal: [])
        precondition(migratedHistory.recordedMovedBytes == 100, "Instruction migration preserves actual outcome totals")

        print("Activity acceptance checks passed")
    }

    static func note(_ id: String, _ type: String, bytes: Int? = nil) -> MemoryEvent {
        MemoryEvent(event_id: id, event_type: type,
                    what: .init(id: id, kind: "build", location: "/fixture/build", bytes: bytes),
                    why: "Recorded outcome", project: .init(id: "a"),
                    created: .init(at: "2026-11-14T11:00:00.000Z"))
    }
}
