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
            let response = try await TraceCLIClient().runJSON(["status", "--json"])
            let host = (response.object["hosts"] as? [String: Any])?[kind.cliHost] as? [String: Any]
            let detected = host?["detected"] as? Bool ?? false
            return (host?["version"] as? String, detected ? .ready : .unsupported, ["tracectl"])
        } catch { return (nil, .unknown, []) }
    }

    func replyToPermission(allow: Bool) async {}

    func cancel() async {
        isBusy = false
        pendingPermission = nil
        dismissStatus()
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
}
