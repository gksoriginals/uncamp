import Foundation

/// Contract: `.trace/preferences.json` is SoT; kind coalesce; Trace state omitted from Home.
@main
struct ProjectModeChecks {
    static func main() throws {
        let root = FileManager.default.temporaryDirectory
            .appendingPathComponent("trace-mode-check-\(UUID().uuidString)", isDirectory: true)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }

        precondition(ProjectMode.read(projectRoot: root.path) == .standard, "missing file defaults default")
        try ProjectMode.write(.recordOnly, projectRoot: root.path)
        precondition(ProjectMode.read(projectRoot: root.path) == .recordOnly, "write/read record_only")
        try ProjectMode.write(.standard, projectRoot: root.path)
        precondition(ProjectMode.read(projectRoot: root.path) == .standard, "write/read default")
        let prefsURL = root.appendingPathComponent(ProjectPreferences.relativePath)
        precondition(FileManager.default.fileExists(atPath: prefsURL.path), "writes preferences.json")
        let hintURL = root.appendingPathComponent(ReconcileHint.relativePath)
        precondition(FileManager.default.fileExists(atPath: hintURL.path), "record_only→default writes reconcile hint")
        precondition(TraceState.isProtected(root.appendingPathComponent(".trace/preferences.json").path))
        precondition(ProjectMode.parse("discovery") == .recordOnly)
        precondition(ProjectMode.parse("full") == .standard)

        var row = ProjectIndexRow(
            id: "p",
            display_name: "P",
            roots: [root.path],
            memory_log: root.appendingPathComponent(".trace/memory").path,
            mode: nil
        )
        precondition(row.projectMode == .standard)
        row.mode = ProjectMode.read(projectRoot: root.path).rawValue
        precondition(row.projectMode == .standard, "overlay from disk restores default")

        // Index encode/decode must retain mode (regression: CodingKeys omitted it).
        let encoded = try JSONEncoder().encode(row)
        let decoded = try JSONDecoder().decode(ProjectIndexRow.self, from: encoded)
        precondition(decoded.mode == "default", "index JSON must persist mode")

        let kindLoc = CategoryRegistry.kindLocation("skills")
        let events: [MemoryEvent] = [
            makeInstruction(
                id: "kind-skills",
                name: "Skills",
                location: kindLoc,
                kind: "skills",
                action: "Keep host skill installs; replace on Trace update."
            ),
            makeInstruction(
                id: "path-cursor",
                name: "Cursor skills",
                location: "/Users/me/.cursor/skills/hygienic-setup",
                kind: "skills",
                action: "Keep host skill installs; replace on Trace update."
            ),
            makeInstruction(
                id: "path-build",
                name: "DerivedData",
                location: "/tmp/DerivedData/Trace",
                kind: "builds",
                action: "Trash after the run if unused."
            ),
            makeInstruction(
                id: "path-build-2",
                name: "build",
                location: "/tmp/repo/build",
                kind: "builds",
                action: "Trash after the run if unused."
            ),
        ]
        let items = ItemInstruction.current(events: events, projectRoot: root.path)
        precondition(items.contains { $0.isKindScoped && $0.categoryId == "skills" })
        precondition(!items.contains { $0.path.hasPrefix("/Users/me/.cursor") },
                     "matching path omitted under kind policy")
        let builds = items.filter { $0.categoryId == "builds" }
        precondition(builds.count == 1 && builds[0].memberPaths.count == 2,
                     "same-kind same-action coalesces")

        // Suppressions hide kind policy from Home projection.
        try SuppressedItems.suppress(
            ItemInstruction(
                id: "kind-skills",
                name: "Skills",
                action: "Keep host skill installs; replace on Trace update.",
                path: kindLoc,
                event: events[0],
                isLegacy: false,
                categoryId: "skills",
                isKindScoped: true,
                memberPaths: []
            ),
            projectRoot: root.path
        )
        let after = ItemInstruction.current(events: events, projectRoot: root.path)
        precondition(!after.contains { $0.categoryId == "skills" }, "suppressed kind omitted")
        precondition(after.contains { $0.categoryId == "builds" }, "other kinds remain")

        // Trace state paths never become Home rows.
        var stateEvent = makeInstruction(
            id: "mode-persist",
            name: "default|record_only mode persistence",
            location: root.appendingPathComponent(".trace/preferences.json").path,
            kind: "apps",
            action: "Keep"
        )
        stateEvent.event_type = "setup_change"
        let withState = ItemInstruction.current(events: events + [stateEvent], projectRoot: root.path)
        precondition(!withState.contains { $0.name.contains("mode persistence") }, "trace state omitted")

        print("ProjectModeChecks passed")
    }

    private static func makeInstruction(
        id: String, name: String, location: String, kind: String, action: String
    ) -> MemoryEvent {
        var event = MemoryEvent(event_id: id, event_type: "item_instruction")
        event.schema_version = 1
        event.action = action
        event.status = "active"
        event.what = .init(id: id, kind: kind, location: location, bytes: nil, completeness: nil, name: name)
        event.created = .init(at: "2026-11-19T00:00:00Z", source: "check")
        return event
    }
}
