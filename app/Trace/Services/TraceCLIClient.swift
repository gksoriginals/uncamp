import Foundation

/// The app's only process boundary to Trace's versioned CLI contract.
struct TraceCLIClient {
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
            case .unavailable: return "tracectl was not found. Install Trace skills or set TRACECTL_PATH."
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
        let installed = NSHomeDirectory() + "/.local/bin/tracectl"
        if FileManager.default.isExecutableFile(atPath: installed) { return installed }
        if let override = environment["TRACECTL_PATH"], FileManager.default.isExecutableFile(atPath: override) {
            return override
        }
        return AgentPath.resolve("tracectl")
    }

    func runJSON(_ arguments: [String], timeout: TimeInterval = TraceCLIClient.timeout) throws -> Response {
        guard let executable = Self.executablePath() else { throw ClientError.unavailable }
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
            throw ClientError.failed(process.terminationStatus, String(data: dataBox.data, encoding: .utf8) ?? "")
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
}

private final class DataBox: @unchecked Sendable {
    private let lock = NSLock()
    private var storage = Data()
    var data: Data {
        get { lock.lock(); defer { lock.unlock() }; return storage }
        set { lock.lock(); storage = newValue; lock.unlock() }
    }
}
