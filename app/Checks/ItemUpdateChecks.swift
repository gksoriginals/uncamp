import Foundation

final class FixtureSession: AgentSession {
    let sessionId: String? = "fixture-session"
    var prompt = ""
    var cancelled = false
    var response: [AgentEvent] = [.completed]
    var write: (() throws -> Void)?
    func send(_ message: String) async throws -> AsyncStream<AgentEvent> {
        prompt = message
        try write?()
        return AsyncStream { stream in response.forEach { stream.yield($0) }; stream.finish() }
    }
    func reply(requestId: String, decision: String) async throws {}
    func interrupt() async throws {}
    func cancel() async throws { cancelled = true }
    func checkpoint(projectId: String, scopeHash: String) -> SessionCheckpoint {
        SessionCheckpoint(projectId: projectId, agent: "codex", protocolVersion: "fixture",
                          sessionId: sessionId, scopeHash: scopeHash, pendingRequestIds: [], usage: .unavailable)
    }
}

struct FixtureAdapter: AgentAdapter {
    let kind = AgentKind.codex
    let session: FixtureSession
    var delay: UInt64 = 0
    func probe() async -> (version: String?, auth: AgentAuthStatus, capabilities: [String]) { (nil, .unknown, []) }
    func open(scope: String, resumeId: String?, readOnly: Bool) async throws -> AgentSession {
        if delay > 0 { try await Task.sleep(nanoseconds: delay) }
        return session
    }
}

@main
struct ItemUpdateChecks {
    @MainActor
    static func main() async throws {
        let usage = CodexSession.usageReport(["tokenUsage": ["total": ["inputTokens": 100, "cachedInputTokens": 80, "outputTokens": 5, "totalTokens": 105]]])
        precondition(usage?.cachedInputTokens == 80 && usage?.resolvedTotal == 105)
        precondition(CodexSession.usageReport([:]) == nil)
        let root = URL(fileURLWithPath: CommandLine.arguments[1])
        let memory = root.appendingPathComponent("project/.trace/memory")
        try FileManager.default.createDirectory(at: memory, withIntermediateDirectories: true)
        setenv("TRACE_HOME", root.path, 1)
        let project = ProjectIndexRow(id: "p", display_name: "Fixture", roots: [root.appendingPathComponent("project").path],
                                     memory_log: memory.path, memory_dir: memory.path, opt_out: false)
        try MarkdownStore.writeIndex(ProjectIndexFile(schema_version: 1, projects: [project]), at: root.appendingPathComponent("index.md"))
        func write(_ revision: String, action: String, correction: String?, evidence: String) throws {
            try """
            ---
            schema_version: 1
            event_id: \(revision)
            event_type: item_instruction
            what.id: build
            what.name: Release build
            what.kind: Build output
            what.location: /fixture/build
            action: \(action)
            status: active
            created.at: 2026-11-15T10:00:00Z
            correction_of: \(correction ?? "null")
            evidence_ids: ["\(evidence)"]
            ---

            Keep while in use. Preserve caveats and shared consumers. User approves verified replacements.
            """.write(to: memory.appendingPathComponent(revision + ".md"), atomically: true, encoding: .utf8)
        }
        try write("one", action: "Keep while in use.", correction: nil, evidence: "initial")
        let store = TraceStore(database: AppDatabase(root: root.appendingPathComponent("database")))
        await store.refreshAutomatically()
        let item = store.itemsByProject["p"]!.first!
        let session = FixtureSession()
        let update = ItemMemoryUpdate(item: item, project: project, store: store, agent: .codex,
                                      adapter: FixtureAdapter(session: session))
        session.write = { try write("two", action: "Replace after verification.", correction: "one", evidence: "item-edit:\(update.id.uuidString)") }
        session.response = [.usage(UsageReport(inputTokens: 10, outputTokens: 5, totalTokens: 15, cost: nil, available: true)), .completed]
        await update.run(action: "Replace after verification.", memory: nil)
        precondition(update.saved && !update.busy && update.error == nil)
        precondition(update.usage.resolvedTotal == 15 && session.cancelled)
        precondition(store.itemsByProject["p"]!.first!.action == "Replace after verification.")
        precondition(session.prompt.contains("Replace after verification.") && session.prompt.contains("full item memory"))
        precondition(store.database.loadCheckpoints().contains { $0.projectId.hasPrefix("item-update:") })
        precondition(FileManager.default.fileExists(atPath: memory.appendingPathComponent("one.md").path))

        let current = store.itemsByProject["p"]!.first!
        let noWriteSession = FixtureSession()
        let noWrite = ItemMemoryUpdate(item: current, project: project, store: store, agent: .codex,
                                       adapter: FixtureAdapter(session: noWriteSession))
        await noWrite.run(action: nil, memory: "Retain the caveats, but keep this build.")
        precondition(!noWrite.saved && noWrite.error != nil && noWriteSession.cancelled)

        let failureSession = FixtureSession()
        failureSession.response = [.error("fixture failure")]
        let failed = ItemMemoryUpdate(item: current, project: project, store: store, agent: .codex,
                                     adapter: FixtureAdapter(session: failureSession))
        await failed.run(action: "New instruction", memory: nil)
        precondition(failed.error == "fixture failure" && !failed.saved && failureSession.cancelled)

        let questionSession = FixtureSession()
        questionSession.response = [.question(requestId: "q", message: "Which consumer?")]
        let question = ItemMemoryUpdate(item: current, project: project, store: store, agent: .codex,
                                       adapter: FixtureAdapter(session: questionSession))
        await question.run(action: "Ambiguous change", memory: nil)
        precondition(question.error?.contains("clarification") == true && !question.saved && questionSession.cancelled)

        let lateSession = FixtureSession()
        let stopped = ItemMemoryUpdate(item: current, project: project, store: store, agent: .codex,
                                      adapter: FixtureAdapter(session: lateSession, delay: 20_000_000))
        let work = Task { await stopped.run(action: "Never apply", memory: nil) }
        await Task.yield()
        await stopped.cancel()
        await work.value
        precondition(!stopped.busy && !stopped.saved && lateSession.prompt.isEmpty)
        let states = try FileManager.default.contentsOfDirectory(at: root.appendingPathComponent("project/.trace/item-edits"), includingPropertiesForKeys: nil)
        for state in states {
            let data = try JSONSerialization.jsonObject(with: Data(contentsOf: state)) as! [String: Any]
            precondition(data["active"] as? Bool == false)
        }
        print("Item update lifecycle checks passed")
    }
}
