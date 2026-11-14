import Foundation

/// Mode 2: compose skill id(s) + optional SKILL.md + params + inputs for a harness agent instance.
@MainActor
enum SkillComposer {
    struct Payload {
        var skillIds: [String]
        var params: [String: Any]
        var inputs: [String: Any]
        var task: String
        /// When false, name skills but do not paste full SKILL.md (Ask path — host tools + installed skills).
        var inlineSkillBodies: Bool = true
    }

    static func skillsRoot() -> URL? {
        if let recorded = try? String(contentsOfFile: NSHomeDirectory() + "/.trace/skills_source.txt", encoding: .utf8)
            .trimmingCharacters(in: .whitespacesAndNewlines),
           FileManager.default.fileExists(atPath: recorded + "/install.sh") {
            return URL(fileURLWithPath: recorded)
        }
        let candidates = [
            URL(fileURLWithPath: FileManager.default.currentDirectoryPath).appendingPathComponent("skills"),
            URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent("projects/trace/skills"),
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
            "prepare_home": "prepare-home",
            "prepare-home": "prepare-home",
        ]
        var parts: [String] = [
            "You are running Trace work inside this coding-agent session.",
            "Use your normal tools. Follow the task and inputs. Write only the paths listed in inputs when writing.",
            "Do not permanently delete files. Trash only exact consented paths.",
            "Do not invent Execute targets for the Trace app.",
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

    static func prepareHomePayload(project: ProjectIndexRow, store: TraceStore) -> Payload {
        let root = store.projectRoot(for: project)
        let trace = URL(fileURLWithPath: root).appendingPathComponent(".trace")
        return Payload(
            skillIds: ["prepare-home"],
            params: [
                "project_id": project.id,
                "roots": project.roots ?? [root],
                "never_touch": store.settings.neverTouch,
                "retention_days": 30,
            ],
            inputs: [
                "index_path": store.indexURL.path,
                "memory_dir": trace.appendingPathComponent("memory").path,
                "decide_later_path": trace.appendingPathComponent("decide-later.md").path,
                "insights_path": trace.appendingPathComponent("insights.md").path,
            ],
            task: "Prepare Home insight cards for this project. Update insights.md only."
        )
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
        let insights = projects.map {
            URL(fileURLWithPath: store.projectRoot(for: $0)).appendingPathComponent(".trace/insights.md").path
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
                "insights_paths": insights,
                "recent_hook_signals": recentSignals,
            ],
            task: """
            Trace Run (review and proposal mode). Cover every listed project root, never the whole disk. \
            For each project, assess recorded review coverage, current project-work resources, consumers, and changed evidence. Recent hook signals are hints, not coverage receipts; look for missed changes too. \
            Reuse sound project memory and the installed Trace skills named above; choose the relevant checks and research unfamiliar management practice when needed. \
            Required: before you finish this project, append a coverage_receipt memory note via the memory writer into the listed memory_dir. Include review {status: completed|partial|failed, inspected: [...], unreviewed: [...]}. \
            A clean result with nothing to remove is valid and must still get a completed coverage_receipt. A partial inspection must use status partial with unreviewed filled in. \
            For a cleanup candidate supported by current checks, also record a verified cleanup_proposal with absolute path, evidence IDs, and proposal {action: move_to_trash, reason: ...}. An artifact note alone is never an executable proposal. \
            Record consequential decisions in project memory and Decide-later. Do not invent Execute targets. \
            Never claim completion from missing notes, do not repeat installs already recorded, and do not Trash or permanently delete in this proposal run. Keep chat replies short; durable facts belong in memory notes.
            """,
            // Do not paste full SKILL.md bodies into every Run — that burns tokens. Host-installed skills apply.
            inlineSkillBodies: false
        )
    }

    /// Ask agent: task + params + inputs. No prepare-home / memory-writer paste.
    static func askPayload(
        project: ProjectIndexRow,
        store: TraceStore,
        question: String,
        priorMemoryAnswer: String?,
        itemId: String?
    ) -> Payload {
        let root = store.projectRoot(for: project)
        let trace = URL(fileURLWithPath: root).appendingPathComponent(".trace")
        return Payload(
            skillIds: ["memory-writer"],
            params: [
                "project_id": project.id,
                "roots": project.roots ?? [root],
                "never_touch": store.settings.neverTouch,
                "mode": "ask_readonly",
            ],
            inputs: [
                "question": question,
                "item_id": itemId ?? "",
                "prior_memory_answer": priorMemoryAnswer ?? "",
                "index_path": store.indexURL.path,
                "memory_dir": trace.appendingPathComponent("memory").path,
                "decide_later_path": trace.appendingPathComponent("decide-later.md").path,
                "insights_path": trace.appendingPathComponent("insights.md").path,
            ],
            task: """
            Trace Ask (read-only). Use harness tools to read the memory/decide-later/insights paths. \
            Answer the question. Separate memory facts from new observations. Cite real event ids only. \
            Do not delete, move, Trash, or invent Execute targets. You may propose an action card in prose only.
            """,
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
