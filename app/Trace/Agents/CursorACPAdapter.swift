import Foundation

final class CursorACPAdapter: AgentAdapter {
    let kind: AgentKind = .cursor

    func probe() async -> (version: String?, auth: AgentAuthStatus, capabilities: [String]) {
        let binary = Self.binaryName()
        guard binary != nil else {
            return (nil, .unsupported, [])
        }
        return (nil, .unknown, ["stream", "multi-turn", "permission", "interrupt", "resume", "terminal"])
    }

    func open(scope: String, resumeId: String?, readOnly: Bool) async throws -> AgentSession {
        guard let binary = Self.binaryName() else { throw AdapterError.binaryMissing("agent") }
        let cwd = URL(fileURLWithPath: scope, isDirectory: true)
        let rpc = try JSONRPCProcess(command: [binary, "acp"], cwd: cwd, jsonrpcHeader: true)
        let session = CursorSession(rpc: rpc, cwd: cwd, readOnly: readOnly)
        try await session.handshake(resumeId: resumeId)
        return session
    }

    static func binaryName() -> String? {
        for name in ["agent", "cursor-agent"] {
            if AgentPath.isAvailable(name) { return name }
        }
        return nil
    }
}

final class CursorSession: AgentSession {
    private let rpc: JSONRPCProcess
    private let cwd: URL
    private let readOnly: Bool
    private(set) var sessionId: String?
    private var eventContinuation: AsyncStream<AgentEvent>.Continuation?
    private var lastUsage = UsageReport.unavailable
    private var extensionRequests: [String: (method: String, params: [String: Any])] = [:]

    init(rpc: JSONRPCProcess, cwd: URL, readOnly: Bool) {
        self.rpc = rpc
        self.cwd = cwd
        self.readOnly = readOnly
        rpc.setNotificationHandler { [weak self] method, params in
            self?.handleNotification(method, params)
        }
    }

    func handshake(resumeId: String?) async throws {
        _ = try await rpc.request("initialize", params: [
            "protocolVersion": 1,
            "clientCapabilities": [
                "fs": ["readTextFile": true, "writeTextFile": !readOnly],
                "terminal": false,
            ],
        ])
        _ = try? await rpc.request("authenticate", params: ["methodId": "cursor_login"])
        if let resumeId {
            let result = try await rpc.request("session/load", params: ["sessionId": resumeId])
            sessionId = (result["sessionId"] as? String) ?? resumeId
        } else {
            let result = try await rpc.request("session/new", params: [
                "cwd": cwd.path,
                "mcpServers": [],
            ])
            sessionId = result["sessionId"] as? String
        }
        guard sessionId != nil else { throw AdapterError.handshakeFailed("no session id") }
    }

    func send(_ message: String) async throws -> AsyncStream<AgentEvent> {
        let stream = AsyncStream<AgentEvent> { cont in
            self.eventContinuation = cont
        }
        guard let sessionId else { throw AdapterError.handshakeFailed("no session") }
        Task {
            do {
                _ = try await rpc.request("session/prompt", params: [
                    "sessionId": sessionId,
                    "prompt": [["type": "text", "text": message]],
                ], timeout: nil)
                eventContinuation?.yield(.completed)
                eventContinuation?.finish()
            } catch {
                eventContinuation?.yield(.error(error.localizedDescription))
                eventContinuation?.finish()
            }
        }
        return stream
    }

    func reply(requestId: String, decision: String) async throws {
        if let request = extensionRequests.removeValue(forKey: requestId) {
            if request.method == "cursor/create_plan" {
                try rpc.respond(requestId: requestId, result: ["outcome": ["outcome": decision.lowercased() == "accept" || decision == "allow" ? "accepted" : "rejected", "reason": decision]])
            } else {
                let questions = request.params["questions"] as? [[String: Any]] ?? []
                let answers: [[String: Any]] = questions.compactMap { question in
                    let options = question["options"] as? [[String: Any]] ?? []
                    guard let selected = options.first(where: { ($0["label"] as? String)?.lowercased() == decision.lowercased() || ($0["id"] as? String) == decision }),
                          let option = selected["id"] as? String, let id = question["id"] as? String else { return nil }
                    return ["questionId": id, "selectedOptionIds": [option]]
                }
                if answers.count == questions.count && !answers.isEmpty {
                    try rpc.respond(requestId: requestId, result: ["outcome": ["outcome": "answered", "answers": answers]])
                } else {
                    try rpc.respond(requestId: requestId, result: ["outcome": ["outcome": "skipped", "reason": "User response: \(decision). Continue the conversation using this response."]])
                }
            }
            return
        }
        let optionId = decision == "allow" ? "allow-once" : "reject-once"
        try rpc.respond(requestId: requestId, result: [
            "outcome": ["outcome": "selected", "optionId": optionId],
        ])
    }

    func interrupt() async throws {
        guard let sessionId else { return }
        _ = try? await rpc.request("session/cancel", params: ["sessionId": sessionId])
    }

    func cancel() async throws {
        try await interrupt()
        rpc.interruptThenKill()
        eventContinuation?.finish()
    }

    func checkpoint(projectId: String, scopeHash: String) -> SessionCheckpoint {
        SessionCheckpoint(
            projectId: projectId,
            agent: AgentKind.cursor.rawValue,
            model: nil,
            protocolVersion: "acp-1",
            sessionId: sessionId,
            cursor: nil,
            scopeHash: scopeHash,
            pendingRequestIds: [],
            usage: lastUsage
        )
    }

    private func handleNotification(_ method: String, _ params: [String: Any]) {
        switch method {
        case "session/update":
            guard let update = params["update"] as? [String: Any] else { return }
            if let usage = Self.parseUsage(update) ?? Self.parseUsage(params) {
                lastUsage = usage
            }
            let kind = (update["sessionUpdate"] as? String) ?? ""
            switch kind {
            case "agent_message_chunk":
                if let text = update["text"] as? String ?? (update["content"] as? [String: Any])?["text"] as? String, !text.isEmpty {
                    eventContinuation?.yield(.assistant(text))
                }
            case "tool_call":
                let title = (update["title"] as? String)
                    ?? (update["toolName"] as? String)
                    ?? (update["name"] as? String)
                    ?? "tool"
                eventContinuation?.yield(.tool(title))
            case "tool_call_update", "available_commands_update", "current_mode_update", "plan":
                break
            default:
                break
            }
        case "session/request_permission":
            let requestId = (params["requestId"] as? String) ?? UUID().uuidString
            let message = Self.permissionSummary(params)
            eventContinuation?.yield(.permission(requestId: requestId, message: message))
        case "cursor/ask_question", "cursor/create_plan":
            let requestId = (params["requestId"] as? String) ?? UUID().uuidString
            extensionRequests[requestId] = (method, params)
            let questions = params["questions"] as? [[String: Any]] ?? []
            let text = questions.map { question in
                let prompt = question["prompt"] as? String ?? "Question"
                let options = (question["options"] as? [[String: Any]] ?? []).compactMap { $0["label"] as? String }.joined(separator: ", ")
                return prompt + (options.isEmpty ? "" : " (" + options + ")")
            }.joined(separator: "\n")
            eventContinuation?.yield(.question(requestId: requestId, message: text.isEmpty ? (params["plan"] as? String ?? method) : text))
        default:
            break
        }
    }

    private static func permissionSummary(_ params: [String: Any]) -> String {
        if let toolCall = params["toolCall"] as? [String: Any] {
            if let title = toolCall["title"] as? String, !title.isEmpty { return title }
            if let raw = toolCall["rawInput"] as? [String: Any] {
                if let command = raw["command"] as? String { return "Not in allowlist: \(command)" }
            }
            if let kind = toolCall["kind"] as? String { return kind }
        }
        return "Agent needs permission"
    }

    private static func parseUsage(_ obj: [String: Any]) -> UsageReport? {
        let candidates: [[String: Any]] = [
            obj,
            (obj["usage"] as? [String: Any]) ?? [:],
            (obj["tokenUsage"] as? [String: Any]) ?? [:],
            ((obj["update"] as? [String: Any])?["usage"] as? [String: Any]) ?? [:],
        ].filter { !$0.isEmpty }
        for usage in candidates {
            let input = intValue(usage["inputTokens"] ?? usage["input_tokens"] ?? usage["promptTokens"])
            let output = intValue(usage["outputTokens"] ?? usage["output_tokens"] ?? usage["completionTokens"])
            let total = intValue(usage["totalTokens"] ?? usage["total_tokens"] ?? usage["tokens"])
            let cost = doubleValue(usage["cost"] ?? usage["totalCost"])
            if input != nil || output != nil || total != nil || cost != nil {
                return UsageReport(
                    inputTokens: input,
                    outputTokens: output,
                    totalTokens: total,
                    cost: cost,
                    available: true
                )
            }
        }
        return nil
    }

    private static func intValue(_ any: Any?) -> Int? {
        if let v = any as? Int { return v }
        if let v = any as? Double { return Int(v) }
        if let v = any as? String { return Int(v) }
        return nil
    }

    private static func doubleValue(_ any: Any?) -> Double? {
        if let v = any as? Double { return v }
        if let v = any as? Int { return Double(v) }
        if let v = any as? String { return Double(v) }
        return nil
    }
}
