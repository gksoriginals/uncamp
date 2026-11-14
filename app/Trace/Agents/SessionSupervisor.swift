import Foundation

/// Owns live agent work: spawn, stream, deadlines, interrupt, drain, checkpoint.
@MainActor
final class SessionSupervisor: ObservableObject {
    /// Concise line for banners only — never raw tool transcripts.
    @Published var status: String = "idle"
    @Published var statusDetail: String = ""
    @Published var pendingPermission: (requestId: String, message: String)?
    @Published var isBusy = false
    /// When true, tool permission prompts are answered allow for this session without UI.
    /// Agent questions still surface for an explicit answer. Cleared when the run ends.
    var autoAllowToolPermissions = false

    /// File-backed raw events for this run; not observed by SwiftUI.
    private(set) var runId: String = ""
    private var session: AgentSession?
    private var kind: AgentKind = .cursor
    private var projectIdForLog: String?
    /// Bumped on every start/cancel so a superseded `for await` stream stops mutating UI.
    private var runGeneration = 0
    private var lastPublishedDetail = ""

    func probe(_ kind: AgentKind) async -> (version: String?, auth: AgentAuthStatus, capabilities: [String]) {
        await AgentRegistry.adapter(for: kind).probe()
    }

    func beginRunLogging(runId: String) {
        self.runId = runId
    }

    func start(kind: AgentKind, projectRoot: String, resumeId: String?, prompt: String, readOnly: Bool = false) async {
        await replaceSession(clearStatus: true)
        let generation = runGeneration
        self.kind = kind
        projectIdForLog = projectRoot
        isBusy = true
        status = "handshake"
        publishDetail("Opening \(kind.title)…")
        fileLog(kind: "status", "Opening \(kind.title) session")
        defer {
            // Only the active generation may clear busy; a cancel/replace already owns the flag.
            if isCurrent(generation) {
                isBusy = false
            }
        }
        do {
            let adapter = AgentRegistry.adapter(for: kind)
            let opened = try await adapter.open(scope: projectRoot, resumeId: resumeId, readOnly: readOnly)
            guard isCurrent(generation) else {
                await reap(opened)
                return
            }
            self.session = opened
            status = "running"
            publishDetail("Reviewing with \(kind.title)")
            fileLog(kind: "status", "Session \(opened.sessionId ?? "unknown")")
            let stream = try await opened.send(prompt)
            for await event in stream {
                guard isCurrent(generation) else { return }
                handle(event)
            }
            guard isCurrent(generation) else { return }
            if status != "error" && status != "cancelled" && status != "completed" {
                status = "completed"
                publishDetail("Finished")
                fileLog(kind: "status", "Completed")
            }
        } catch {
            guard isCurrent(generation) else { return }
            status = "error"
            publishDetail(Self.conciseError(error.localizedDescription))
            fileLog(kind: "error", error.localizedDescription)
        }
        guard isCurrent(generation) else { return }
        persistCheckpoint(projectId: projectRoot, scopeHash: projectRoot)
        if let opened = session {
            session = nil
            await reap(opened)
        }
    }

    func replyToPermission(allow: Bool) async {
        guard let pending = pendingPermission, let session else { return }
        do {
            try await session.reply(requestId: pending.requestId, decision: allow ? "allow" : "reject")
            publishDetail(allow ? "Allowed once" : "Rejected")
            fileLog(kind: "permission", allow ? "Allowed once" : "Rejected")
        } catch {
            publishDetail(Self.conciseError(error.localizedDescription))
            fileLog(kind: "error", error.localizedDescription)
        }
        pendingPermission = nil
        if isBusy && status == "needs_answer" { status = "running" }
    }

    func cancel() async {
        guard isBusy || session != nil else {
            dismissStatus()
            return
        }
        runGeneration += 1
        status = "cancelling"
        publishDetail("Stopping…")
        do {
            try await session?.cancel()
        } catch {
            fileLog(kind: "error", error.localizedDescription)
        }
        session = nil
        pendingPermission = nil
        autoAllowToolPermissions = false
        isBusy = false
        status = "cancelled"
        publishDetail("Stopped")
        fileLog(kind: "status", "Cancelled")
    }

    var lastMessage: String? {
        let trimmed = statusDetail.trimmingCharacters(in: .whitespacesAndNewlines)
        return trimmed.isEmpty ? nil : trimmed
    }

    var isFailed: Bool { status == "error" }
    var isCancelled: Bool { status == "cancelled" }
    var isCompleted: Bool { status == "completed" }
    var showsHomeBanner: Bool { isBusy || isFailed || isCancelled || isCompleted }

    func dismissStatus() {
        guard !isBusy else { return }
        status = "idle"
        statusDetail = ""
        lastPublishedDetail = ""
        pendingPermission = nil
        autoAllowToolPermissions = false
        session = nil
        runId = ""
    }

    private func autoAllow(requestId: String, generation: Int) async {
        guard isCurrent(generation), let session else { return }
        do {
            try await session.reply(requestId: requestId, decision: "allow")
            fileLog(kind: "permission", "Auto-allowed for this review")
        } catch {
            publishDetail(Self.conciseError(error.localizedDescription))
            fileLog(kind: "error", error.localizedDescription)
        }
    }

    private func handle(_ event: AgentEvent) {
        switch event {
        case .status(let s):
            fileLog(kind: "status", s)
            if let concise = Self.conciseProgress(s) {
                publishDetail(concise)
            }
        case .assistant(let text):
            fileLog(kind: "assistant", text)
        case .tool(let name):
            fileLog(kind: "tool", name)
            publishDetail("Checking \(Self.shortTool(name))…")
        case .permission(let id, let message):
            fileLog(kind: "permission", message)
            if autoAllowToolPermissions {
                pendingPermission = nil
                if status != "error" && status != "cancelled" && status != "completed" {
                    status = "running"
                }
                publishDetail("Using project tools…")
                let generation = runGeneration
                Task { await self.autoAllow(requestId: id, generation: generation) }
            } else {
                let short = Self.concisePermission(message)
                pendingPermission = (id, short)
                status = "needs_answer"
                publishDetail(short)
            }
        case .question(let id, let message):
            let short = Self.concisePermission(message)
            pendingPermission = (id, short)
            status = "needs_answer"
            publishDetail(short)
            fileLog(kind: "question", message)
        case .usage:
            // Usage is not shown in the product UI.
            break
        case .completed:
            status = "completed"
            publishDetail("Finished")
            fileLog(kind: "status", "Completed")
        case .error(let message):
            status = "error"
            publishDetail(Self.conciseError(message))
            fileLog(kind: "error", message)
        }
    }

    private func publishDetail(_ text: String) {
        let clipped = String(text.prefix(160))
        guard clipped != lastPublishedDetail else { return }
        lastPublishedDetail = clipped
        statusDetail = clipped
    }

    private func fileLog(kind: String, _ message: String) {
        let id = runId
        guard !id.isEmpty else { return }
        let project = projectIdForLog
        let kindCopy = kind
        let messageCopy = message
        DispatchQueue.global(qos: .utility).async {
            RunLogStore.append(runId: id, kind: kindCopy, message: messageCopy, projectId: project)
        }
    }

    private func persistCheckpoint(projectId: String, scopeHash: String) {
        guard let session else { return }
        let cp = session.checkpoint(projectId: projectId, scopeHash: scopeHash)
        try? AppDatabase.shared.saveCheckpoint(cp)
    }

    private func isCurrent(_ generation: Int) -> Bool {
        generation == runGeneration
    }

    private func reap(_ session: AgentSession) async {
        do {
            try await session.cancel()
        } catch {
            fileLog(kind: "error", error.localizedDescription)
        }
    }

    private func replaceSession(clearStatus: Bool) async {
        runGeneration += 1
        let previous = session
        session = nil
        pendingPermission = nil
        if clearStatus {
            statusDetail = ""
            lastPublishedDetail = ""
        }
        guard let previous else { return }
        do {
            try await previous.cancel()
        } catch {
            fileLog(kind: "error", error.localizedDescription)
        }
    }

    private static func concisePermission(_ raw: String) -> String {
        let lower = raw.lowercased()
        if lower.contains("git ") { return "Needs permission to inspect git status" }
        if lower.contains("find ") || lower.contains("ls ") { return "Needs permission to list project files" }
        if lower.contains("head ") || lower.contains("cat ") || lower.contains("rg ") || lower.contains("grep ")
            || lower.contains(".trace/memory") {
            return "Needs permission to read project files"
        }
        if lower.contains("python") || lower.contains("record.py") || lower.contains("memory-writer") {
            return "Needs permission to write project memory"
        }
        if lower.contains("write") || lower.contains("edit") {
            return "Needs permission to write project memory"
        }
        if lower.contains("not in allowlist") || lower.contains("`") {
            return "Needs permission for a project shell command"
        }
        if raw.count <= 120 { return raw }
        return String(raw.prefix(100)) + "…"
    }

    private static func conciseProgress(_ raw: String) -> String? {
        let t = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if t.isEmpty { return nil }
        if t.contains("/") && !t.contains(" ") { return nil }
        if t.hasPrefix("{") || t.hasPrefix("[") { return nil }
        if t.count > 120 { return String(t.prefix(100)) + "…" }
        return t
    }

    private static func conciseError(_ raw: String) -> String {
        let t = raw.trimmingCharacters(in: .whitespacesAndNewlines)
        if t.count <= 140 { return t }
        return String(t.prefix(120)) + "…"
    }

    private static func shortTool(_ name: String) -> String {
        let base = name.split(separator: "/").last.map(String.init) ?? name
        return base.isEmpty ? "tools" : base
    }
}
