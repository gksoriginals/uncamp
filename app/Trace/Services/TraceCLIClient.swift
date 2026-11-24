import Foundation

/// The app's only process boundary to Trace's versioned CLI contract.
struct TraceCLIClient: Sendable {
    private let pathOverride: String?

    init(pathOverride: String? = nil) {
        self.pathOverride = pathOverride
    }

    struct Response {
        let data: Data
        let object: [String: Any]
        let contract: String
        let contractVersion: String
    }

    enum ClientError: LocalizedError {
        case unavailable
        case timedOut
        case failed(Int32, String)
        case invalidContract
        case incompatibleVersion(String)

        var errorDescription: String? {
            switch self {
            case .unavailable: return "Trace setup can't find tracectl. Run ./scripts/install-skills.sh --host auto from the Trace folder, then reopen Setup."
            case .timedOut: return "tracectl did not respond before the timeout."
            case .failed(let status, let detail): return detail.isEmpty ? "tracectl failed (\(status))." : detail
            case .invalidContract: return "tracectl returned invalid contract JSON."
            case .incompatibleVersion(let version): return "Unsupported tracectl contract version: \(version)."
            }
        }
    }

    static let timeout: TimeInterval = 8
    static let supportedMajor = 1

    /// Resolve an installed CLI first. TRACECTL_PATH is an explicit fallback override.
    static func executablePath(environment: [String: String] = ProcessInfo.processInfo.environment) -> String? {
        let home = environment["HOME"] ?? NSHomeDirectory()
        let installed = URL(fileURLWithPath: home, isDirectory: true)
            .appendingPathComponent(".local/bin/tracectl").path
        if FileManager.default.isExecutableFile(atPath: installed) { return installed }
        if let override = environment["TRACECTL_PATH"], FileManager.default.isExecutableFile(atPath: override) {
            return override
        }
        return AgentPath.resolve("tracectl")
    }

    func runJSON(_ arguments: [String], timeout: TimeInterval = TraceCLIClient.timeout) throws -> Response {
        guard let executable = pathOverride ?? Self.executablePath() else { throw ClientError.unavailable }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: executable)
        process.arguments = arguments
        process.environment = AgentPath.processEnvironment()
        let output = Pipe()
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice
        try process.run()

        let dataBox = DataBox()
        let finished = DispatchSemaphore(value: 0)
        DispatchQueue.global(qos: .utility).async {
            dataBox.data = output.fileHandleForReading.readDataToEndOfFile()
            finished.signal()
        }
        if finished.wait(timeout: .now() + timeout) == .timedOut {
            process.terminate()
            _ = finished.wait(timeout: .now() + 1)
            throw ClientError.timedOut
        }
        process.waitUntilExit()
        guard process.terminationStatus == 0 else {
            let detail: String
            if let object = try? JSONSerialization.jsonObject(with: dataBox.data) as? [String: Any],
               let error = object["error"] as? [String: Any],
               let message = error["message"] as? String {
                detail = message
            } else {
                detail = String(data: dataBox.data, encoding: .utf8) ?? ""
            }
            throw ClientError.failed(process.terminationStatus, detail)
        }
        guard let object = try? JSONSerialization.jsonObject(with: dataBox.data) as? [String: Any],
              let contract = object["contract"] as? String,
              let version = object["contract_version"] as? String,
              let major = Int(version.split(separator: ".").first ?? "") else {
            throw ClientError.invalidContract
        }
        guard major == Self.supportedMajor else { throw ClientError.incompatibleVersion(version) }
        return Response(data: dataBox.data, object: object, contract: contract, contractVersion: version)
    }

    func status(project: String? = nil) throws -> Response {
        var arguments = ["status"]
        if let project { arguments += ["--project", project] }
        arguments.append("--json")
        let response = try runJSON(arguments)
        guard response.contract == "trace.cli/status" else { throw ClientError.invalidContract }
        return response
    }

    func scanProjects() throws -> Response {
        let response = try runJSON(["projects", "scan", "--json"])
        guard response.contract == "trace.cli/projects" else { throw ClientError.invalidContract }
        return response
    }

    func updateDiscovery(_ action: String, path: String) throws -> Response {
        guard ["dismiss", "restore", "untrack"].contains(action) else { throw ClientError.invalidContract }
        return try runJSON(["projects", action, "--path", path, "--json"])
    }

    func configureProject(_ path: String, hosts: [String], mode: String, projectOnly: Bool = false) throws -> Response {
        var args = ["init", "--project", path, "--host", hosts.isEmpty ? "auto" : hosts.joined(separator: ","),
                    "--mode", mode, "--json"]
        if projectOnly { args.append("--project-only") }
        return try runJSON(args, timeout: 120)
    }

    func appPreference(_ key: String, value: Any) throws -> Response {
        let data = try JSONSerialization.data(withJSONObject: value, options: [.fragmentsAllowed, .sortedKeys])
        let encoded = String(data: data, encoding: .utf8) ?? "null"
        return try runJSON(["prefs", "app-set", "--key", key, "--value", encoded, "--json"])
    }

    func startRun(project: String, agent: String, background: Bool = false) throws -> Response {
        var args = ["run", "start", "--project", project, "--agent", agent, "--json"]
        if background { args.append("--background") }
        return try runJSON(args)
    }

    func runStatus(id: String) throws -> Response {
        try runJSON(["run", "status", "--run-id", id, "--json"])
    }

    func cancelRun(id: String) throws -> Response {
        try runJSON(["run", "cancel", "--run-id", id, "--json"])
    }
}

private final class DataBox: @unchecked Sendable {
    private let lock = NSLock()
    private var storage = Data()
    var data: Data {
        get { lock.lock(); defer { lock.unlock() }; return storage }
        set { lock.lock(); storage = newValue; lock.unlock() }
    }
}
