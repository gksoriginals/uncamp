import CryptoKit
import Darwin
import Foundation

/// Identity recheck shared with `skills/shared/safety.py` fingerprint() (ADR-0051).
enum Fingerprint {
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
            return "dir:\(st.st_ino):\(mtimeNs):\(st.st_nlink)"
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
}
