import Foundation
import Combine

/// Resource guidance edits are serialized by the app-facing Trace contract.
@MainActor
final class ItemMemoryUpdate: ObservableObject, Identifiable {
    let id = UUID()
    let item: ResourceGuidance
    let project: ProjectIndexRow
    let agent: AgentKind
    @Published private(set) var busy = true
    @Published private(set) var status = "Saving memory…"
    @Published private(set) var usage = UsageReport.unavailable
    @Published private(set) var error: String?
    @Published private(set) var saved = false
    private let store: TraceStore

    init(item: ResourceGuidance, project: ProjectIndexRow, store: TraceStore, agent: AgentKind) {
        self.item = item
        self.project = project
        self.agent = agent
        self.store = store
    }

    func run(recommendations: [MemoryEvent.SituationRecommendation]) async {
        do {
            let data = try JSONEncoder().encode(recommendations)
            guard let value = String(data: data, encoding: .utf8) else { throw TraceCLIClient.ClientError.invalidContract }
            let args = ["guidance", "set", "--project", store.projectRoot(for: project),
                        "--item", item.id, "--base-event-id", item.event.event_id,
                        "--recommendations-json", value, "--json"]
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
