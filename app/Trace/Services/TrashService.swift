import Foundation

/// Native Trash boundary. Agent output cannot invent targets.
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

    static func isNeverDelete(_ path: String, neverTouch: [String]) -> Bool {
        let expanded = (path as NSString).expandingTildeInPath
        guard expanded.hasPrefix("/") else { return true }
        let resolved = URL(fileURLWithPath: expanded).resolvingSymlinksInPath().standardizedFileURL.path
        let prefixes = ["/System", "/usr", "/bin", "/sbin", "/Library", "/private/var/db", "/Applications", "/opt/homebrew"]
        if resolved == "/" { return true }
        for prefix in prefixes where resolved == prefix || resolved.hasPrefix(prefix + "/") {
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
        let canonical = URL(fileURLWithPath: path).resolvingSymlinksInPath().standardizedFileURL.path
        let root = URL(fileURLWithPath: selectedRoot).resolvingSymlinksInPath().standardizedFileURL.path
        guard !root.isEmpty, root != "/", canonical.hasPrefix(root + "/"), canonical != root else {
            return Result(path: path, outcome: .skipped, reason: "outside-selected-project", trashURL: nil, fingerprintBefore: nil)
        }
        if isNeverDelete(path, neverTouch: neverTouch) {
            return Result(path: path, outcome: .skipped, reason: "never-delete", trashURL: nil, fingerprintBefore: nil)
        }
        // Discovery mode never Trash. Linked worktrees are coding-agent enact (Trash + prune).
        if ProjectMode.read(projectRoot: root) == .discovery {
            return Result(path: path, outcome: .skipped, reason: "discovery-only", trashURL: nil, fingerprintBefore: nil)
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
        // Protect tracked source and dirty paths — not every build under a dirty repo.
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

    /// Linked worktrees are not half-removed from the app; the coding agent Trashes + prunes per locked Item instruction.
    private static func isLinkedWorktreePath(path: String, root: String) -> Bool {
        let output = gitOutput(root: root, args: ["worktree", "list", "--porcelain"])
        guard !output.isEmpty else { return false }
        var paths: [String] = []
        for line in output.split(whereSeparator: \.isNewline).map(String.init) {
            if line.hasPrefix("worktree ") {
                paths.append(String(line.dropFirst("worktree ".count)))
            }
        }
        // First porcelain path is the primary checkout; skip it.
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

    /// True when git tracks the path or the path itself has local modifications.
    /// Ignored/untracked build trees (DerivedData, dist) are not blocked by unrelated dirty files.
    private static func gitPathIsTrackedOrDirty(path: String, root: String) -> Bool {
        let relative: String
        if path.hasPrefix(root + "/") {
            relative = String(path.dropFirst(root.count + 1))
        } else if path == root {
            return true
        } else {
            return false
        }
        // Tracked?
        if gitExit(root: root, args: ["ls-files", "--error-unmatch", "--", relative]) == 0 {
            // Tracked and dirty?
            if gitExit(root: root, args: ["diff", "--quiet", "--", relative]) != 0 { return true }
            if gitExit(root: root, args: ["diff", "--quiet", "--cached", "--", relative]) != 0 { return true }
            return true // tracked source stays protected pending explicit Git-aware flow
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
