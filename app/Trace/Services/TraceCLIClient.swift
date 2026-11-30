import Foundation
import Darwin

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
        case cancelled
        case failed(Int32, String)
        case invalidContract
        case incompatibleVersion(String)

        var errorDescription: String? {
            switch self {
            case .unavailable: return "Trace's bundled installer is missing. Reinstall Trace.app, then try adding the project again."
            case .timedOut: return "tracectl did not respond before the timeout."
            case .cancelled: return "The tracectl request was cancelled."
            case .failed(let status, let detail): return detail.isEmpty ? "tracectl failed (\(status))." : detail
            case .invalidContract: return "tracectl returned invalid contract JSON."
            case .incompatibleVersion(let version): return "Unsupported tracectl contract version: \(version)."
            }
        }
    }

    static let timeout: TimeInterval = 8
    static let supportedMajor = 1

    /// Use the app-bundled installer so app and JSON contract versions stay paired.
    /// TRACECTL_PATH remains an explicit override for checks and development.
    static func executablePath(
        environment: [String: String] = ProcessInfo.processInfo.environment,
        bundleResourceURL: URL? = Bundle.main.resourceURL
    ) -> String? {
        if let override = environment["TRACECTL_PATH"], FileManager.default.isExecutableFile(atPath: override) {
            return override
        }
        if let bundleResourceURL {
            let bundled = bundleResourceURL.appendingPathComponent("TraceInstaller/cli/tracectl").path
            if FileManager.default.isExecutableFile(atPath: bundled) { return bundled }
        }
        let home = environment["HOME"] ?? NSHomeDirectory()
        let installed = URL(fileURLWithPath: home, isDirectory: true)
            .appendingPathComponent(".local/bin/tracectl").path
        if FileManager.default.isExecutableFile(atPath: installed) { return installed }
        if let path = AgentPath.resolve("tracectl") { return path }
        return nil
    }

    func runJSON(_ arguments: [String], timeout: TimeInterval = TraceCLIClient.timeout) async throws -> Response {
        guard let executable = pathOverride ?? Self.executablePath() else { throw ClientError.unavailable }
        let data = try await Self.runProcess(executable: executable, arguments: arguments, timeout: timeout)

        guard let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
              let contract = object["contract"] as? String,
              let version = object["contract_version"] as? String,
              let major = Int(version.split(separator: ".").first ?? "") else {
            throw ClientError.invalidContract
        }
        guard major == Self.supportedMajor else { throw ClientError.incompatibleVersion(version) }
        return Response(data: data, object: object, contract: contract, contractVersion: version)
    }

    private static func runProcess(executable: String, arguments: [String], timeout: TimeInterval) async throws -> Data {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: executable)
        process.arguments = arguments
        var environment = AgentPath.processEnvironment()
        // App requests must stay on this bundle's matching runtime even when
        // the process was launched from a Trace-configured repository.
        environment["TRACE_APP_CLIENT"] = "1"
        process.environment = environment
        let output = Pipe()
        process.standardOutput = output
        process.standardError = FileHandle.nullDevice

        let state = ProcessRunState()
        let terminateProcess: @Sendable () -> Void = {
            guard process.isRunning else { return }
            process.terminate()
            DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + 1) {
                if process.isRunning {
                    _ = Darwin.kill(process.processIdentifier, SIGKILL)
                }
            }
        }

        return try await withTaskCancellationHandler {
            try await withCheckedThrowingContinuation { continuation in
                state.setContinuation(continuation)
                if Task.isCancelled {
                    state.finish(with: .failure(ClientError.cancelled))
                    return
                }

                let timeoutWork = DispatchWorkItem {
                    terminateProcess()
                    state.finish(with: .failure(ClientError.timedOut))
                }
                DispatchQueue.global(qos: .utility).asyncAfter(deadline: .now() + timeout, execute: timeoutWork)

                let dataBox = DataBox()
                let readDone = DispatchGroup()
                readDone.enter()
                DispatchQueue.global(qos: .utility).async {
                    dataBox.data = output.fileHandleForReading.readDataToEndOfFile()
                    readDone.leave()
                }

                process.terminationHandler = { _ in
                    readDone.notify(queue: DispatchQueue.global(qos: .utility)) {
                        timeoutWork.cancel()
                        if process.terminationStatus == 0 {
                            state.finish(with: .success(dataBox.data))
                        } else {
                            let detail: String
                            if let object = try? JSONSerialization.jsonObject(with: dataBox.data) as? [String: Any],
                               let error = object["error"] as? [String: Any],
                               let message = error["message"] as? String {
                                detail = message
                            } else {
                                detail = String(data: dataBox.data, encoding: .utf8) ?? ""
                            }
                            state.finish(with: .failure(ClientError.failed(process.terminationStatus, detail)))
                        }
                    }
                }

                do {
                    try process.run()
                } catch {
                    timeoutWork.cancel()
                    state.finish(with: .failure(error))
                }
            }
        } onCancel: {
            terminateProcess()
            state.finish(with: .failure(ClientError.cancelled))
        }
    }

    func status(project: String? = nil) async throws -> Response {
        var arguments = ["status"]
        if let project { arguments += ["--project", project] }
        arguments.append("--json")
        let response = try await runJSON(arguments)
        guard response.contract == "trace.cli/status" else { throw ClientError.invalidContract }
        return response
    }

    func scanProjects() async throws -> Response {
        let response = try await runJSON(["projects", "scan", "--json"])
        guard response.contract == "trace.cli/projects" else { throw ClientError.invalidContract }
        return response
    }

    func updateDiscovery(_ action: String, path: String) async throws -> Response {
        guard ["dismiss", "restore", "untrack"].contains(action) else { throw ClientError.invalidContract }
        return try await runJSON(["projects", action, "--path", path, "--json"])
    }

    func configureProject(_ path: String, hosts: [String], mode: String, projectOnly: Bool = false) async throws -> Response {
        var args = ["init", "--project", path, "--host", hosts.isEmpty ? "auto" : hosts.joined(separator: ","),
                    "--mode", mode, "--json"]
        if projectOnly { args.append("--project-only") }
        return try await runJSON(args, timeout: 120)
    }

    func appPreference(_ key: String, value: Any) async throws -> Response {
        let data = try JSONSerialization.data(withJSONObject: value, options: [.fragmentsAllowed, .sortedKeys])
        let encoded = String(data: data, encoding: .utf8) ?? "null"
        return try await runJSON(["prefs", "app-set", "--key", key, "--value", encoded, "--json"])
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

private final class ProcessRunState: @unchecked Sendable {
    private let lock = NSLock()
    private var continuation: CheckedContinuation<Data, Error>?
    private var pendingResult: Result<Data, Error>?
    private var finished = false

    func setContinuation(_ continuation: CheckedContinuation<Data, Error>) {
        lock.lock()
        if let result = pendingResult {
            pendingResult = nil
            finished = true
            lock.unlock()
            continuation.resume(with: result)
            return
        }
        self.continuation = continuation
        lock.unlock()
    }

    func finish(with result: Result<Data, Error>) {
        lock.lock()
        guard !finished else {
            lock.unlock()
            return
        }
        finished = true
        let cont = continuation
        continuation = nil
        if cont == nil {
            pendingResult = result
        }
        lock.unlock()
        cont?.resume(with: result)
    }
}
