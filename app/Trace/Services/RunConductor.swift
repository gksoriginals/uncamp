import Foundation

/// Builds action cards from memory + optional Reviewing notes; executes via TrashService.
@MainActor
final class RunConductor: ObservableObject {
    enum Stage: String {
        case reviewing, actions, execute, done
    }

    @Published var stage: Stage = .reviewing
    @Published var milestones: [String] = []
    @Published var cards: [ActionCard] = []
    @Published var results: [TrashService.Result] = []
    @Published var usage: UsageReport = .unavailable
    @Published var selectionId: String = UUID().uuidString

    func startReviewing(store: TraceStore, projects: [ProjectIndexRow], agent: AgentKind, supervisor: SessionSupervisor) async {
        stage = .reviewing
        milestones = ["Loading local memory", "Checking Decide-later", "Preparing proposals"]
        var built: [ActionCard] = []
        for project in projects {
            let events = store.events(for: project.id)
            milestones.append("\(project.displayName): \(events.count) memory events")
            built.append(contentsOf: buildCards(from: events, project: project, agent: agent))
        }
        let projectIds = Set(projects.map(\.id))
        let queue = store.decideLater.filter { projectIds.contains($0.project_id ?? "") }
        milestones.append("\(queue.count) open Decide-later items in scope")
        cards = built
        milestones.append("Built \(cards.count) action cards (conservative defaults unselected for shared/unknown)")

        let root = projects.first.map { store.projectRoot(for: $0) } ?? FileManager.default.homeDirectoryForCurrentUser.path
        let payload = SkillComposer.reviewingPayload(projects: projects, store: store)
        let prompt = SkillComposer.compose(payload)
        supervisor.autoAllowToolPermissions = true
        defer { supervisor.autoAllowToolPermissions = false }
        await supervisor.start(kind: agent, projectRoot: root, resumeId: nil, prompt: prompt)
        usage = .unavailable
        milestones.append("Agent stage: \(supervisor.status)")
        stage = .actions
    }

    func buildLocalOnly(store: TraceStore, project: ProjectIndexRow, agent: AgentKind) {
        buildLocalOnly(store: store, projects: [project], agent: agent)
    }

    func buildLocalOnly(store: TraceStore, projects: [ProjectIndexRow], agent: AgentKind) {
        stage = .reviewing
        milestones = ["Offline reviewing from memory (no agent)", "\(projects.count) project(s) in scope"]
        applyCards(from: projects, store: store, agent: agent, advanceToActions: true)
    }

    /// Build action cards from local memory. Optionally advance to Actions.
    func applyCards(
        from projects: [ProjectIndexRow],
        store: TraceStore,
        agent: AgentKind,
        advanceToActions: Bool
    ) {
        var built: [ActionCard] = []
        for project in projects {
            let events = store.events(for: project.id)
            built.append(contentsOf: buildCards(from: events, project: project, agent: agent))
        }
        cards = built
        milestones.append("Built \(cards.count) action cards")
        if advanceToActions {
            stage = .actions
        }
    }

    func toggle(id: String) {
        guard let idx = cards.firstIndex(where: { $0.id == id }) else { return }
        if cards[idx].safety == .protected { return }
        cards[idx].selected.toggle()
    }

    func execute(store: TraceStore) {
        guard store.loadError == nil else {
            results = [.init(path: "", outcome: .failed, reason: "Local safety state is unreadable", trashURL: nil, fingerprintBefore: nil)]
            stage = .done
            return
        }
        stage = .execute
        let selected = cards.filter(\.selected)
        var moved: [TrashService.Result] = []
        let neverTouch = store.settings.neverTouch
        let now = ISO8601DateFormatter().string(from: Date())

        for card in selected {
            for path in card.paths {
                let expected = card.fingerprints[path] ?? Fingerprint.of(path: path)
                var entry = JournalEntry(
                    id: UUID().uuidString, selectionId: selectionId, path: path,
                    fingerprintAtConfirm: expected, fingerprintBeforeMove: nil,
                    trashDestination: nil, outcome: "intent", reason: nil, at: now,
                    bytes: card.paths.count == 1 ? card.bytes : nil, projectId: card.projectId
                )
                do {
                    try store.database.appendJournal([entry])
                } catch {
                    moved.append(.init(path: path, outcome: .failed,
                                       reason: "Recovery journal unavailable: \(error.localizedDescription)",
                                       trashURL: nil, fingerprintBefore: nil))
                    results = moved
                    stage = .done
                    return
                }
                let projectRoot = store.projects.first(where: { $0.id == card.projectId })
                    .map { store.projectRoot(for: $0) } ?? ""
                let result = TrashService.moveToTrash(
                    path: path,
                    expectedFingerprint: expected,
                    neverTouch: neverTouch,
                    selectedRoot: projectRoot
                )
                moved.append(result)
                entry.fingerprintBeforeMove = result.fingerprintBefore
                entry.trashDestination = result.trashURL?.path
                entry.outcome = result.outcome.rawValue
                entry.reason = result.reason
                do { try store.database.updateJournal(entry) }
                catch {
                    moved.append(.init(path: path, outcome: .failed,
                                       reason: "Moved item may need recovery; journal update failed: \(error.localizedDescription)",
                                       trashURL: result.trashURL, fingerprintBefore: result.fingerprintBefore))
                    results = moved
                    stage = .done
                    return
                }
            }
        }
        store.refresh()
        results = moved
        stage = .done
    }

    private func buildCards(from events: [MemoryEvent], project: ProjectIndexRow, agent: AgentKind) -> [ActionCard] {
        var cards: [ActionCard] = []
        for event in events where event.event_type == "cleanup_proposal" && event.proposal?.action == "move_to_trash" && event.claim == "verified" {
            guard let location = event.what?.location, location.hasPrefix("/") else { continue }
            let root = project.roots?.first ?? ""
            let canonical = URL(fileURLWithPath: location).resolvingSymlinksInPath().standardizedFileURL.path
            let canonicalRoot = URL(fileURLWithPath: root).resolvingSymlinksInPath().standardizedFileURL.path
            guard canonical.hasPrefix(canonicalRoot + "/") else { continue }
            let consumers = event.project?.consumers ?? []
            let shared = consumers.count > 1 || consumers.contains(where: { $0.lowercased().contains("unknown") })
            let protected = TrashService.isNeverDelete(location, neverTouch: [])
                || FileManager.default.fileExists(atPath: location) == false

            let safety: ActionCard.SafetyState
            if protected {
                safety = .protected
            } else if shared {
                safety = .shared
            } else { safety = .needsReview }

            let fp = FileManager.default.fileExists(atPath: location) ? Fingerprint.of(path: location) : "missing"
            cards.append(ActionCard(
                id: event.event_id,
                title: "Review \(event.what?.kind ?? "item")",
                summary: event.proposal?.reason ?? event.why ?? location,
                paths: [location],
                bytes: event.what?.completeness == "known" ? event.what?.bytes : nil,
                safety: safety,
                projectId: project.id,
                agent: agent.rawValue,
                reversible: true,
                selected: false, // conservative: nothing preselected
                fingerprints: [location: fp]
            ))
        }
        return cards
    }
}
