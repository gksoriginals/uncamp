import Foundation

/// Line-delimited JSON-RPC over a child process's stdio. Owns process-group kill on cancel.
final class JSONRPCProcess: @unchecked Sendable {
    private let process: Process
    private let stdinPipe: Pipe
    private let stdoutPipe: Pipe
    private let stderrPipe: Pipe
    private let lock = NSLock()
    private var nextId = 1
    private var pending: [Int: CheckedContinuation<[String: Any], Error>] = [:]
    private var onNotification: ((String, [String: Any]) -> Void)?
    private let jsonrpcHeader: Bool
    private var stdinClosed = false

    init(command: [String], cwd: URL?, jsonrpcHeader: Bool) throws {
        guard let exe = command.first else { throw AdapterError.binaryMissing("empty") }
        self.jsonrpcHeader = jsonrpcHeader
        process = Process()
        stdinPipe = Pipe()
        stdoutPipe = Pipe()
        stderrPipe = Pipe()
        guard let resolved = AgentPath.resolve(exe) else {
            throw AdapterError.binaryMissing(exe)
        }
        process.executableURL = URL(fileURLWithPath: resolved)
        process.arguments = Array(command.dropFirst())
        process.environment = AgentPath.processEnvironment()
        process.standardInput = stdinPipe
        process.standardOutput = stdoutPipe
        process.standardError = stderrPipe
        if let cwd {
            process.currentDirectoryURL = cwd
        }
        process.qualityOfService = .userInitiated
        try process.run()
        DispatchQueue.global(qos: .utility).async { [weak self] in self?.readLoop() }
        DispatchQueue.global(qos: .utility).async { [weak self] in self?.drainStderr() }
    }

    var isRunning: Bool { process.isRunning }

    func setNotificationHandler(_ handler: @escaping (String, [String: Any]) -> Void) {
        onNotification = handler
    }

    func request(_ method: String, params: [String: Any] = [:], timeout: TimeInterval? = 60) async throws -> [String: Any] {
        let id: Int = lock.withLock {
            let value = nextId
            nextId += 1
            return value
        }
        var payload: [String: Any] = [
            "id": id,
            "method": method,
            "params": params,
        ]
        if jsonrpcHeader {
            payload["jsonrpc"] = "2.0"
        }
        let data = try JSONSerialization.data(withJSONObject: payload)
        var line = data
        line.append(contentsOf: "\n".utf8)
        return try await withCheckedThrowingContinuation { cont in
            lock.withLock { pending[id] = cont }
            do {
                try writeStdin(line)
            } catch {
                resumePending(id: id, result: .failure(error))
                return
            }
            if let timeout {
                Task { [weak self] in
                    try? await Task.sleep(nanoseconds: UInt64(max(1, timeout) * 1_000_000_000))
                    self?.resumePending(id: id, result: .failure(AdapterError.timeout))
                }
            }
        }
    }

    func notify(_ method: String, params: [String: Any] = [:]) throws {
        var payload: [String: Any] = ["method": method, "params": params]
        if jsonrpcHeader {
            payload["jsonrpc"] = "2.0"
        }
        let data = try JSONSerialization.data(withJSONObject: payload)
        var line = data
        line.append(contentsOf: "\n".utf8)
        try writeStdin(line)
    }

    func respond(requestId: String, result: [String: Any]) throws {
        guard let id = Int(requestId) else { throw AdapterError.handshakeFailed("Invalid agent request ID") }
        var payload: [String: Any] = ["id": id, "result": result]
        if jsonrpcHeader { payload["jsonrpc"] = "2.0" }
        var line = try JSONSerialization.data(withJSONObject: payload)
        line.append(contentsOf: "\n".utf8)
        try writeStdin(line)
    }

    func interruptThenKill() {
        if process.isRunning {
            process.interrupt()
        }
        let process = self.process
        DispatchQueue.global().asyncAfter(deadline: .now() + 2) {
            if process.isRunning {
                process.terminate()
            }
        }
        let pid = process.processIdentifier
        if pid > 0 {
            kill(-pid, SIGTERM)
        }
    }

    func close() {
        interruptThenKill()
        lock.withLock { stdinClosed = true }
        try? stdinPipe.fileHandleForWriting.close()
    }

    private func writeStdin(_ data: Data) throws {
        try lock.withLock { () -> Void in
            if stdinClosed || !process.isRunning {
                throw AdapterError.handshakeFailed("Agent process is not accepting input")
            }
            try stdinPipe.fileHandleForWriting.write(contentsOf: data)
        }
    }

    private func resumePending(id: Int, result: Result<[String: Any], Error>) {
        let waiting = lock.withLock { pending.removeValue(forKey: id) }
        guard let waiting else { return }
        switch result {
        case .success(let value): waiting.resume(returning: value)
        case .failure(let error): waiting.resume(throwing: error)
        }
    }

    private func failAllPending(_ error: Error) {
        let waiting = lock.withLock { () -> [CheckedContinuation<[String: Any], Error>] in
            let values = Array(pending.values)
            pending.removeAll()
            return values
        }
        for continuation in waiting {
            continuation.resume(throwing: error)
        }
    }

    private func drainStderr() {
        let handle = stderrPipe.fileHandleForReading
        var kept = Data()
        while true {
            let chunk = handle.availableData
            if chunk.isEmpty { break }
            kept.append(chunk)
            if kept.count > 16_384 {
                kept = Data(kept.suffix(8_192))
            }
        }
        _ = kept
    }

    private func readLoop() {
        let handle = stdoutPipe.fileHandleForReading
        var buffer = Data()
        while true {
            let chunk = handle.availableData
            if chunk.isEmpty { break }
            buffer.append(chunk)
            // Bound buffer so a runaway agent cannot exhaust memory.
            if buffer.count > 8_000_000 {
                buffer.removeAll(keepingCapacity: false)
                continue
            }
            while let range = buffer.range(of: Data("\n".utf8)) {
                let line = buffer.subdata(in: buffer.startIndex..<range.lowerBound)
                buffer.removeSubrange(buffer.startIndex..<range.upperBound)
                handleLine(line)
            }
        }
        failAllPending(AdapterError.handshakeFailed("Agent process exited"))
    }

    private func handleLine(_ line: Data) {
        guard !line.isEmpty,
              let obj = try? JSONSerialization.jsonObject(with: line) as? [String: Any] else { return }
        if let method = obj["method"] as? String {
            var params = (obj["params"] as? [String: Any]) ?? [:]
            if let id = jsonId(obj["id"]) { params["requestId"] = String(id) }
            onNotification?(method, params)
            return
        }
        guard let id = jsonId(obj["id"]) else { return }
        if let error = obj["error"] as? [String: Any] {
            resumePending(id: id, result: .failure(AdapterError.handshakeFailed(String(describing: error))))
        } else {
            let result = (obj["result"] as? [String: Any]) ?? obj
            resumePending(id: id, result: .success(result))
        }
    }

    private func jsonId(_ any: Any?) -> Int? {
        if let id = any as? Int { return id }
        if let id = any as? Int64 { return Int(id) }
        if let id = any as? NSNumber { return id.intValue }
        if let id = any as? String { return Int(id) }
        return nil
    }
}

private extension NSLock {
    func withLock<T>(_ body: () throws -> T) rethrows -> T {
        lock()
        defer { unlock() }
        return try body()
    }
}
