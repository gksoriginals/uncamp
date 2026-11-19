import Foundation

/// Resource kinds for kind-scoped item memory. Seed + `<project>/.trace/categories.json`.
struct ItemCategory: Identifiable, Hashable {
    var id: String
    var title: String
    var symbol: String
}

enum CategoryRegistry {
    static let relativePath = ".trace/categories.json"
    static let locationPrefix = "category:"

    static let allowedSymbols: Set<String> = [
        "internaldrive", "hammer", "arrow.triangle.branch", "shippingbox", "cpu",
        "doc.text", "puzzlepiece", "app", "checkmark.seal", "folder",
        "cylinder.split.1x2", "gearshape", "tray.full",
    ]

    static let seed: [ItemCategory] = [
        .init(id: "caches", title: "Caches", symbol: "internaldrive"),
        .init(id: "builds", title: "Builds", symbol: "hammer"),
        .init(id: "worktrees", title: "Worktrees", symbol: "arrow.triangle.branch"),
        .init(id: "containers", title: "Containers", symbol: "shippingbox"),
        .init(id: "models", title: "Models", symbol: "cpu"),
        .init(id: "data", title: "Project data", symbol: "doc.text"),
        .init(id: "skills", title: "Skills", symbol: "puzzlepiece"),
        .init(id: "apps", title: "Apps", symbol: "app"),
        .init(id: "tests", title: "Tests", symbol: "checkmark.seal"),
        .init(id: "other", title: "Other", symbol: "folder"),
    ]

    static func kindLocation(_ id: String) -> String { "\(locationPrefix)\(id)" }

    static func isKindLocation(_ location: String?) -> Bool {
        (location ?? "").hasPrefix(locationPrefix)
    }

    static func kindId(fromLocation location: String) -> String? {
        guard isKindLocation(location) else { return nil }
        let id = String(location.dropFirst(locationPrefix.count)).trimmingCharacters(in: .whitespaces)
        return id.isEmpty ? nil : id
    }

    static func load(projectRoot: String, fileManager: FileManager = .default) -> [ItemCategory] {
        var byId = Dictionary(uniqueKeysWithValues: seed.map { ($0.id, $0) })
        let url = URL(fileURLWithPath: projectRoot, isDirectory: true).appendingPathComponent(relativePath)
        if let data = try? Data(contentsOf: url),
           let obj = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let rows = obj["categories"] as? [[String: Any]] {
            for row in rows {
                guard let id = row["id"] as? String, !id.isEmpty else { continue }
                let title = (row["title"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines)
                var symbol = (row["symbol"] as? String) ?? "folder"
                if !allowedSymbols.contains(symbol) { symbol = "folder" }
                byId[id] = ItemCategory(id: id, title: (title?.isEmpty == false ? title! : id), symbol: symbol)
            }
        }
        return byId.values.sorted { $0.id < $1.id }
    }

    static func category(id: String, projectRoot: String, fileManager: FileManager = .default) -> ItemCategory {
        load(projectRoot: projectRoot, fileManager: fileManager).first { $0.id == id }
            ?? seed.first { $0.id == id }
            ?? ItemCategory(id: id, title: id.capitalized, symbol: "folder")
    }

    static func suggestKind(name: String, path: String) -> String {
        let text = "\(name) \(path)".lowercased()
        let rules: [(String, String)] = [
            ("worktree|.claude/worktrees", "worktrees"),
            ("deriveddata|xcarchive|/products|/target|/.next|/dist/|/build/", "builds"),
            ("node_modules|/.npm|_cache|caches/|.gradle", "caches"),
            ("docker|container|compose", "containers"),
            (".gguf|weights|/models/", "models"),
            ("skill|hygienic-setup|session-end|memory-writer", "skills"),
            (".app|/applications/", "apps"),
            ("test|fixture|pytest|xcresult", "tests"),
            (".csv|.sqlite|dataset|/data/", "data"),
        ]
        for (pattern, kind) in rules {
            if text.range(of: pattern, options: .regularExpression) != nil {
                return kind
            }
        }
        return "other"
    }

    static func normalizeAction(_ action: String) -> String {
        action.split(whereSeparator: \.isWhitespace).joined(separator: " ").lowercased()
    }
}
