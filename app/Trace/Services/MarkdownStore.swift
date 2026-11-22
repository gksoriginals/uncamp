import Foundation

/// Minimal frontmatter reader for Home (ADR-0007).
enum MarkdownStore {
    static func loadFrontmatter(_ text: String) -> (meta: [String: String], body: String) {
        guard text.hasPrefix("---") else { return ([:], text) }
        let parts = text.split(separator: "---", maxSplits: 2, omittingEmptySubsequences: false)
        guard parts.count >= 3 else { return ([:], text) }
        var meta: [String: String] = [:]
        for line in parts[1].split(separator: "\n") {
            let s = line.trimmingCharacters(in: .whitespaces)
            guard let idx = s.firstIndex(of: ":") else { continue }
            let key = String(s[..<idx]).trimmingCharacters(in: .whitespaces)
            let value = String(s[s.index(after: idx)...]).trimmingCharacters(in: .whitespaces)
            meta[key] = value
        }
        return (meta, String(parts[2]))
    }

    static func parseIndex(at url: URL) throws -> ProjectIndexFile {
        guard FileManager.default.fileExists(atPath: url.path) else {
            return ProjectIndexFile(schema_version: 1, projects: [])
        }
        let text = try String(contentsOf: url, encoding: .utf8)
        if text.trimmingCharacters(in: .whitespacesAndNewlines).hasPrefix("{") {
            return try JSONDecoder().decode(ProjectIndexFile.self, from: Data(text.utf8))
        }
        let (meta, body) = loadFrontmatter(text)
        if let itemsJSON = meta["projects"], let data = itemsJSON.data(using: .utf8),
           let projects = try? JSONDecoder().decode([ProjectIndexRow].self, from: data) {
            let version = Int(meta["schema_version"] ?? "1") ?? 1
            return ProjectIndexFile(schema_version: version, projects: projects)
        }
        if let start = body.range(of: "["),
           let end = body.range(of: "]", options: .backwards) {
            let json = String(body[start.lowerBound...end.upperBound])
            let projects = try JSONDecoder().decode([ProjectIndexRow].self, from: Data(json.utf8))
            return ProjectIndexFile(schema_version: 1, projects: projects)
        }
        return ProjectIndexFile(schema_version: 1, projects: [])
    }

    static func parseMemoryDir(at url: URL) -> [MemoryEvent] {
        guard FileManager.default.fileExists(atPath: url.path) else { return [] }
        let fm = FileManager.default
        guard let files = try? fm.contentsOfDirectory(at: url, includingPropertiesForKeys: nil) else { return [] }
        var events: [MemoryEvent] = []
        for file in files where file.pathExtension == "md" {
            guard let text = try? String(contentsOf: file, encoding: .utf8) else { continue }
            let (meta, body) = loadFrontmatter(text)
            guard let eventId = meta["event_id"], !eventId.isEmpty else { continue }
            let correction = meta["correction_of"]
            let status = meta["status"] ?? "active"
            let eventType = meta["event_type"]
            // Inactive item revisions still carry the correction link needed to hide their
            // predecessor from Item / Actions. Keep other inactive history out of Home.
            let isItemRevision = eventType == "item_instruction"
                && correction != nil
                && correction != "null"
            guard status == "active" || isItemRevision else { continue }
            events.append(MemoryEvent(
                schema_version: Int(meta["schema_version"] ?? "1"),
                event_id: eventId,
                event_type: eventType,
                action: meta["action"].map { raw in (try? JSONDecoder().decode(String.self, from: Data(raw.utf8))) ?? raw },
                status: status,
                what: .init(
                    id: meta["what.id"],
                    anchor: meta["what.anchor"].flatMap { $0 == "null" ? nil : $0 },
                    kind: meta["what.kind"],
                    location: meta["what.location"],
                    bytes: meta["what.bytes"].flatMap { Int($0) },
                    completeness: meta["what.completeness"],
                    name: meta["what.name"].flatMap { $0 == "null" ? nil : $0 }.map { raw in (try? JSONDecoder().decode(String.self, from: Data(raw.utf8))) ?? raw },
                    runtime_identity: meta["what.runtime_identity"].flatMap { value in
                        try? JSONDecoder().decode(MemoryEvent.RuntimeIdentity.self, from: Data(value.utf8))
                    }
                ),
                why: body.trimmingCharacters(in: .whitespacesAndNewlines),
                claim: meta["claim"],
                agent: .init(harness: meta["agent.harness"], session_id: meta["agent.session_id"]),
                project: .init(id: meta["project.id"], consumers: meta["project.consumers"].flatMap { raw in
                    (try? JSONDecoder().decode([String].self, from: Data(raw.utf8)))
                }),
                created: .init(at: meta["created.at"], source: meta["created.source"]),
                can_go_when: meta["can_go_when"],
                evidence_ids: meta["evidence_ids"].flatMap { try? JSONDecoder().decode([String].self, from: Data($0.utf8)) },
                correction_of: (correction == nil || correction == "null") ? nil : correction,
                attribution: nil,
                cleanup: meta["cleanup"].flatMap { value in
                    try? JSONDecoder().decode(MemoryEvent.CleanupRef.self, from: Data(value.utf8))
                },
                proposal: meta["proposal"].flatMap { value in
                    try? JSONDecoder().decode(MemoryEvent.ProposalRef.self, from: Data(value.utf8))
                },
                review: meta["review"].flatMap { value in
                    try? JSONDecoder().decode(MemoryEvent.ReviewRef.self, from: Data(value.utf8))
                },
                resource_observation: meta["resource_observation"].flatMap { value in
                    try? JSONDecoder().decode(MemoryEvent.ResourceObservation.self, from: Data(value.utf8))
                }
            ))
        }
        return events.sorted { $0.event_id < $1.event_id }
    }

    static func parseDecideLater(at url: URL) -> [DecideLaterItem] {
        guard FileManager.default.fileExists(atPath: url.path) else { return [] }
        guard let text = try? String(contentsOf: url, encoding: .utf8) else { return [] }
        if url.pathExtension == "json" || text.trimmingCharacters(in: .whitespacesAndNewlines).hasPrefix("{") {
            if let file = try? JSONDecoder().decode(DecideLaterFile.self, from: Data(text.utf8)) {
                return file.items
            }
            return (try? JSONDecoder().decode([DecideLaterItem].self, from: Data(text.utf8))) ?? []
        }
        let (meta, _) = loadFrontmatter(text)
        if let itemsJSON = meta["items"], let data = itemsJSON.data(using: .utf8),
           let items = try? JSONDecoder().decode([DecideLaterItem].self, from: data) {
            return items
        }
        return []
    }

    /// Bootstrap / update `~/.trace/index.md` (skills own ongoing updates; Setup seeds on first run).
    static func writeIndex(_ file: ProjectIndexFile, at url: URL) throws {
        let pretty = JSONEncoder()
        pretty.outputFormatting = [.prettyPrinted, .sortedKeys]
        let projectsJSON = String(data: try pretty.encode(file.projects), encoding: .utf8) ?? "[]"
        let compactJSON = String(data: try JSONEncoder().encode(file.projects), encoding: .utf8) ?? "[]"
        let lines = [
            "---",
            "schema_version: \(file.schema_version)",
            "projects: \(compactJSON)",
            "---",
            "",
            "Trace project index. Skills maintain this file. The app reads it; Home does not call a model to open.",
            "",
            "```json",
            projectsJSON,
            "```",
            "",
        ]
        let md = lines.joined(separator: "\n")
        let target = url.pathExtension == "json" ? url.deletingPathExtension().appendingPathExtension("md") : url
        try FileManager.default.createDirectory(at: target.deletingLastPathComponent(), withIntermediateDirectories: true)
        try md.write(to: target, atomically: true, encoding: .utf8)
    }

    /// Write product markdown and the JSON sibling (matches `skills/shared/hook_queue.write_both`).
    static func writeDecideLater(items: [DecideLaterItem], baseDirectory: URL) throws {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        let itemsData = try encoder.encode(items)
        let itemsJSON = String(data: itemsData, encoding: .utf8) ?? "[]"

        var bodyLines = ["# Decide later", ""]
        for item in items {
            bodyLines.append("## \(item.id) (\(item.status ?? "open"))")
            bodyLines.append("- action: \(item.action ?? "")")
            bodyLines.append("- why: \(item.why_doubtful ?? "")")
            bodyLines.append("- would resolve: \(item.would_resolve ?? "")")
            bodyLines.append("")
        }
        var mdLines = [
            "---",
            "schema_version: 1",
            "items: \(itemsJSON)",
            "---",
            "",
        ]
        mdLines.append(contentsOf: bodyLines)
        let md = mdLines.joined(separator: "\n")
        let mdURL = baseDirectory.appendingPathComponent("decide-later.md")
        let jsonURL = baseDirectory.appendingPathComponent("decide-later.json")
        try md.write(to: mdURL, atomically: true, encoding: .utf8)
        let payload = DecideLaterFile(items: items)
        try encoder.encode(payload).write(to: jsonURL, options: .atomic)
    }

    /// Write an individual memory event markdown file into `.trace/memory/`.
    static func writeMemoryEvent(_ event: MemoryEvent, to directory: URL) throws {
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let file = directory.appendingPathComponent("\(event.event_id).md")
        let lines = [
            "---",
            "schema_version: \(event.schema_version ?? 1)",
            "event_id: \(event.event_id)",
            "event_type: \(event.event_type ?? "item_instruction")",
            "status: \(event.status ?? "active")",
            "action: \(event.action ?? "")",
            "what.id: \(event.what?.id ?? "")",
            "what.anchor: \(event.what?.anchor ?? "null")",
            "what.kind: \(event.what?.kind ?? "")",
            "what.name: \(event.what?.name ?? event.event_id)",
            "what.location: \(event.what?.location ?? "")",
            "what.runtime_identity: \(jsonString(event.what?.runtime_identity))",
            "cleanup: \(jsonString(event.cleanup))",
            "why: \(jsonString(event.why))",
            "claim: \(event.claim ?? "")",
            "agent.harness: \(event.agent?.harness ?? "")",
            "agent.session_id: \(event.agent?.session_id ?? "")",
            "project.id: \(event.project?.id ?? "")",
            "created.at: \(event.created?.at ?? "")",
            "created.source: \(event.created?.source ?? "trace-discovery")",
            "can_go_when: \(jsonString(event.can_go_when))",
            "evidence_ids: \(jsonString(event.evidence_ids))",
            "correction_of: \(event.correction_of ?? "null")",
            "---",
            "",
            event.why ?? "",
            ""
        ]
        let md = lines.joined(separator: "\n")
        try md.write(to: file, atomically: true, encoding: .utf8)
    }

    private static func jsonString<T: Encodable>(_ value: T?) -> String {
        guard let value,
              let data = try? JSONEncoder().encode(value),
              let string = String(data: data, encoding: .utf8) else { return "null" }
        return string
    }
}
