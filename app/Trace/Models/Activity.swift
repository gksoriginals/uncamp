import Foundation

/// One step inside a grouped Actions card (oldest → newest for the stepper).
struct ActivityStep: Identifiable, Equatable {
    let id: String
    let kind: TraceActivity.Kind
    let label: String
    /// Basename or short role under the step chip — never a full path.
    let shortCaption: String
    let detail: String
    let path: String?
    let bytes: Int?
    let journal: JournalEntry?
    let showsCleanupActions: Bool
    let canRestore: Bool
}

/// Grouped Home Actions card. One Run/session becomes one card with ordered steps.
struct ActivityCard: Identifiable, Equatable {
    let id: String
    let title: String
    let summary: String
    let projectId: String?
    let at: String?
    let path: String?
    let bytes: Int?
    let steps: [ActivityStep]
    let kind: TraceActivity.Kind

    var showsCleanupActions: Bool { steps.contains(where: \.showsCleanupActions) }
    var canRestore: Bool { steps.contains(where: \.canRestore) }
    var actionableSteps: [ActivityStep] { steps.filter { $0.showsCleanupActions || $0.canRestore } }
}

/// Local presentation only. A run receipt, proposed size or plain-text note is never reclaimed space.
struct TraceActivity: Identifiable, Equatable {
    enum Kind: Equatable { case cleaned, restored, cleanupUpdate, reviewed, proposal, setup, decision, attention }
    let id: String
    let kind: Kind
    let title: String
    let detail: String
    let projectId: String?
    let at: String?
    let path: String?
    let bytes: Int?
    let journal: JournalEntry?
    let sessionId: String?

    /// Cleanup controls belong on open proposals / attention — not on finished moves.
    var showsCleanupActions: Bool {
        switch kind {
        case .proposal, .attention: return true
        case .cleaned, .restored, .cleanupUpdate, .reviewed, .setup, .decision: return false
        }
    }

    var canRestore: Bool {
        guard let entry = journal else { return false }
        return entry.outcome == "moved" && entry.restoredAt == nil && entry.trashDestination != nil
    }
}

struct ActivitySummary {
    /// Flat timeline (newest first). Kept for metrics and tests.
    let items: [TraceActivity]
    /// Session-grouped cards for Home (newest first).
    let cards: [ActivityCard]
    let movedCount: Int
    let recordedMovedBytes: Int64
    let unknownSizeCount: Int

    /// Resolve a flat item id, card id, or path to the Home card that should expand.
    func cardID(matching focus: String?, path: String? = nil, preferring kind: TraceActivity.Kind? = nil) -> String? {
        if let focus, cards.contains(where: { $0.id == focus }) { return focus }
        if let focus, let card = cards.first(where: { $0.steps.contains(where: { $0.id == focus }) }) {
            return card.id
        }
        if let path {
            let canonical = URL(fileURLWithPath: path).resolvingSymlinksInPath().standardizedFileURL.path
            if let kind,
               let card = cards.first(where: {
                   $0.steps.contains {
                       $0.kind == kind && $0.path.map {
                           URL(fileURLWithPath: $0).resolvingSymlinksInPath().standardizedFileURL.path
                       } == canonical
                   }
               }) {
                return card.id
            }
            if let card = cards.first(where: {
                $0.steps.contains {
                    $0.path.map {
                        URL(fileURLWithPath: $0).resolvingSymlinksInPath().standardizedFileURL.path
                    } == canonical
                }
            }) {
                return card.id
            }
        }
        if let kind, let card = cards.first(where: { $0.steps.contains(where: { $0.kind == kind }) }) {
            return card.id
        }
        return cards.first?.id
    }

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
        func canonicalPath(_ path: String) -> String {
            URL(fileURLWithPath: path).resolvingSymlinksInPath().standardizedFileURL.path
        }
        // Journal moved + already-gone skips, plus memory cleanup_outcome moved — all clear live proposals.
        var dealtPaths = Set(entries.compactMap { entry -> String? in
            if entry.outcome == "moved" { return canonicalPath(entry.path) }
            if entry.outcome == "skipped", entry.reason == "missing" { return canonicalPath(entry.path) }
            return nil
        })
        for event in notes {
            guard event.event_type == "cleanup_outcome",
                  event.cleanup?.outcome == "moved",
                  (event.cleanup?.trash_destination?.isEmpty == false),
                  let location = event.what?.location, location.hasPrefix("/") else { continue }
            dealtPaths.insert(canonicalPath(location))
        }
        // Only proposal/outcome/run notes own a path’s session — never artifacts (they spawned trash-only cards).
        var sessionByPath: [String: String] = [:]
        for event in notes {
            let type = event.event_type ?? ""
            guard type == "cleanup_proposal" || type == "cleanup_outcome" || type == "coverage_receipt"
                    || type == "decision" || type == "setup_change" else { continue }
            guard let location = event.what?.location, location.hasPrefix("/"),
                  let session = event.agent?.session_id?.trimmingCharacters(in: .whitespacesAndNewlines),
                  !session.isEmpty, session != "unknown" else { continue }
            let key = canonicalPath(location)
            if type == "cleanup_proposal" || sessionByPath[key] == nil {
                sessionByPath[key] = session
            }
        }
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
                    case "skipped", "failed": kind = .attention; title = "Needs a closer look"
                    case "nothing_to_clean" where cleanup.scope_complete == true && cleanup.reviewed_paths?.isEmpty == false:
                        kind = .reviewed; title = "Reviewed · nothing to clean"
                    default: break
                    }
                }
            case "setup_change": kind = .setup; title = "Setup updated"
            case "decision": kind = .decision; title = "Kept for now"
            case "cleanup_proposal":
                guard event.claim == "verified",
                      event.proposal?.action == "move_to_trash",
                      let location = event.what?.location, location.hasPrefix("/") else { continue }
                let canonical = canonicalPath(location)
                // Already dealt with — do not keep Move to Trash for this path.
                guard !dealtPaths.contains(canonical) else { continue }
                kind = .proposal
                title = "Suggested cleanup"
                if event.what?.completeness == "known", let size = event.what?.bytes, size >= 0 {
                    bytes = size
                }
            case "coverage_receipt":
                guard let review = event.review else { continue }
                kind = review.status == "completed" ? .reviewed : .attention
                title = review.status == "completed" ? "Review finished" : "Review incomplete"
            default: continue
            }
            let detail = friendlyCopy(
                kind: kind,
                title: title,
                path: event.what?.location,
                why: event.why,
                proposalReason: event.proposal?.reason,
                bytes: bytes
            )
            guard !detail.isEmpty else { continue }
            let path = event.what?.location
            let sessionId: String? = {
                if let path, let session = sessionByPath[canonicalPath(path)] { return session }
                return event.agent?.session_id
            }()
            items.append(TraceActivity(
                id: "memory:\(event.id)", kind: kind, title: title, detail: detail,
                projectId: event.project?.id, at: event.created?.at, path: path,
                bytes: bytes, journal: nil, sessionId: sessionId
            ))
        }
        let moved = entries.filter { $0.outcome == "moved" }
        // Actions shows durable outcomes only — skipped/intent/failed journal noise is not a card.
        for entry in entries where entry.outcome == "moved" || entry.restoredAt != nil {
            let restored = entry.restoredAt != nil
            let kind: TraceActivity.Kind = restored ? .restored : .cleaned
            let name = URL(fileURLWithPath: entry.path).lastPathComponent
            let detail = restored
                ? "Restored \(name) to its original place."
                : "Moved \(name) to Trash\(entry.bytes.map { " (\($0.byteLabel))" } ?? "")."
            let sessionId = sessionByPath[canonicalPath(entry.path)]
            items.append(TraceActivity(
                id: "journal:\(entry.id)", kind: kind,
                title: restored ? "Restored" : "Moved to Trash",
                detail: detail,
                projectId: entry.projectId, at: entry.restoredAt ?? entry.at, path: entry.path,
                bytes: entry.outcome == "moved" ? entry.bytes : nil, journal: entry, sessionId: sessionId
            ))
        }
        let known = moved.compactMap(\.bytes).filter { $0 >= 0 }
        let sorted = items.sorted {
            let left = date($0.at) ?? .distantPast
            let right = date($1.at) ?? .distantPast
            if left != right { return left > right }
            // Prefer journal cleaned over memory cleaned when timestamps match.
            let leftJournal = $0.id.hasPrefix("journal:")
            let rightJournal = $1.id.hasPrefix("journal:")
            if leftJournal != rightJournal { return leftJournal && !rightJournal }
            return $0.id < $1.id
        }
        // One proposal per path; one cleaned per path (no solo duplicate “Moved to Trash” card).
        var proposalPaths = Set<String>()
        var cleanedPaths = Set<String>()
        let deduped = sorted.filter { item in
            guard let path = item.path else { return true }
            let canonical = canonicalPath(path)
            if item.kind == .proposal {
                return proposalPaths.insert(canonical).inserted
            }
            if item.kind == .cleaned {
                return cleanedPaths.insert(canonical).inserted
            }
            return true
        }
        return ActivitySummary(
            items: deduped,
            cards: groupCards(deduped),
            movedCount: moved.count + movedCount,
            recordedMovedBytes: known.reduce(movedBytes) { $0 + Int64($1) },
            unknownSizeCount: moved.count - known.count + unknownSizes
        )
    }

    /// Group by project + agent session so one Run becomes one card; solo otherwise.
    static func groupCards(_ items: [TraceActivity]) -> [ActivityCard] {
        func canonical(_ path: String) -> String {
            URL(fileURLWithPath: path).resolvingSymlinksInPath().standardizedFileURL.path
        }
        var buckets: [String: [TraceActivity]] = [:]
        var order: [String] = []
        for item in items {
            let key: String
            if let session = item.sessionId?.trimmingCharacters(in: .whitespacesAndNewlines),
               !session.isEmpty, session != "unknown",
               let project = item.projectId, !project.isEmpty {
                key = "session:\(project):\(session)"
            } else {
                key = "solo:\(item.id)"
            }
            if buckets[key] == nil { order.append(key) }
            buckets[key, default: []].append(item)
        }
        // Fold orphan “Moved to Trash” solos into a session card that already owns that path.
        var sessionPaths: [String: String] = [:] // canonical path → session bucket key
        for (key, members) in buckets where key.hasPrefix("session:") {
            for member in members {
                guard let path = member.path else { continue }
                let canon = canonical(path)
                if sessionPaths[canon] == nil { sessionPaths[canon] = key }
            }
        }
        for key in order where key.hasPrefix("solo:") {
            guard let members = buckets[key], members.count == 1,
                  let only = members.first, only.kind == .cleaned,
                  let path = only.path,
                  let sessionKey = sessionPaths[canonical(path)],
                  var sessionMembers = buckets[sessionKey] else { continue }
            // Already represented on the session card — drop the solo card.
            if sessionMembers.contains(where: {
                $0.kind == .cleaned && $0.path.map(canonical) == canonical(path)
            }) {
                buckets[key] = nil
                continue
            }
            sessionMembers.append(only)
            buckets[sessionKey] = sessionMembers
            buckets[key] = nil
        }
        // Trash-only session cards (e.g. artifact session hijack) fold into the newest story session
        // for that project, or drop when there is nowhere to attach.
        for key in order where key.hasPrefix("session:") {
            guard let members = buckets[key],
                  !members.isEmpty,
                  members.allSatisfy({ $0.kind == .cleaned || $0.kind == .restored }),
                  let project = members.first?.projectId else { continue }
            let target = order.first { candidate in
                guard candidate.hasPrefix("session:\(project):"), candidate != key,
                      let other = buckets[candidate] else { return false }
                return other.contains { member in
                    member.kind != .cleaned && member.kind != .restored
                }
            }
            if let target, var host = buckets[target] {
                for member in members {
                    let path = member.path.map(canonical)
                    let exists = path.map { p in
                        host.contains { $0.kind == .cleaned && $0.path.map(canonical) == p }
                    } ?? false
                    if !exists { host.append(member) }
                }
                buckets[target] = host
            }
            buckets[key] = nil
        }
        return order.compactMap { key in
            guard let members = buckets[key], !members.isEmpty else { return nil }
            return makeCard(id: key, members: members)
        }
    }

    static func makeCard(id: String, members: [TraceActivity]) -> ActivityCard {
        // Stepper runs oldest → newest; card date uses the newest member.
        let chronological = members.sorted {
            let left = date($0.at) ?? .distantPast
            let right = date($1.at) ?? .distantPast
            return left == right ? $0.id < $1.id : left < right
        }
        let newest = members.first! // members arrive newest-first from the timeline walk
        let steps = chronological.map { item in
            ActivityStep(
                id: item.id, kind: item.kind, label: stepLabel(item.kind),
                shortCaption: stepCaption(path: item.path, kind: item.kind),
                detail: item.detail, path: item.path, bytes: item.bytes,
                journal: item.journal,
                showsCleanupActions: item.showsCleanupActions,
                canRestore: item.canRestore
            )
        }
        let headline = cardTitle(for: members)
        // Trash is a checklist step — don’t let it rewrite the session’s owner paragraph.
        let summaryLead = members.first(where: { $0.kind == .proposal })
            ?? members.first(where: { $0.kind == .attention })
            ?? members.first(where: { ![.cleaned, .restored].contains($0.kind) })
            ?? members.first(where: { $0.kind == .cleaned })
            ?? newest
        let summary = summaryLead.detail
        let bytes = members.compactMap(\.bytes).filter { $0 >= 0 }.max()
        let path = members.first(where: { $0.kind == .proposal })?.path
            ?? members.first(where: { $0.kind == .cleaned || $0.kind == .restored })?.path
            ?? newest.path
        let kind = members.first(where: { $0.kind == .proposal })?.kind
            ?? members.first(where: { $0.kind == .attention })?.kind
            ?? newest.kind
        return ActivityCard(
            id: id, title: headline, summary: summary,
            projectId: newest.projectId, at: newest.at, path: path, bytes: bytes,
            steps: steps, kind: kind
        )
    }

    static func cardTitle(for members: [TraceActivity]) -> String {
        if members.contains(where: { $0.kind == .proposal }) { return "Suggested cleanup" }
        if members.contains(where: { $0.kind == .attention }) { return "Needs a closer look" }
        let hasStory = members.contains { ![.cleaned, .restored].contains($0.kind) }
        if members.contains(where: { $0.kind == .cleaned }) && hasStory {
            return "Cleanup finished"
        }
        if members.contains(where: { $0.kind == .cleaned }) { return "Moved to Trash" }
        if members.contains(where: { $0.kind == .restored }) { return "Restored" }
        if members.contains(where: { $0.kind == .reviewed }) { return "Review finished" }
        if members.contains(where: { $0.kind == .setup }) { return "Setup updated" }
        if members.contains(where: { $0.kind == .decision }) { return "Kept for now" }
        return members.first?.title ?? "Update"
    }

    static func stepLabel(_ kind: TraceActivity.Kind) -> String {
        switch kind {
        case .reviewed: return "Reviewed"
        case .setup: return "Setup"
        case .decision: return "Kept"
        case .proposal: return "Suggested"
        case .cleaned: return "Trashed"
        case .restored: return "Restored"
        case .attention: return "Attention"
        case .cleanupUpdate: return "Update"
        }
    }

    static func stepCaption(path: String?, kind: TraceActivity.Kind) -> String {
        if let path {
            let name = URL(fileURLWithPath: path).lastPathComponent
            if !name.isEmpty { return name }
        }
        switch kind {
        case .setup: return "Setup"
        case .reviewed: return "Project"
        case .decision: return "Kept"
        default: return stepLabel(kind)
        }
    }

    /// Owner-facing paragraph from structured fields; softens raw agent logs.
    static func friendlyCopy(
        kind: TraceActivity.Kind,
        title: String,
        path: String?,
        why: String?,
        proposalReason: String?,
        bytes: Int?
    ) -> String {
        let name = path.map { URL(fileURLWithPath: $0).lastPathComponent }.flatMap { $0.isEmpty ? nil : $0 }
        let size = bytes.map { $0.byteLabel }
        let trimmedWhy = why?.trimmingCharacters(in: .whitespacesAndNewlines)
        let plainWhy = trimmedWhy.flatMap { looksTechnical($0) ? nil : $0 }
        let reason = proposalReason?.trimmingCharacters(in: .whitespacesAndNewlines)

        switch kind {
        case .proposal:
            let target = name.map { "“\($0)”" } ?? "This item"
            let sizeBit = size.map { " (\($0))" } ?? ""
            if let reason, !reason.isEmpty {
                return "Trace suggests moving \(target)\(sizeBit) to Trash. \(sentence(reason))"
            }
            if let plainWhy { return plainWhy }
            return "Trace suggests moving \(target)\(sizeBit) to Trash. You can approve it here or leave it."
        case .cleaned:
            let target = name ?? "an item"
            let sizeBit = size.map { " (\($0))" } ?? ""
            if let plainWhy { return plainWhy }
            return "Moved \(target)\(sizeBit) to Trash."
        case .restored:
            return plainWhy ?? "Restored \(name ?? "an item") to its original place."
        case .reviewed:
            if let plainWhy { return plainWhy }
            return "Trace finished reviewing this project and recorded what it checked."
        case .setup:
            if let plainWhy { return plainWhy }
            return "Updated Trace setup for this project\(name.map { " (\($0))" } ?? "")."
        case .decision:
            let target = name.map { "“\($0)”" } ?? "This storage"
            if let plainWhy { return plainWhy }
            return "\(target) is still in use, so Trace left it alone."
        case .attention:
            return plainWhy ?? "Something needs your attention before Trace can finish cleanup."
        case .cleanupUpdate:
            return plainWhy ?? title
        }
    }

    private static func looksTechnical(_ text: String) -> Bool {
        let markers = ["swiftc", "lsof", "skills/install", ".cursor/hooks", "operation_id",
                       "coverage_receipt", "DerivedDataPath", "`", "pytest", "node_modules/"]
        let lower = text.lowercased()
        if markers.contains(where: { lower.contains($0.lowercased()) }) { return true }
        if text.count > 220 { return true }
        return false
    }

    private static func sentence(_ text: String) -> String {
        let trimmed = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !trimmed.isEmpty else { return "" }
        if trimmed.last == "." || trimmed.last == "!" || trimmed.last == "?" { return trimmed }
        return trimmed + "."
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

private extension Int {
    var byteLabel: String {
        ByteCountFormatter.string(fromByteCount: Int64(self), countStyle: .file)
    }
}
