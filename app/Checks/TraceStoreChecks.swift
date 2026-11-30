import Foundation

/// Current app-boundary acceptance checks. A fixture tracectl drives the same JSON
/// contract and app service methods used by Home, without touching user state.
@main
struct TraceStoreChecks {
    @MainActor
    static func main() async throws {
        try ActivityChecks.run()
        precondition(TraceCLIClient.ClientError.unavailable.errorDescription?.contains(
            "Reinstall Trace.app"
        ) == true, "A missing CLI tells users how to complete the required bootstrap install")

        let root = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
        let stalledShell = root.appendingPathComponent("stalled-login-shell")
        try "#!/bin/sh\nexec /bin/sleep 5\n".write(to: stalledShell, atomically: true, encoding: .utf8)
        try FileManager.default.setAttributes([.posixPermissions: 0o755], ofItemAtPath: stalledShell.path)
        let shellLookupStart = Date()
        let stalledPath = AgentPath.loginShellPATH(shell: stalledShell.path, timeout: 0.1)
        precondition(stalledPath == nil && Date().timeIntervalSince(shellLookupStart) < 2,
                     "A stalled login shell cannot block app CLI discovery")

        let projectRoot = root.appendingPathComponent("TraceFixture", isDirectory: true)
        let traceRoot = projectRoot.appendingPathComponent(".trace", isDirectory: true)
        try FileManager.default.createDirectory(at: traceRoot, withIntermediateDirectories: true)

        let statusURL = root.appendingPathComponent("status.json")
        let logURL = URL(fileURLWithPath: ProcessInfo.processInfo.environment["TRACE_TEST_LOG"]!)
        try writeStatus(to: statusURL, projectRoot: projectRoot.path, action: "Keep", pendingDecision: true)

        let cliPath = ProcessInfo.processInfo.environment["TRACECTL_PATH"]!
        let responsivenessStart = Date()
        let delayedCLIRequest = Task {
            try await TraceCLIClient(pathOverride: cliPath).runJSON(["delay"])
        }
        try await Task.sleep(for: .milliseconds(50))
        precondition(Date().timeIntervalSince(responsivenessStart) < 0.35,
                     "A slow tracectl request must not block the main actor")
        let delayedResponse = try await delayedCLIRequest.value
        precondition(delayedResponse.contract == "trace.cli/prefs",
                     "The delayed request still returns its validated CLI contract")

        let home = URL(fileURLWithPath: ProcessInfo.processInfo.environment["HOME"]!, isDirectory: true)
        let installedCLI = home.appendingPathComponent(".local/bin/tracectl")
        try FileManager.default.createDirectory(at: installedCLI.deletingLastPathComponent(), withIntermediateDirectories: true)
        try FileManager.default.copyItem(at: URL(fileURLWithPath: cliPath), to: installedCLI)
        let bundleResources = root.appendingPathComponent("Trace.app/Contents/Resources", isDirectory: true)
        let bundledCLI = bundleResources.appendingPathComponent("TraceInstaller/cli/tracectl")
        try FileManager.default.createDirectory(at: bundledCLI.deletingLastPathComponent(), withIntermediateDirectories: true)
        try FileManager.default.copyItem(at: URL(fileURLWithPath: cliPath), to: bundledCLI)
        let resolvedCLI = TraceCLIClient.executablePath(
            environment: ["HOME": home.path, "PATH": ""],
            bundleResourceURL: bundleResources
        )
        precondition(resolvedCLI == bundledCLI.path,
                     "The app prefers its paired bundled CLI over a stale global installation")
        let store = TraceStore(
            database: AppDatabase(root: root.appendingPathComponent("app-database")),
            cliClient: TraceCLIClient(pathOverride: cliPath)
        )
        await store.refreshAutomatically()
        precondition(!store.isRefreshing && store.loadError == nil, "Initial async status refresh completes cleanly")
        precondition(store.projects.count == 1, "Duplicate project roots must collapse to one card")

        let project = try require(store.projects.first)
        precondition(project.projectMode == .recordOnly, "Project mode comes through the CLI project row")
        precondition(store.decideLater.map(\.id) == ["pending-chat-consent"],
                     "The app imports an open decision from the CLI status contract")
        let initialCalls = try logURL.readToString().split(separator: "\n").map(String.init)
        let statusCallCount = initialCalls.filter { $0 == "status --json" }.count
        let rows = store.items(for: project)
        precondition(rows.count == 1, "Duplicate CLI resource guidance rows must collapse by root and stable id")
        precondition(rows.first?.id == "build-cache" && rows.first?.kind == "custom")
        precondition(rows.first?.recommendations.first?.situation == "After checks finish",
                     "The app receives situation-based recommendations without flattening them to a global action")
        precondition(store.events(for: project.id).count == 1, "Events map to the normalized project root")
        precondition(store.events(for: project.id).first?.what?.id == "36811",
                     "Historical numeric process IDs normalize to strings at the app boundary")
        let afterReadCalls = try logURL.readToString().split(separator: "\n").map(String.init)
        precondition(afterReadCalls.filter { $0 == "status --json" }.count == statusCallCount,
                     "Reading the expanded card projection must not launch another CLI command")

        // The app's edit path sends structured recommendations to the native app contract.
        try writeStatus(to: statusURL, projectRoot: projectRoot.path, action: "Review")
        let update = ItemMemoryUpdate(item: rows[0], project: project, store: store, agent: .codex)
        await update.run(recommendations: rows[0].recommendations)
        precondition(update.saved && !update.busy && update.error == nil,
                     "A successful guidance command completes the app edit state")
        precondition(store.items(for: project).first?.recommendations.first?.situation == "After checks finish",
                     "After editing, the app refreshes the structured guidance projection")
        precondition(store.decideLater.isEmpty, "Resolved decisions disappear from the refreshed CLI projection")
        let callsAfterEdit = try logURL.readToString().split(separator: "\n").map(String.init)
        precondition(callsAfterEdit.contains {
            $0.contains("guidance set --project \(projectRoot.path) --item build-cache")
                && $0.contains("--base-event-id event-build-cache --recommendations-json")
        }, "App edits use the structured guidance contract and current event id")

        // A broken refresh is visible without discarding the last known-good projection.
        let projectsBeforeFailure = store.projects
        let eventsBeforeFailure = store.events(for: project.id)
        try Data("not-json".utf8).write(to: statusURL)
        await store.refreshAutomatically()
        precondition(store.loadError != nil && store.projects == projectsBeforeFailure
                     && store.events(for: project.id) == eventsBeforeFailure && !store.isRefreshing,
                     "Invalid CLI output shows a refresh error while preserving the last good data")

        try writeStatus(to: statusURL, projectRoot: projectRoot.path, action: "Review")
        var malformedStatus = try JSONSerialization.jsonObject(with: Data(contentsOf: statusURL)) as! [String: Any]
        var malformedActivity = malformedStatus["activity"] as! [[String: Any]]
        malformedActivity[0]["resource_id"] = ["unexpected"]
        malformedStatus["activity"] = malformedActivity
        try JSONSerialization.data(withJSONObject: malformedStatus).write(to: statusURL, options: .atomic)
        await store.refreshAutomatically()
        precondition(store.loadError?.contains("activity[0].resource_id") == true
                     && store.projects == projectsBeforeFailure,
                     "Status decode errors identify the invalid field and preserve the last good data")
        print("TraceStore and Activity acceptance checks passed")
    }

    private static func writeStatus(to url: URL, projectRoot: String, action: String,
                                    pendingDecision: Bool = false) throws {
        let project = [
            "id": "trace-01234567", "display_name": "Trace", "roots": [projectRoot],
            "memory_log": "\(projectRoot)/.trace/memory", "memory_dir": "\(projectRoot)/.trace/memory",
            "opt_out": false, "mode": "record_only",
        ] as [String: Any]
        var duplicate = project
        duplicate["id"] = "trace-duplicate"

        let recommendations: [[String: Any]] = [[
            "situation": "After checks finish", "recommendation": action,
            "scope": "The exact fixture output.", "conditions": ["Checks have finished."],
            "rechecks": ["Confirm the current identity."], "evidence": "The check runner creates it.",
            "sources": ["scripts/check.py"],
        ]]
        let event: [String: Any] = [
            "schema_version": 2, "event_id": "event-build-cache", "event_type": "item_instruction",
            "recommendations": recommendations,
            "what": ["id": "build-cache", "name": "Build cache", "kind": "custom", "location": "/fixture/build-cache"],
        ]
        let row: [String: Any] = [
            "id": "build-cache", "name": "Build cache", "location": "/fixture/build-cache",
            "kind": "custom", "recommendations": recommendations,
            "event": event, "project": projectRoot,
        ]
        let status: [String: Any] = [
            "contract": "trace.cli/status", "contract_version": "1.4",
            "projects": [project, duplicate], "items": [row, row],
            "decide_later": pendingDecision ? [["id": "pending-chat-consent", "status": "open"]] : [],
            "activity": [[
                "event_id": "event-build-cache", "event_type": "item_instruction",
                "at": "2026-11-24T00:00:00Z", "path": "/fixture/build-cache", "project": projectRoot,
                "resource_id": 36811, "resource_kind": "custom",
            ]],
            "totals": ["back_to_baseline": 0, "sessions": 0, "processes_stopped": 0,
                       "disk_reclaimed": 0, "avg_trace_tokens": 0.0],
        ]
        let data = try JSONSerialization.data(withJSONObject: status, options: [.sortedKeys])
        try data.write(to: url, options: .atomic)
    }
}

private extension URL {
    func readToString() throws -> String {
        try String(contentsOf: self, encoding: .utf8)
    }
}

private func require<T>(_ value: T?, file: StaticString = #filePath, line: UInt = #line) throws -> T {
    guard let value else { throw NSError(domain: "TraceStoreChecks", code: 1,
                                         userInfo: [NSLocalizedDescriptionKey: "Expected a value at \(file):\(line)"]) }
    return value
}
