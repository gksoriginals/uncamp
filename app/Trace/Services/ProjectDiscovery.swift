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
            var seenRootPaths = Set<String>()

            func addRoot(_ url: URL) {
                let canonical = url.standardizedFileURL.resolvingSymlinksInPath()
                guard fileManager.fileExists(atPath: canonical.path) else { return }
                let key = canonical.path.lowercased()
                if !seenRootPaths.contains(key) {
                    seenRootPaths.insert(key)
                    searchRoots.append(canonical)
                }
            }

            for root in selectedRoots {
                addRoot(URL(fileURLWithPath: root, isDirectory: true))
            }

            // Developer roots
            let home = fileManager.homeDirectoryForCurrentUser
            let candidateNames = ["projects", "code", "Developer", "src", "git", "Workspace"]
            for name in candidateNames {
                addRoot(home.appendingPathComponent(name, isDirectory: true))
            }

            var discovered: [DiscoveredProject] = []
            var scannedPaths = Set<String>()

            for searchRoot in searchRoots {
                guard fileManager.fileExists(atPath: searchRoot.path) else { continue }

                // Find repositories recursively up to depth 3
                let repos = Self.findRepositories(under: searchRoot, maxDepth: 3, fileManager: fileManager)
                for repo in repos {
                    let canonicalPath = repo.standardizedFileURL.resolvingSymlinksInPath().path
                    if scannedPaths.contains(canonicalPath.lowercased()) { continue }
                    scannedPaths.insert(canonicalPath.lowercased())

                    if let project = Self.inspectCandidate(at: repo, fileManager: fileManager,
                                                           existing: existingProjectRoots, optedOut: optedOut,
                                                           defaultAgent: defaultAgent) {
                        discovered.append(project)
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
        let canonical = url.standardizedFileURL.resolvingSymlinksInPath()
        let path = canonical.path

        // Check if path or canonical path is already tracked or opted out
        if existing.contains(path) || optedOut.contains(path) { return nil }
        if existing.contains(where: { path.hasPrefix($0) || $0.hasPrefix(path) }) { return nil }

        // If it already has .trace memory with recorded events, it's already an active project
        let traceMemory = canonical.appendingPathComponent(".trace/memory").path
        if fileManager.fileExists(atPath: traceMemory) {
            let files = (try? fileManager.contentsOfDirectory(atPath: traceMemory)) ?? []
            if !files.isEmpty {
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
            let itemURL = canonical.appendingPathComponent(name)
            if fileManager.fileExists(atPath: itemURL.path) {
                heavyResources.append(name)
                totalEstimatedBytes += fallbackEstimate
            }
        }

        // 2. Check monorepo packages/sub-apps (e.g. example-web/node_modules, example-mobile/node_modules)
        if let subdirs = try? fileManager.contentsOfDirectory(at: canonical, includingPropertiesForKeys: [.isDirectoryKey], options: [.skipsHiddenFiles]) {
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
                            totalEstimatedBytes += fallbackEstimate
                        }
                    }
                }
            }
        }

        // Only surface projects that actually produce noticeable storage
        guard !heavyResources.isEmpty else { return nil }

        let stack: String
        if fileManager.fileExists(atPath: canonical.appendingPathComponent("package.json").path) {
            if fileManager.fileExists(atPath: canonical.appendingPathComponent(".next").path) ||
               fileManager.fileExists(atPath: canonical.appendingPathComponent("next.config.js").path) ||
               fileManager.fileExists(atPath: canonical.appendingPathComponent("next.config.mjs").path) ||
               fileManager.fileExists(atPath: canonical.appendingPathComponent("next.config.ts").path) {
                stack = "Next.js"
            } else if fileManager.fileExists(atPath: canonical.appendingPathComponent("vite.config.ts").path) ||
                      fileManager.fileExists(atPath: canonical.appendingPathComponent("vite.config.js").path) {
                stack = "Vite"
            } else {
                stack = "Node.js"
            }
        } else if fileManager.fileExists(atPath: canonical.appendingPathComponent("Cargo.toml").path) {
            stack = "Rust"
        } else if fileManager.fileExists(atPath: canonical.appendingPathComponent("Package.swift").path) ||
                   fileManager.fileExists(atPath: canonical.appendingPathComponent("project.yml").path) {
            stack = "Swift"
        } else if fileManager.fileExists(atPath: canonical.appendingPathComponent("pyproject.toml").path) ||
                   fileManager.fileExists(atPath: canonical.appendingPathComponent("requirements.txt").path) ||
                   fileManager.fileExists(atPath: canonical.appendingPathComponent(".venv").path) {
            stack = "Python"
        } else if fileManager.fileExists(atPath: canonical.appendingPathComponent("go.mod").path) {
            stack = "Go"
        } else {
            stack = "Project"
        }

        var agents = detectAgents(at: canonical, fileManager: fileManager)
        if agents.isEmpty {
            agents = [defaultAgent]
        }

        return DiscoveredProject(
            id: path,
            path: path,
            displayName: canonical.lastPathComponent,
            stack: stack,
            heavyResources: heavyResources,
            estimatedBytes: totalEstimatedBytes,
            detectedAgents: agents,
            isConfiguring: false
        )
    }
}
