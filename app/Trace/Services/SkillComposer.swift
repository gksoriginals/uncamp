import Foundation

/// Mode 2: compose skill id(s) + optional SKILL.md + params + inputs for a harness agent instance.
@MainActor
enum SkillComposer {
    struct Payload {
        var skillIds: [String]
        var params: [String: Any]
        var inputs: [String: Any]
        var task: String
        /// When false, name skills but do not paste full SKILL.md (host tools + installed skills).
        var inlineSkillBodies: Bool = true
    }

    static func skillsRoot() -> URL? {
        if let recorded = try? String(contentsOfFile: NSHomeDirectory() + "/.trace/skills_source.txt", encoding: .utf8)
            .trimmingCharacters(in: .whitespacesAndNewlines),
           FileManager.default.fileExists(atPath: recorded + "/install.sh") {
            return URL(fileURLWithPath: recorded)
        }
        // Any checkout / build layout — never a hardcoded user path.
        let candidates = [
            URL(fileURLWithPath: FileManager.default.currentDirectoryPath).appendingPathComponent("skills"),
            Bundle.main.bundleURL.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
                .appendingPathComponent("skills"),
        ]
        return candidates.first { FileManager.default.fileExists(atPath: $0.appendingPathComponent("install.sh").path) }
    }

    static func skillMarkdown(folder: String) -> String {
        guard let root = skillsRoot() else { return "(skills root missing)" }
        let url = root.appendingPathComponent(folder).appendingPathComponent("SKILL.md")
        return (try? String(contentsOf: url, encoding: .utf8)) ?? "(missing \(folder)/SKILL.md)"
    }

    static func compose(_ payload: Payload) -> String {
        let folders = [
            "hygienic_setup": "hygienic-setup",
            "hygienic-setup": "hygienic-setup",
            "session_end": "session-end-cleanup",
            "session-end-cleanup": "session-end-cleanup",
            "memory_writer": "memory-writer",
            "memory-writer": "memory-writer",
            "trace": "trace",
        ]
        var parts: [String] = [
            "You are running Trace work inside this coding-agent session.",
            "Use your normal tools. Follow the task and inputs. Write only the paths listed in inputs when writing.",
            "Do not permanently delete files. Trash only exact consented paths after harness ask or exact path+fingerprint.",
            "The Trace app does not Execute Trash; enact only from this coding harness.",
            "",
            "## Task\n\(payload.task)",
            "",
            "## Params\n```json\n\(jsonString(payload.params))\n```",
            "",
            "## Inputs\n```json\n\(jsonString(payload.inputs))\n```",
            "",
        ]
        if payload.skillIds.isEmpty {
            parts.append("## Skills\nUse installed Trace Agent Skills if the host already loaded them. Do not paste or invent skill files.")
        } else if payload.inlineSkillBodies {
            for id in payload.skillIds {
                let folder = folders[id] ?? id
                parts.append("## Skill: \(id)\n\(skillMarkdown(folder: folder))\n")
            }
        } else {
            parts.append("## Skills\nPrefer these installed skill ids (do not reinstall): \(payload.skillIds.joined(separator: ", "))")
        }
        return parts.joined(separator: "\n")
    }

    static func editItemPayload(item: ItemInstruction, project: ProjectIndexRow, store: TraceStore,
                                action: String?, memory: String?, requestId: String) -> Payload {
        let root = URL(fileURLWithPath: store.projectRoot(for: project))
        return Payload(skillIds: ["trace", "memory-writer"],
            params: ["project_id": project.id, "item_id": item.id, "item_path": item.path,
                     "base_event_id": item.event.id, "edit_request_id": requestId, "mode": "item_edit"],
            inputs: ["memory_dir": root.appendingPathComponent(".trace/memory").path,
                     "decide_later_path": root.appendingPathComponent(".trace/decide-later.md").path,
                     "decide_later_json_path": root.appendingPathComponent(".trace/decide-later.json").path,
                     "index_path": store.indexURL.path,
                     "edited_action": action ?? NSNull(), "edited_memory": memory ?? NSNull()],
            task: """
            Update the instruction for \(item.name) from the user's edited action or full memory in inputs. \
            Read the full item memory and relevant history, not just the table summary. Reconcile caveats with the user's edit; preserve unrelated scope, evidence and history. \
            Append an item_instruction revision via the installed memory writer's record.py. Use what.id \(item.id), an understandable what.name, what.location \(item.path), a concise plain-language action that fits 2–3 wrapped lines, and why for the full instruction, caveats, consumers and actual authorization. \
            Include the evidence id item-edit:\(requestId) so the app can identify this save. Preserve the v1 envelope and use a fresh event_id. correction_of must point to the latest instruction, or legacy source \(item.event.id) on first migration. If the current revision differs from base_event_id, stop and report the conflict rather than overwrite a concurrent edit. \
            The clear user edit is an explicit instruction going forward under its scope and conditions; do not demand another approval round. This app has no chat UI. If the edit is consequentially ambiguous, preserve safe existing constraints and state the uncertainty in the action/full memory. Ask in the coding harness when a choice is needed; write a thin deferred note only if the user postpones. \
            Resolve obsolete deferred notes only when the user instruction resolves them. Do not call question tools or wait for follow-up input. Finish with a brief confirmation. \
            This operation writes item memory (and optional deferred notes) only. Do not execute cleanup, install software, change project source, write category-level resource_behavior notes or generate insights.md. Read any necessary shared references from the installed Trace skills.
            """, inlineSkillBodies: false)
    }

    static func reviewingPayload(project: ProjectIndexRow, store: TraceStore) -> Payload {
        reviewingPayload(projects: [project], store: store)
    }

    static func reviewingPayload(projects: [ProjectIndexRow], store: TraceStore) -> Payload {
        let roots = projects.flatMap { $0.roots ?? [store.projectRoot(for: $0)] }
        let memoryDirs = projects.map {
            URL(fileURLWithPath: store.projectRoot(for: $0)).appendingPathComponent(".trace/memory").path
        }
        let queues = projects.map {
            URL(fileURLWithPath: store.projectRoot(for: $0)).appendingPathComponent(".trace/decide-later.md").path
        }
        let recentSignals: [[String: Any]] = projects.map { project in
            let root = store.projectRoot(for: project)
            let url = URL(fileURLWithPath: root).appendingPathComponent(".trace/hook-queue.jsonl")
            guard let handle = try? FileHandle(forReadingFrom: url) else { return [:] }
            defer { try? handle.close() }
            let size = (try? handle.seekToEnd()) ?? 0
            try? handle.seek(toOffset: size > 65_536 ? size - 65_536 : 0)
            let tail = (try? handle.readToEnd()) ?? Data()
            let lines = (String(data: tail, encoding: .utf8) ?? "").split(separator: "\n").suffix(12)
            return ["project_id": project.id,
                    "events": lines.compactMap { line -> [String: Any]? in
                        guard let data = line.data(using: .utf8) else { return nil }
                        return try? JSONSerialization.jsonObject(with: data) as? [String: Any]
                    }]
        }
        return Payload(
            skillIds: ["hygienic-setup", "session-end-cleanup", "memory-writer"],
            params: [
                "project_ids": projects.map(\.id),
                "roots": roots,
                "never_touch": store.settings.neverTouch,
                "mode": "proposal",
                "scope": projects.count > 1 ? "all_permitted" : "project",
            ],
            inputs: [
                "index_path": store.indexURL.path,
                "memory_dirs": memoryDirs,
                "decide_later_paths": queues,
                "recent_hook_signals": recentSignals,
            ],
            task: """
            Trace Run (review and proposal mode). Cover every listed project root, never the whole disk. \
            For each project, assess recorded review coverage, current project-work resources, consumers, and changed evidence. Recent hook signals are hints, not coverage receipts; look for missed changes too. \
            Reuse sound project memory and the installed Trace skills named above; choose the relevant checks and research unfamiliar management practice when needed. \
            Required: before you finish this project, append a coverage_receipt memory note via the memory writer into the listed memory_dir. Include review {status: completed|partial|failed, inspected: [...], unreviewed: [...]}. \
            A clean result with nothing to remove is valid and must still get a completed coverage_receipt. A partial inspection must use status partial with unreviewed filled in. \
            For a cleanup candidate supported by current checks, also record a verified cleanup_proposal with absolute path, evidence IDs, and proposal {action: move_to_trash, reason: ...}. An artifact note alone is never an executable proposal. \
            Maintain current item_instruction records with meaningful item names and concise plain-text actions; full caveats and approval scope belong in the memory body. Read existing instructions and use harness judgment. For default-mode projects with pending hooks or reconcile hints, run `full_pass.py` then walk locked Item / Actions in a follow-on session-end path—this Run stays proposal-only. record_only never Trashes. When uncertain, ask in the coding harness; deferred notes only if the user postpones. Do not write resource_behavior summaries or insights.md. The Trace app has no Execute Trash surface. \
            Never claim completion from missing notes, do not repeat installs already recorded, and do not Trash or permanently delete in this proposal run. Keep chat replies short; durable facts belong in memory notes.
            """,
            // Do not paste full SKILL.md bodies into every Run — that burns tokens. Host-installed skills apply.
            inlineSkillBodies: false
        )
    }

    private static func jsonString(_ obj: [String: Any]) -> String {
        guard JSONSerialization.isValidJSONObject(obj),
              let data = try? JSONSerialization.data(withJSONObject: obj, options: [.prettyPrinted, .sortedKeys]),
              let text = String(data: data, encoding: .utf8) else {
            return "{}"
        }
        return text
    }
}
