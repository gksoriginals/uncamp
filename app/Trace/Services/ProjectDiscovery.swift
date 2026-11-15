import Foundation

struct DiscoveredProject: Identifiable, Hashable {
    let id: String
    let path: String
    let displayName: String
    let stack: String
    let heavyResources: [String]
    let estimatedBytes: Int64
    let detectedAgents: [AgentKind]
    var isConfiguring: Bool = false
}

final class ProjectDiscovery {
    static let shared = ProjectDiscovery()
    private let fileManager: FileManager

    init(fileManager: FileManager = .default) {
        self.fileManager = fileManager
    }

    /// Identifies all coding agents configured or used within a specific project directory.
    static func detectAgents(at url: URL, fileManager: FileManager = .default) -> [AgentKind] {
        var agents: [AgentKind] = []

        // 1. Cursor
        if fileManager.fileExists(atPath: url.appendingPathComponent(".cursor").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".cursorrules").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".cursor-plugin").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".cursor.mcp.json").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent("cursor").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".cursor/rules").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".cursor/settings.json").path) {
            agents.append(.cursor)
        }

        // 2. Claude Code
        if fileManager.fileExists(atPath: url.appendingPathComponent("CLAUDE.md").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent("claude.md").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".claude").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".claude-plugin").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".claude.mcp.json").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".claude.json").path) {
            agents.append(.claude)
        }

        // 3. Codex / OpenAI
        if fileManager.fileExists(atPath: url.appendingPathComponent(".codex").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".codex-plugin").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent("codex.json").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent("AGENTS.md").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent("agent.md").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".agents").path) {
            agents.append(.codex)
        }

        // 4. Antigravity / Gemini CLI
        if fileManager.fileExists(atPath: url.appendingPathComponent("antigravity.json").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".gemini").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent("plugins/antigravity").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".agents/plugins/antigravity").path) {
            agents.append(.antigravity)
        }

        // 5. Windsurf
        if fileManager.fileExists(atPath: url.appendingPathComponent(".windsurfrules").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".codeium").path) {
            agents.append(.windsurf)
        }

        // 6. GitHub Copilot
        if fileManager.fileExists(atPath: url.appendingPathComponent(".github/copilot-instructions.md").path) ||
           fileManager.fileExists(atPath: url.appendingPathComponent(".copilot").path) {
            agents.append(.copilot)
        }

        return agents
    }

    /// Finds candidate repositories that generate heavy build/cache resources but are not yet tracked by Trace.
    /// Recurses up to depth 3 under developer roots to discover nested group directories (e.g., `~/projects/example/example-platform`).
    func discoverProjects(selectedRoots: [String], existingProjectRoots: Set<String>, optedOut: Set<String>, defaultAgent: AgentKind = .cursor) async -> [DiscoveredProject] {
        return await Task.detached(priority: .userInitiated) { [fileManager = self.fileManager] in
            var searchRoots: [URL] = []

            for root in selectedRoots {
                let url = URL(fileURLWithPath: root, isDirectory: true)
                if fileManager.fileExists(atPath: url.path) {
                    searchRoots.append(url)
                }
            }

            // Always check common developer roots
            let home = fileManager.homeDirectoryForCurrentUser
            let candidateNames = ["projects", "Projects", "code", "Code", "Developer", "src", "git", "Workspace"]
            for name in candidateNames {
                let dir = home.appendingPathComponent(name, isDirectory: true)
                if fileManager.fileExists(atPath: dir.path) && !searchRoots.contains(where: { $0.path == dir.path }) {
                    searchRoots.append(dir)
                }
            }

            // Also check Cursor recent project directories if present
            let cursorProjects = home.appendingPathComponent(".cursor/projects", isDirectory: true)
            if fileManager.fileExists(atPath: cursorProjects.path) {
                if let dirs = try? fileManager.contentsOfDirectory(at: cursorProjects, includingPropertiesForKeys: [.isDirectoryKey], options: [.skipsHiddenFiles]) {
                    for d in dirs {
                        // Dir name format: Users-<user>-projects-<Org>-<repo>
                        let decoded = "/" + d.lastPathComponent.replacingOccurrences(of: "-", with: "/")
                        let decodedURL = URL(fileURLWithPath: decoded, isDirectory: true)
                        if fileManager.fileExists(atPath: decodedURL.path) && !searchRoots.contains(where: { $0.path == decodedURL.path }) {
                            searchRoots.append(decodedURL)
                        }
                    }
                }
            }

            var discovered: [DiscoveredProject] = []
            var scannedPaths = Set<String>()

            for searchRoot in searchRoots {
                guard fileManager.fileExists(atPath: searchRoot.path) else { continue }

                // Find repositories recursively up to depth 3
                let repos = Self.findRepositories(under: searchRoot, maxDepth: 3, fileManager: fileManager)
                for repo in repos {
                    if let project = Self.inspectCandidate(at: repo, fileManager: fileManager,
                                                           existing: existingProjectRoots, optedOut: optedOut,
                                                           defaultAgent: defaultAgent) {
                        if !scannedPaths.contains(project.path) {
                            scannedPaths.insert(project.path)
                            discovered.append(project)
                        }
                    }
                }
            }

            return discovered.sorted { $0.estimatedBytes > $1.estimatedBytes }
        }.value
    }

    private static func findRepositories(under rootURL: URL, maxDepth: Int = 3, fileManager: FileManager) -> [URL] {
        var results: [URL] = []
        let skipNames: Set<String> = [
            ".git", "node_modules", "target", "build", ".build", "DerivedData",
            ".venv", "Pods", "vendor", "dist", ".trash", ".Trash", "Library",
            "Applications", ".next", ".cache", "Caches", "tmp", "temp"
        ]

        func scan(dir: URL, currentDepth: Int) {
            if currentDepth > maxDepth { return }

            if isRepository(at: dir, fileManager: fileManager) {
                results.append(dir)
                return // Found a repository, do not search nested folders for another repo
            }

            guard let contents = try? fileManager.contentsOfDirectory(
                at: dir,
                includingPropertiesForKeys: [.isDirectoryKey],
                options: [.skipsHiddenFiles]
            ) else { return }

            for item in contents {
                let name = item.lastPathComponent
                if skipNames.contains(name) || name.hasPrefix(".") { continue }

                var isDir: ObjCBool = false
                guard fileManager.fileExists(atPath: item.path, isDirectory: &isDir), isDir.boolValue else { continue }

                scan(dir: item, currentDepth: currentDepth + 1)
            }
        }

        scan(dir: rootURL, currentDepth: 1)
        return results
    }

    private static func isRepository(at url: URL, fileManager: FileManager) -> Bool {
        if fileManager.fileExists(atPath: url.appendingPathComponent(".git").path) { return true }
        if fileManager.fileExists(atPath: url.appendingPathComponent("package.json").path) { return true }
        if fileManager.fileExists(atPath: url.appendingPathComponent("Cargo.toml").path) { return true }
        if fileManager.fileExists(atPath: url.appendingPathComponent("Package.swift").path) { return true }
        if fileManager.fileExists(atPath: url.appendingPathComponent("pyproject.toml").path) { return true }
        if fileManager.fileExists(atPath: url.appendingPathComponent("go.mod").path) { return true }
        return false
    }

    private static func inspectCandidate(at url: URL, fileManager: FileManager, existing: Set<String>, optedOut: Set<String>, defaultAgent: AgentKind = .cursor) -> DiscoveredProject? {
        let path = url.path
        if existing.contains(path) || optedOut.contains(path) { return nil }

        // If it already has .trace memory with recorded events, it's already an active project
        let traceMemory = url.appendingPathComponent(".trace/memory").path
        if fileManager.fileExists(atPath: traceMemory) {
            let files = (try? fileManager.contentsOfDirectory(atPath: traceMemory)) ?? []
            if !files.isEmpty && existing.contains(where: { path.hasPrefix($0) || $0.hasPrefix(path) }) {
                return nil
            }
        }

        var heavyResources: [String] = []
        var totalEstimatedBytes: Int64 = 0

        let heavyPatterns: [(String, Int64)] = [
            ("node_modules", 350 * 1024 * 1024),
            (".next", 250 * 1024 * 1024),
            ("target", 800 * 1024 * 1024),
            ("build", 200 * 1024 * 1024),
            (".build", 400 * 1024 * 1024),
            ("DerivedData", 600 * 1024 * 1024),
            (".venv", 200 * 1024 * 1024),
            ("dist", 50 * 1024 * 1024),
            ("vendor", 150 * 1024 * 1024),
            ("Pods", 200 * 1024 * 1024)
        ]

        // 1. Check top-level heavy items
        for (name, fallbackEstimate) in heavyPatterns {
            let itemURL = url.appendingPathComponent(name)
            if fileManager.fileExists(atPath: itemURL.path) {
                heavyResources.append(name)
                let size = fastDirectorySize(at: itemURL, fileManager: fileManager)
                totalEstimatedBytes += size > 0 ? size : fallbackEstimate
            }
        }

        // 2. Check monorepo packages/sub-apps (e.g. example-web/node_modules, example-mobile/node_modules)
        if let subdirs = try? fileManager.contentsOfDirectory(at: url, includingPropertiesForKeys: [.isDirectoryKey], options: [.skipsHiddenFiles]) {
            for subdir in subdirs {
                var isDir: ObjCBool = false
                guard fileManager.fileExists(atPath: subdir.path, isDirectory: &isDir), isDir.boolValue else { continue }
                let subdirName = subdir.lastPathComponent
                if subdirName == "node_modules" || subdirName.hasPrefix(".") { continue }

                for (name, fallbackEstimate) in heavyPatterns {
                    let subItemURL = subdir.appendingPathComponent(name)
                    if fileManager.fileExists(atPath: subItemURL.path) {
                        let resourceLabel = "\(subdirName)/\(name)"
                        if !heavyResources.contains(resourceLabel) {
                            heavyResources.append(resourceLabel)
                            let size = fastDirectorySize(at: subItemURL, fileManager: fileManager)
                            totalEstimatedBytes += size > 0 ? size : fallbackEstimate
                        }
                    }
                }
            }
        }

        // 3. Fallback: If it's a repository or has coding agents, surface with baseline resource
        if heavyResources.isEmpty {
            let detected = detectAgents(at: url, fileManager: fileManager)
            let isRepo = isRepository(at: url, fileManager: fileManager)
            if !detected.isEmpty || isRepo {
                heavyResources.append("build-cache")
                totalEstimatedBytes = 100 * 1024 * 1024
            } else {
                return nil
            }
        }

        let stack: String
        if fileManager.fileExists(atPath: url.appendingPathComponent("package.json").path) {
            if fileManager.fileExists(atPath: url.appendingPathComponent(".next").path) ||
               fileManager.fileExists(atPath: url.appendingPathComponent("next.config.js").path) ||
               fileManager.fileExists(atPath: url.appendingPathComponent("next.config.mjs").path) ||
               fileManager.fileExists(atPath: url.appendingPathComponent("next.config.ts").path) {
                stack = "Next.js"
            } else if fileManager.fileExists(atPath: url.appendingPathComponent("vite.config.ts").path) ||
                      fileManager.fileExists(atPath: url.appendingPathComponent("vite.config.js").path) {
                stack = "Vite"
            } else {
                stack = "Node.js"
            }
        } else if fileManager.fileExists(atPath: url.appendingPathComponent("Cargo.toml").path) {
            stack = "Rust"
        } else if fileManager.fileExists(atPath: url.appendingPathComponent("Package.swift").path) ||
                   fileManager.fileExists(atPath: url.appendingPathComponent("project.yml").path) {
            stack = "Swift"
        } else if fileManager.fileExists(atPath: url.appendingPathComponent("pyproject.toml").path) ||
                   fileManager.fileExists(atPath: url.appendingPathComponent("requirements.txt").path) ||
                   fileManager.fileExists(atPath: url.appendingPathComponent(".venv").path) {
            stack = "Python"
        } else if fileManager.fileExists(atPath: url.appendingPathComponent("go.mod").path) {
            stack = "Go"
        } else {
            stack = "Project"
        }

        var agents = detectAgents(at: url, fileManager: fileManager)
        if agents.isEmpty {
            agents = [defaultAgent]
        }

        return DiscoveredProject(
            id: path,
            path: path,
            displayName: url.lastPathComponent,
            stack: stack,
            heavyResources: heavyResources,
            estimatedBytes: totalEstimatedBytes,
            detectedAgents: agents,
            isConfiguring: false
        )
    }

    private static func fastDirectorySize(at url: URL, fileManager: FileManager) -> Int64 {
        guard let files = try? fileManager.contentsOfDirectory(at: url, includingPropertiesForKeys: [.fileSizeKey], options: [.skipsHiddenFiles]) else {
            return 0
        }
        var total: Int64 = 0
        for (i, file) in files.enumerated() {
            if i > 60 { break }
            if let attrs = try? fileManager.attributesOfItem(atPath: file.path),
               let size = attrs[.size] as? Int64 {
                total += size
            }
        }
        return total
    }
}
