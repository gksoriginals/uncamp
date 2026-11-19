import Foundation

enum SkillInstaller {
    /// Install opted-in skills per agent host. Skips hosts with no skills checked.
    /// When `enabledAgents` is non-empty, only those hosts are considered (Setup/Settings selection).
    @discardableResult
    static func install(optIn: SkillsOptIn, enabledAgents: [AgentKind] = [], projectPath: String?) throws -> String {
        var outputs: [String] = []
        var installedAny = false
        let hosts = enabledAgents.isEmpty ? AgentKind.allCases : enabledAgents
        for kind in hosts {
            let skills = optIn[kind]
            guard skills.anyEnabled else { continue }
            let text = try install(
                host: kind,
                skills: skills.skillDirectoryNames + ["trace"],
                projectPath: installedAny ? nil : projectPath
            )
            outputs.append(text)
            installedAny = true
        }
        if !installedAny {
            return "No skills opted in for any agent."
        }
        return outputs.joined(separator: "\n")
    }

    @discardableResult
    static func install(projectPath: String?) throws -> String {
        try install(optIn: SkillsOptIn(), enabledAgents: [], projectPath: projectPath)
    }

    /// Configures Trace skills, rules, and hooks specifically for the detected coding agents of a project.
    /// - Parameter installMode: `local` skips tracked AGENTS.md/CLAUDE.md/rules; `standard` writes them.
    @discardableResult
    static func installForProject(
        at projectPath: String,
        agents: [AgentKind],
        installMode: String = "local"
    ) throws -> String {
        let repoSkills = locateSkillsRoot()
        guard let repoSkills else { return "" }
        let script = repoSkills.appendingPathComponent("install.sh")
        var outputs: [String] = []

        let targetAgents = agents.isEmpty ? [AgentKind.cursor] : agents
        let mode = (installMode == "standard") ? "standard" : "local"

        for agent in targetAgents {
            let proc = Process()
            proc.executableURL = URL(fileURLWithPath: "/bin/bash")
            proc.arguments = [
                script.path,
                "--host", agent.rawValue,
                "--skills", "hygienic-setup,session-end-cleanup,memory-writer,trace",
                "--mode", mode,
                "--project", projectPath
            ]
            let pipe = Pipe()
            proc.standardOutput = pipe
            proc.standardError = pipe
            try? proc.run()
            proc.waitUntilExit()
            let data = pipe.fileHandleForReading.readDataToEndOfFile()
            let text = String(data: data, encoding: .utf8) ?? ""
            outputs.append(text)
        }
        return outputs.joined(separator: "\n")
    }

    /// Unwires Trace rules and hooks from a project repository upon unconfiguring.
    /// Preserves prior recorded memories in .trace/memory/.
    @discardableResult
    static func unwireProject(at projectPath: String) throws -> String {
        let repoSkills = locateSkillsRoot()
        guard let repoSkills else { return "" }
        let script = repoSkills.appendingPathComponent("install_project.py")
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
        proc.arguments = [script.path, "--uninstall", "--project", projectPath]
        let pipe = Pipe()
        proc.standardOutput = pipe
        proc.standardError = pipe
        try? proc.run()
        proc.waitUntilExit()
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        return String(data: data, encoding: .utf8) ?? ""
    }

    private static func install(host: AgentKind, skills: [String], projectPath: String?) throws -> String {
        let repoSkills = locateSkillsRoot()
        guard let repoSkills else {
            throw NSError(domain: "Trace", code: 1, userInfo: [
                NSLocalizedDescriptionKey: "Could not find skills/ next to the app or via ~/.trace/skills_source.txt",
            ])
        }
        let script = repoSkills.appendingPathComponent("install.sh")
        var args = [script.path, "--host", host.rawValue, "--skills", skills.joined(separator: ",")]
        if let projectPath, !projectPath.isEmpty {
            args += ["--project", projectPath]
        }
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: "/bin/bash")
        proc.arguments = args
        let pipe = Pipe()
        proc.standardOutput = pipe
        proc.standardError = pipe
        try proc.run()
        proc.waitUntilExit()
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        let text = String(data: data, encoding: .utf8) ?? ""
        if proc.terminationStatus != 0 {
            throw NSError(domain: "Trace", code: Int(proc.terminationStatus), userInfo: [
                NSLocalizedDescriptionKey: text.isEmpty ? "install.sh failed" : text,
            ])
        }
        return text
    }

    private static func locateSkillsRoot() -> URL? {
        if let recorded = try? String(contentsOfFile: NSHomeDirectory() + "/.trace/skills_source.txt", encoding: .utf8)
            .trimmingCharacters(in: .whitespacesAndNewlines),
           !recorded.isEmpty,
           FileManager.default.fileExists(atPath: recorded + "/install.sh") {
            return URL(fileURLWithPath: recorded)
        }
        let bundle = Bundle.main.bundleURL
        let candidates = [
            bundle.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
                .appendingPathComponent("skills"),
            URL(fileURLWithPath: FileManager.default.currentDirectoryPath).appendingPathComponent("skills"),
            URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent("projects/trace/skills"),
        ]
        return candidates.first { FileManager.default.fileExists(atPath: $0.appendingPathComponent("install.sh").path) }
    }
}
