import Foundation
import Combine

/// Hourly UI timer; run ownership, process launch and persisted scheduling belong to tracectl.
@MainActor
final class BackgroundReview: ObservableObject {
    var isPaused = false
    @Published var lastRunAt: Date?
    @Published var note = "Off"
    private var timer: Timer?
    private weak var store: TraceStore?

    func configure(store: TraceStore, supervisor: SessionSupervisor) {
        self.store = store
        restart()
    }

    func restart() {
        timer?.invalidate()
        timer = nil
        guard let store, store.settings.backgroundReviewEnabled else { note = "Off"; return }
        note = "Armed (while app running)"
        timer = Timer.scheduledTimer(withTimeInterval: 3600, repeats: true) { [weak self] _ in
            Task { @MainActor in await self?.tick() }
        }
    }

    private func tick() async {
        guard let store, store.settings.backgroundReviewEnabled else { return }
        guard !isPaused else { note = "Skipped (memory edit active)"; return }
        guard !store.projects.isEmpty else { note = "No projects"; return }
        do {
            let agent = AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor
            for project in store.projects {
                _ = try TraceCLIClient().startRun(project: store.projectRoot(for: project),
                                                  agent: agent.rawValue, background: true)
            }
            lastRunAt = Date()
            note = "Started background review"
        } catch {
            note = "Review could not start: \(error.localizedDescription)"
        }
    }
}
