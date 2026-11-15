import Foundation
import CryptoKit

/// A scoped memory update. The coding agent reconciles prose; the app never parses actions.
@MainActor
final class ItemMemoryUpdate: ObservableObject, Identifiable {
    let id = UUID()
    let item: ItemInstruction
    let project: ProjectIndexRow
    let agent: AgentKind
    @Published private(set) var busy = true
    @Published private(set) var status = "Updating memory…"
    @Published private(set) var usage = UsageReport.unavailable
    @Published private(set) var error: String?
    @Published private(set) var saved = false
    private let store: TraceStore
    private let adapter: AgentAdapter
    private var session: AgentSession?
    private var generation = 0
    private var cancelled = false

    init(item: ItemInstruction, project: ProjectIndexRow, store: TraceStore, agent: AgentKind,
         adapter: AgentAdapter? = nil) {
        self.item = item
        self.project = project
        self.store = store
        self.agent = agent
        self.adapter = adapter ?? AgentRegistry.adapter(for: agent)
    }

    private func writeEditState(active: Bool) throws {
        let directory = URL(fileURLWithPath: store.projectRoot(for: project)).appendingPathComponent(".trace/item-edits")
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let key = SHA256.hash(data: Data(item.id.utf8)).map { String(format: "%02x", $0) }.joined()
        let data: [String: Any] = ["item_id": item.id, "path": item.path, "active": active,
                                 "owner_pid": ProcessInfo.processInfo.processIdentifier,
                                 "base_event_id": item.event.id, "updated_at": ISO8601DateFormatter().string(from: Date())]
        try JSONSerialization.data(withJSONObject: data, options: [.sortedKeys]).write(
            to: directory.appendingPathComponent(key + ".json"), options: .atomic)
    }

    func run(action: String?, memory: String?) async {
        guard !cancelled else { return }
        let token = generation
        let checkpointKey = "item-update:\(project.id):\(item.id)"
        do {
            try writeEditState(active: true)
            let resume = store.database.loadCheckpoints().first {
                $0.projectId == checkpointKey && $0.agent == agent.rawValue
            }?.sessionId
            let connected = try await adapter.open(scope: store.projectRoot(for: project), resumeId: resume, readOnly: false)
            guard generation == token else { try? await connected.cancel(); return }
            session = connected
            let prompt = SkillComposer.compose(SkillComposer.editItemPayload(item: item, project: project,
                                                                           store: store, action: action, memory: memory, requestId: id.uuidString))
            for await event in try await connected.send(prompt) {
                guard generation == token else { return }
                switch event {
                case .usage(let report): usage = report
                case .permission(let id, _): try await connected.reply(requestId: id, decision: "allow")
                case .question:
                    throw NSError(domain: "Trace", code: 1, userInfo: [NSLocalizedDescriptionKey:
                        "The agent needs clarification. Edit the detailed memory to make the instruction clear, then save again."])
                case .error(let text): throw NSError(domain: "Trace", code: 2, userInfo: [NSLocalizedDescriptionKey: text])
                default: break
                }
            }
            guard generation == token else { return }
            let checkpoint = connected.checkpoint(projectId: checkpointKey, scopeHash: item.id)
            try store.database.saveCheckpoint(checkpoint)
            if checkpoint.usage?.available == true { usage = checkpoint.usage! }
            store.refresh(reloadSettings: false)
            guard let updated = store.itemsByProject[project.id]?.first(where: { $0.id == item.id }),
                  !updated.isLegacy, updated.event.id != item.event.id,
                  updated.event.evidence_ids?.contains("item-edit:\(id.uuidString)") == true else {
                throw NSError(domain: "Trace", code: 3, userInfo: [NSLocalizedDescriptionKey:
                    "The agent finished without saving a new instruction. Review the detailed memory and retry."])
            }
            saved = true
            status = "Memory updated"
        } catch {
            if generation == token { self.error = error.localizedDescription; status = "Memory not updated" }
        }
        guard generation == token else { return }
        let active = session
        session = nil
        try? await active?.cancel()
        do { try writeEditState(active: false) } catch { self.error = error.localizedDescription }
        busy = false
    }

    func cancel() async {
        cancelled = true
        generation += 1
        let active = session
        session = nil
        try? await active?.cancel()
        try? writeEditState(active: false)
        busy = false
        status = "Stopped"
        store.refresh(reloadSettings: false)
    }
}
