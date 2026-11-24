import Foundation
import Combine

/// Item memory edits are serialized by tracectl against the current event ID.
@MainActor
final class ItemMemoryUpdate: ObservableObject, Identifiable {
    let id = UUID()
    let item: ItemInstruction
    let project: ProjectIndexRow
    let agent: AgentKind
    @Published private(set) var busy = true
    @Published private(set) var status = "Saving memory…"
    @Published private(set) var usage = UsageReport.unavailable
    @Published private(set) var error: String?
    @Published private(set) var saved = false
    private let store: TraceStore

    init(item: ItemInstruction, project: ProjectIndexRow, store: TraceStore, agent: AgentKind) {
        self.item = item
        self.project = project
        self.agent = agent
        self.store = store
    }

    func run(action: String?, memory: String?) async {
        do {
            var args = ["memory", "set", "--project", store.projectRoot(for: project),
                        "--item", item.id, "--base-event-id", item.event.event_id, "--json"]
            if let action { args += ["--action", action] }
            if let memory { args += ["--memory", memory] }
            _ = try await store.cliClient.runJSON(args)
            await store.refresh(reloadSettings: false)
            saved = true
            status = "Memory updated"
        } catch {
            self.error = error.localizedDescription
            status = "Memory not updated"
        }
        busy = false
    }

    func cancel() async {
        busy = false
        status = "Stopped"
    }
}
