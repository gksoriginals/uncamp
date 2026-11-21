import Foundation

/// Shared Trash policy + optional native move helper.
/// The Trace app UI must not call `moveToTrash` (ADR-0058); coding agents enact via skills.
/// Policy checks go through shared Python `trash_check.py`
/// (same rules as skills). Agent output cannot invent targets. ADR-0051.
enum TrashService {
    enum Outcome: String {
        case moved, skipped, failed
    }

    struct Result {
        var path: String
        var outcome: Outcome
        var reason: String?
        var trashURL: URL?
        var fingerprintBefore: String?
    }

    /// Fallback never-delete when Python check is unavailable (lists match safety.py).
    static func isNeverDelete(_ path: String, neverTouch: [String]) -> Bool {
        let expanded = (path as NSString).expandingTildeInPath
        guard expanded.hasPrefix("/") else { return true }
        let resolved = URL(fileURLWithPath: expanded).resolvingSymlinksInPath().standardizedFileURL.path
        let prefixes = ["/System", "/usr", "/bin", "/sbin", "/Library", "/private/var/db", "/Applications", "/opt/homebrew"]
        let replaceableAppBundle = "/Applications/Trace.app"
        if resolved == "/" { return true }
        for prefix in prefixes where resolved == prefix || resolved.hasPrefix(prefix + "/") {
            if prefix == "/Applications" && resolved == replaceableAppBundle {
                continue
            }
            return true
        }
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        if resolved == home { return true }
        for suffix in ["/Documents", "/Pictures", "/Movies", "/Music", "/Library/Mail", "/.ssh", "/.gnupg", "/.aws", "/.config/gcloud"] {
            let protected = home + suffix
            if resolved == protected || resolved.hasPrefix(protected + "/") { return true }
        }
        let name = URL(fileURLWithPath: resolved).lastPathComponent
        if name == ".env" || name.hasSuffix(".env") || name.hasPrefix("id_")
            || ["credentials", "credentials.json"].contains(name) {
            return true
        }
        for item in neverTouch {
            let p = URL(fileURLWithPath: (item as NSString).expandingTildeInPath)
                .resolvingSymlinksInPath().standardizedFileURL.path
            if resolved == p || resolved.hasPrefix(p + "/") {
                return true
            }
        }
        return false
    }

    static func moveToTrash(
        path: String,
        expectedFingerprint: String,
        neverTouch: [String],
        selectedRoot: String
    ) -> Result {
        guard path.hasPrefix("/"), !selectedRoot.isEmpty, selectedRoot.hasPrefix("/") else {
            return Result(path: path, outcome: .skipped, reason: "outside-selected-project", trashURL: nil, fingerprintBefore: nil)
        }
        let check = SharedTrashPolicy.evaluate(
            path: path,
            projectRoot: selectedRoot,
            expectedFingerprint: expectedFingerprint,
            neverTouch: neverTouch
        )
        guard let check else {
            // Python unavailable — conservative local fallback (same gates as before ADR-0051).
            return moveToTrashFallback(
                path: path,
                expectedFingerprint: expectedFingerprint,
                neverTouch: neverTouch,
                selectedRoot: selectedRoot
            )
        }
        let before = check.fingerprint ?? Fingerprint.of(path: path)
        if check.ok == false {
            return Result(path: path, outcome: .skipped, reason: check.reason ?? "policy", trashURL: nil, fingerprintBefore: before)
        }
        let url = URL(fileURLWithPath: path)
        guard FileManager.default.fileExists(atPath: url.path) else {
            return Result(path: path, outcome: .skipped, reason: "missing", trashURL: nil, fingerprintBefore: before)
        }
        do {
            var resulting: NSURL?
            try FileManager.default.trashItem(at: url, resultingItemURL: &resulting)
            return Result(
                path: path,
                outcome: .moved,
                reason: nil,
                trashURL: resulting as URL?,
                fingerprintBefore: before
            )
        } catch {
            return Result(path: path, outcome: .failed, reason: error.localizedDescription, trashURL: nil, fingerprintBefore: before)
        }
    }

    /// Local fallback when shared Python check cannot run.
    private static func moveToTrashFallback(
        path: String,
        expectedFingerprint: String,
        neverTouch: [String],
        selectedRoot: String
    ) -> Result {
        let canonical = URL(fileURLWithPath: path).resolvingSymlinksInPath().standardizedFileURL.path
        let root = URL(fileURLWithPath: selectedRoot).resolvingSymlinksInPath().standardizedFileURL.path
        guard !root.isEmpty, root != "/", canonical.hasPrefix(root + "/"), canonical != root else {
            return Result(path: path, outcome: .skipped, reason: "outside-selected-project", trashURL: nil, fingerprintBefore: nil)
        }
        if isNeverDelete(path, neverTouch: neverTouch) {
            return Result(path: path, outcome: .skipped, reason: "never-delete", trashURL: nil, fingerprintBefore: nil)
        }
        if ProjectMode.read(projectRoot: root) == .recordOnly {
            return Result(path: path, outcome: .skipped, reason: "record-only", trashURL: nil, fingerprintBefore: nil)
        }
        if TraceState.isProtected(canonical) {
            return Result(path: path, outcome: .skipped, reason: "trace-state", trashURL: nil, fingerprintBefore: nil)
        }
        if SuppressedItems.isSuppressed(projectRoot: root, location: canonical) {
            return Result(path: path, outcome: .skipped, reason: "suppressed", trashURL: nil, fingerprintBefore: nil)
        }
        let url = URL(fileURLWithPath: path)
        guard FileManager.default.fileExists(atPath: url.path) else {
            return Result(path: path, outcome: .skipped, reason: "missing", trashURL: nil, fingerprintBefore: nil)
        }
        if isLinkedWorktreePath(path: canonical, root: root) {
            return Result(path: path, outcome: .skipped, reason: "linked-worktree-agent-enact", trashURL: nil, fingerprintBefore: nil)
        }
        if gitPathIsTrackedOrDirty(path: canonical, root: root) {
            return Result(path: path, outcome: .skipped, reason: "tracked-or-dirty-source", trashURL: nil, fingerprintBefore: nil)
        }
        let before = Fingerprint.of(url: url)
        guard before == expectedFingerprint else {
            return Result(path: path, outcome: .skipped, reason: "fingerprint-mismatch", trashURL: nil, fingerprintBefore: before)
        }
        do {
            var resulting: NSURL?
            try FileManager.default.trashItem(at: url, resultingItemURL: &resulting)
            return Result(
                path: path,
                outcome: .moved,
                reason: nil,
                trashURL: resulting as URL?,
                fingerprintBefore: before
            )
        } catch {
            return Result(path: path, outcome: .failed, reason: error.localizedDescription, trashURL: nil, fingerprintBefore: before)
        }
    }

    private static func isLinkedWorktreePath(path: String, root: String) -> Bool {
        let output = gitOutput(root: root, args: ["worktree", "list", "--porcelain"])
        guard !output.isEmpty else { return false }
        var paths: [String] = []
        for line in output.split(whereSeparator: \.isNewline).map(String.init) {
            if line.hasPrefix("worktree ") {
                paths.append(String(line.dropFirst("worktree ".count)))
            }
        }
        for treePath in paths.dropFirst() {
            let tree = URL(fileURLWithPath: treePath).resolvingSymlinksInPath().standardizedFileURL.path
            if path == tree || path.hasPrefix(tree + "/") { return true }
        }
        return false
    }

    private static func gitOutput(root: String, args: [String]) -> String {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/git")
        process.arguments = ["-C", root] + args
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = FileHandle.nullDevice
        do {
            try process.run()
            process.waitUntilExit()
            guard process.terminationStatus == 0 else { return "" }
            return String(data: pipe.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
        } catch {
            return ""
        }
    }

    private static func gitPathIsTrackedOrDirty(path: String, root: String) -> Bool {
        let relative: String
        if path.hasPrefix(root + "/") {
            relative = String(path.dropFirst(root.count + 1))
        } else if path == root {
            return true
        } else {
            return false
        }
        if gitExit(root: root, args: ["ls-files", "--error-unmatch", "--", relative]) == 0 {
            return true
        }
        return false
    }

    private static func gitExit(root: String, args: [String]) -> Int32 {
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/git")
        process.arguments = ["-C", root] + args
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        do {
            try process.run()
            process.waitUntilExit()
            return process.terminationStatus
        } catch {
            return 1
        }
    }
}

/// Invokes skills/shared/scripts/trash_check.py — single policy surface with Python skills.
enum SharedTrashPolicy {
    struct Check: Decodable {
        var ok: Bool
        var reason: String?
        var fingerprint: String?
        var project_root: String?
    }

    static func evaluate(
        path: String,
        projectRoot: String,
        expectedFingerprint: String,
        neverTouch: [String]
    ) -> Check? {
        guard let script = trashCheckScript() else { return nil }
        let neverJSON: String
        if let data = try? JSONSerialization.data(withJSONObject: neverTouch),
           let text = String(data: data, encoding: .utf8) {
            neverJSON = text
        } else {
            neverJSON = "[]"
        }
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/usr/bin/env")
        process.arguments = [
            "python3", script.path,
            "--path", path,
            "--project-root", projectRoot,
            "--expected-fingerprint", expectedFingerprint,
            "--never-touch", neverJSON,
        ]
        process.environment = ProcessInfo.processInfo.environment
        let out = Pipe()
        let err = Pipe()
        process.standardOutput = out
        process.standardError = err
        do {
            try process.run()
            process.waitUntilExit()
        } catch {
            return nil
        }
        let data = out.fileHandleForReading.readDataToEndOfFile()
        guard let check = try? JSONDecoder().decode(Check.self, from: data) else {
            return nil
        }
        return check
    }

    private static func trashCheckScript() -> URL? {
        let home = FileManager.default.homeDirectoryForCurrentUser
        let candidates: [URL] = [
            home.appendingPathComponent(".cursor/skills/trace-shared/scripts/trash_check.py"),
            home.appendingPathComponent(".agents/skills/trace-shared/scripts/trash_check.py"),
            home.appendingPathComponent(".claude/skills/trace-shared/scripts/trash_check.py"),
        ]
        if let recorded = try? String(
            contentsOfFile: home.appendingPathComponent(".trace/skills_source.txt").path,
            encoding: .utf8
        ) {
            let src = URL(fileURLWithPath: recorded.trimmingCharacters(in: .whitespacesAndNewlines))
                .appendingPathComponent("shared/scripts/trash_check.py")
            if FileManager.default.isReadableFile(atPath: src.path) { return src }
        }
        return candidates.first { FileManager.default.isReadableFile(atPath: $0.path) }
    }
}
