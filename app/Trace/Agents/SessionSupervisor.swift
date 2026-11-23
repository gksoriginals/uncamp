import Foundation
import Combine

/// UI-side run handle. tracectl owns the agent process, log and cancellation identity.
@MainActor
final class SessionSupervisor: ObservableObject {
    @Published var status = "idle"
    @Published var statusDetail = ""
    @Published var pendingPermission: (requestId: String, message: String)?
    @Published var isBusy = false
    var autoAllowToolPermissions = false
    private(set) var runId = ""
    private var pollTask: Task<Void, Never>?

    func probe(_ kind: AgentKind) async -> (version: String?, auth: AgentAuthStatus, capabilities: [String]) {
        do {
            let response = try TraceCLIClient().runJSON(["status", "--json"])
            let host = (response.object["hosts"] as? [String: Any])?[kind.cliHost] as? [String: Any]
            let detected = host?["detected"] as? Bool ?? false
            return (host?["version"] as? String, detected ? .ready : .unsupported, ["tracectl"])
        } catch { return (nil, .unknown, []) }
    }

    func beginRunLogging(runId: String) { self.runId = runId }

    func start(kind: AgentKind, projectRoot: String, resumeId: String?, prompt: String, readOnly: Bool = false) async {
        await cancelCurrentIfNeeded()
        pendingPermission = nil
        isBusy = true
        status = "starting"
        statusDetail = "Starting review with \(kind.title)…"
        do {
            let response = try TraceCLIClient().startRun(project: projectRoot, agent: kind.cliHost)
            runId = response.object["run_id"] as? String ?? ""
            status = "running"
            statusDetail = "Reviewing with \(kind.title)"
            pollTask = Task { [weak self] in await self?.poll(kind: kind) }
        } catch {
            isBusy = false
            status = "error"
            statusDetail = error.localizedDescription
        }
    }

    func replyToPermission(allow: Bool) async {}

    func cancel() async {
        guard !runId.isEmpty else { dismissStatus(); return }
        pollTask?.cancel()
        do {
            _ = try TraceCLIClient().cancelRun(id: runId)
            status = "cancelled"
            statusDetail = "Stopped"
        } catch {
            status = "error"
            statusDetail = error.localizedDescription
        }
        isBusy = false
        pendingPermission = nil
    }

    var lastMessage: String? { statusDetail.isEmpty ? nil : statusDetail }
    var isFailed: Bool { status == "error" }
    var isCancelled: Bool { status == "cancelled" }
    var isCompleted: Bool { status == "completed" }
    var showsHomeBanner: Bool { isBusy || isFailed || isCancelled || isCompleted }

    func dismissStatus() {
        guard !isBusy else { return }
        pollTask?.cancel(); pollTask = nil
        status = "idle"; statusDetail = ""; pendingPermission = nil; runId = ""
    }

    private func poll(kind: AgentKind) async {
        while !Task.isCancelled {
            do {
                try await Task.sleep(for: .seconds(1.5))
                let response = try TraceCLIClient().runStatus(id: runId)
                let state = response.object["status"] as? String ?? "running"
                let output = (response.object["output"] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
                if !output.isEmpty { statusDetail = String(output.suffix(160)) }
                if ["completed", "cancelled", "error"].contains(state) {
                    status = state; isBusy = false; pollTask = nil
                    if state == "completed" { statusDetail = "Finished" }
                    return
                }
            } catch {
                status = "error"; statusDetail = error.localizedDescription; isBusy = false; pollTask = nil
                return
            }
        }
    }

    private func cancelCurrentIfNeeded() async {
        guard isBusy, !runId.isEmpty else { return }
        pollTask?.cancel()
        try? _ = TraceCLIClient().cancelRun(id: runId)
        isBusy = false
    }
}
