import CryptoKit
import Darwin
import Foundation

/// Identity recheck shared with `skills/shared/safety.py` fingerprint() (ADR-0051 / ADR-0053 / ADR-0056).
enum Fingerprint {
    private static let dirMaxEntries = 4096
    private static let dirSkipNames: Set<String> = [
        ".git", ".trace", "node_modules", ".venv", "venv", "__pycache__",
    ]

    static func of(path: String) -> String {
        of(url: URL(fileURLWithPath: path))
    }

    static func of(url: URL) -> String {
        let path = url.path
        var st = stat()
        guard stat(path, &st) == 0 else { return "missing" }
        let mtimeNs = Int64(st.st_mtimespec.tv_sec) * 1_000_000_000 + Int64(st.st_mtimespec.tv_nsec)
        let isDir = (st.st_mode & S_IFMT) == S_IFDIR
        if isDir {
            let content = dirContentDigest(root: url)
            return "dir:\(st.st_ino):\(mtimeNs):\(st.st_nlink):\(content)"
        }
        guard let handle = try? FileHandle(forReadingFrom: url) else {
            return "file:\(st.st_ino):\(st.st_size):\(mtimeNs):unreadable"
        }
        defer { try? handle.close() }
        var hasher = SHA256()
        while true {
            let chunk = handle.readData(ofLength: 1_048_576)
            if chunk.isEmpty { break }
            hasher.update(data: chunk)
        }
        let digest = hasher.finalize().map { String(format: "%02x", $0) }.joined()
        return "file:\(st.st_ino):\(st.st_size):\(mtimeNs):\(digest)"
    }

    private static func dirContentDigest(root: URL) -> String {
        let fm = FileManager.default
        guard let enumerator = fm.enumerator(
            at: root,
            includingPropertiesForKeys: [.isDirectoryKey, .isSymbolicLinkKey, .fileSizeKey, .contentModificationDateKey],
            options: [.skipsPackageDescendants]
        ) else { return "unreadable" }

        var rows: [(rel: String, kind: String, size: Int64, mtimeNs: Int64)] = []
        while let item = enumerator.nextObject() as? URL {
            let rel = item.path.replacingOccurrences(of: root.path + "/", with: "")
            if rel.isEmpty { continue }
            let parts = rel.split(separator: "/").map(String.init)
            if parts.contains(where: { dirSkipNames.contains($0) }) { continue }
            var st = stat()
            guard lstat(item.path, &st) == 0 else { continue }
            let isSymlink = (st.st_mode & S_IFMT) == S_IFLNK
            let isDirectory = !isSymlink && (st.st_mode & S_IFMT) == S_IFDIR
            let kind = isDirectory ? "dir" : "file"
            let mtimeNs = Int64(st.st_mtimespec.tv_sec) * 1_000_000_000 + Int64(st.st_mtimespec.tv_nsec)
            rows.append((rel, kind, Int64(st.st_size), mtimeNs))
        }
        rows.sort { $0.rel < $1.rel }

        var hasher = SHA256()
        var sampled = 0
        var entriesTotal = 0
        var bytesTotal: Int64 = 0
        var newest: Int64 = 0
        var truncated = false
        for row in rows {
            entriesTotal += 1
            if row.kind == "file" {
                bytesTotal += row.size
            }
            if row.mtimeNs > newest {
                newest = row.mtimeNs
            }
            if sampled >= dirMaxEntries {
                truncated = true
                continue
            }
            let line = "|\(row.rel)|\(row.kind)|\(row.size)|\(row.mtimeNs)"
            hasher.update(data: Data(line.utf8))
            sampled += 1
        }
        if truncated {
            hasher.update(data: Data("|truncated".utf8))
        }
        hasher.update(data: Data("|entries:\(entriesTotal)|bytes:\(bytesTotal)|newest:\(newest)|sampled:\(sampled)".utf8))
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }
}
