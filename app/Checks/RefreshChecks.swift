import Foundation

/// Acceptance contracts: full catch-up, subsequent edits, opt-out, cancellation and visible errors.
@main
struct RefreshChecks {
    @MainActor
    static func main() async throws {
        let root = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        let fm = FileManager.default
        let memory = root.appendingPathComponent("project/.trace/memory")
        try fm.createDirectory(at: memory, withIntermediateDirectories: true)
        setenv("TRACE_HOME", root.path, 1)
        let revisionMemory = root.appendingPathComponent("revision-memory")
        try fm.createDirectory(at: revisionMemory, withIntermediateDirectories: true)
        try """
        ---
        schema_version: 1
        event_id: old-build-instruction
        event_type: item_instruction
        action: Keep
        status: active
        what.id: build-row
        what.name: Build output
        what.kind: builds
        what.location: /fixture/trace-build
        created.at: 2026-11-21T12:00:00Z
        ---
        Active instruction.
        """.write(to: revisionMemory.appendingPathComponent("old-build-instruction.md"), atomically: true, encoding: .utf8)
        try """
        ---
        schema_version: 1
        event_id: retired-build-instruction
        event_type: item_instruction
        action: Retired
        status: superseded
        what.id: build-row
        what.name: Build output
        what.kind: builds
        what.location: /fixture/trace-build
        created.at: 2026-11-21T12:01:00Z
        correction_of: old-build-instruction
        ---
        Superseded instruction.
        """.write(to: revisionMemory.appendingPathComponent("retired-build-instruction.md"), atomically: true, encoding: .utf8)
        let revisions = MarkdownStore.parseMemoryDir(at: revisionMemory)
        precondition(revisions.contains { $0.event_id == "retired-build-instruction" && $0.status == "superseded" },
                     "Inactive item revisions must stay available to resolve correction links")
        precondition(ItemInstruction.current(events: revisions).isEmpty,
                     "A superseded item instruction must not remain on Home")
        let project = ProjectIndexRow(id: "refresh-project", display_name: "Refresh project",
            roots: [root.appendingPathComponent("project").path], memory_log: memory.path,
            memory_dir: memory.path, opt_out: false, updated_at: nil)
        try MarkdownStore.writeIndex(ProjectIndexFile(schema_version: 1, projects: [project]), at: root.appendingPathComponent("index.md"))
        func write(_ id: String, action: String) throws {
            try """
            ---
            schema_version: 1
            event_id: \(id)
            event_type: item_instruction
            action: \(action)
            what.id: \(id)
            what.kind: Build output
            what.name: Test build
            what.location: /fixture/\(id)
            created.at: 2020-01-01T00:00:00Z
            status: active
            ---
            Needed for current verification.
            """.write(to: memory.appendingPathComponent("\(id).md"), atomically: true, encoding: .utf8)
        }
        try write("before-launch", action: "Reused")
        let store = TraceStore(database: AppDatabase(root: root.appendingPathComponent("database")))
        await store.refreshAutomatically()
        precondition(store.projects.count == 1 && store.itemsByProject[project.id]?.count == 1)
        precondition(!store.isRefreshing && store.loadError == nil)
        try write("backdated-new-file", action: "Kept")
        await store.refreshAutomatically()
        precondition(store.itemsByProject[project.id]?.count == 2, "Backdated records must not be skipped")
        try write("before-launch", action: "Review")
        await store.refreshAutomatically()
        precondition(store.itemsByProject[project.id]?.first { $0.id == "before-launch" }?.action == "Review")
        let cancelled = Task { await store.refreshAutomatically() }
        cancelled.cancel()
        await cancelled.value
        precondition(!store.isRefreshing && store.itemsByProject[project.id]?.count == 2)
        // Chat-unapproved choices must reach the app's decision bell data on refresh.
        let pendingJSON = """
        {"schema_version":1,"id":"pending-chat-consent","project_id":"refresh-project",
         "agent":"codex","session_id":"current","artifact_id":"fixture","action":"move_to_trash",
         "why_doubtful":"User approval is still needed.","bytes":null,"completeness":"unknown",
         "evidence_ids":["proposal"],"would_resolve":"Explicit approval",
         "first_observed":"2026-11-15T00:00:00Z","last_observed":"2026-11-15T00:00:00Z","status":"open"}
        """
        let pending = try JSONDecoder().decode(DecideLaterItem.self, from: Data(pendingJSON.utf8))
        let traceDirectory = memory.deletingLastPathComponent()
        try MarkdownStore.writeDecideLater(items: [pending], baseDirectory: traceDirectory)
        await store.refreshAutomatically()
        precondition(store.decideLater.map(\.id) == ["pending-chat-consent"])
        var resolved = pending
        resolved.status = "resolved"
        try MarkdownStore.writeDecideLater(items: [resolved], baseDirectory: traceDirectory)
        await store.refreshAutomatically()
        precondition(store.decideLater.isEmpty, "Resolved chat choices must leave the bell queue")
        var optedOut = project
        optedOut.opt_out = true
        try MarkdownStore.writeIndex(ProjectIndexFile(schema_version: 1, projects: [optedOut]), at: root.appendingPathComponent("index.md"))
        await store.refreshAutomatically()
        precondition(store.projects.isEmpty && store.itemsByProject.isEmpty)
        try "{broken".write(to: root.appendingPathComponent("index.json"), atomically: true, encoding: .utf8)
        // Markdown index owns precedence, so make it explicitly malformed JSON.
        try "{broken".write(to: root.appendingPathComponent("index.md"), atomically: true, encoding: .utf8)
        await store.refreshAutomatically()
        precondition(store.loadError != nil && !store.isRefreshing)
        print("Refresh checks passed")
    }
}
