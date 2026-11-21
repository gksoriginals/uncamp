import Foundation

/// Builds read-only proposal cards from memory + optional Reviewing notes.
/// The app does not Trash or Execute (ADR-0058); the coding harness owns consent and enact.
@MainActor
final class RunConductor: ObservableObject {
    enum Stage: String {
        case reviewing, actions, done
    }

    @Published var stage: Stage = .reviewing
    @Published var milestones: [String] = []
    @Published var cards: [ActionCard] = []
    @Published var usage: UsageReport = .unavailable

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
        milestones.append("Built \(cards.count) proposal cards (informational — enact in the coding harness)")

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

    /// Build informational proposal cards from local memory.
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
        milestones.append("Built \(cards.count) proposal cards")
        if advanceToActions {
            stage = .actions
        }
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
                title: "Suggested cleanup",
                summary: event.proposal?.reason ?? event.why ?? location,
                paths: [location],
                bytes: event.what?.completeness == "known" ? event.what?.bytes : nil,
                safety: safety,
                projectId: project.id,
                agent: agent.rawValue,
                selected: false,
                fingerprints: [location: fp]
            ))
        }
        return cards
    }
}
