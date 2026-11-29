import SwiftUI

/// S14 Settings — Agents, project scope and privacy. No budget fields.
struct SettingsView: View {
    @ObservedObject var model: AppModel
    @State private var staged = false
    @State private var detecting = false
    @State private var isApplying = false
    @State private var probeMessage = ""
    @State private var cursorStatus: AgentAuthStatus = .unknown
    @State private var codexStatus: AgentAuthStatus = .unknown
    @State private var claudeStatus: AgentAuthStatus = .unknown
    @State private var cursorVersion: String?
    @State private var codexVersion: String?
    @State private var claudeVersion: String?

    private var store: TraceStore { model.store }

    private var enabledAgents: [AgentKind] {
        let saved = store.settings.enabledAgents.compactMap(AgentKind.init(rawValue:))
        let set = Set(saved.isEmpty ? Array(AgentKind.traceMCPHosts) : saved)
        return set.sorted { $0.rawValue < $1.rawValue }
    }

    var body: some View {
        Form {
            Section("Appearance") {
                Picker("Theme", selection: Binding(
                    get: { model.appearanceMode },
                    set: { model.appearanceMode = $0 }
                )) {
                    ForEach(AppearanceMode.allCases) { mode in
                        Text(mode.title).tag(mode)
                    }
                }
                .pickerStyle(.segmented)
            }

            Section {
                ForEach(enabledAgents) { kind in
                    agentSkillsBlock(kind)
                }

                HStack {
                    if !probeMessage.isEmpty {
                        Text(probeMessage).font(.caption).foregroundStyle(TraceColor.textSecondary)
                    }
                    Spacer()
                    Button {
                        Task { await addAgent() }
                    } label: {
                        Label(detecting ? "Detecting…" : "Add agent", systemImage: "plus")
                    }
                    .disabled(detecting)
                }

                Picker("Default coding agent", selection: Binding(
                    get: { AgentKind(rawValue: store.settings.preferredAgent) ?? .cursor },
                    set: { store.settings.preferredAgent = $0.rawValue; staged = true }
                )) {
                    ForEach(enabledAgents) { agent in
                        HStack(spacing: 8) {
                            CodingAgentLogoView(agent: agent, size: 14)
                            Text(agent.title)
                        }
                        .tag(agent)
                    }
                }
            } header: {
                Text("Agents & skills")
            }

            Section("Agent integration") {
                HStack {
                Text("Trace MCP and skill")
                        .font(TraceType.bodyMedium)
                    Spacer()
                    if let status = model.tracectlStatusMessage {
                        Text(status)
                            .font(TraceType.caption)
                            .foregroundStyle(TraceColor.textSecondary)
                    } else {
                        Text(model.isTracectlInstalled ? "Installed" : "Not installed")
                            .font(TraceType.caption)
                            .foregroundStyle(model.isTracectlInstalled ? TraceColor.safe : TraceColor.review)
                    }
                    Button(model.isInstallingTracectl ? "Installing…" : (model.isTracectlInstalled ? "Reinstall" : "Install")) {
                        Task { await model.installTracectl() }
                    }
                    .disabled(model.isInstallingTracectl)
                }
            }

            Section("Projects & scope") {
                ForEach(store.settings.selectedRoots, id: \.self) { root in
                    HStack {
                        Text(root).font(.caption.monospaced())
                        Spacer()
                        Toggle("Opt out", isOn: Binding(
                            get: {
                                let key = URL(fileURLWithPath: root).standardizedFileURL.path
                                return store.settings.optedOutProjects.contains {
                                    URL(fileURLWithPath: $0).standardizedFileURL.path.compare(key, options: [.caseInsensitive, .literal]) == .orderedSame
                                }
                            },
                            set: { on in
                                // Persist immediately — same store as Home "Dismiss" on discoveries.
                                Task { await model.setProjectOptOut(root, optedOut: on) }
                            }
                        ))
                        .toggleStyle(.checkbox)
                        Button("Remove") {
                            Task { await model.removeProjectRoot(root) }
                        }
                        .foregroundStyle(TraceColor.critical)
                    }
                }
                Button {
                    model.addProjectFolders()
                } label: {
                    Label("Add folder…", systemImage: "folder.badge.plus")
                }
            }

            Section {
                HStack {
                    Spacer()
                    Button {
                        Task { await model.scanForProjects() }
                    } label: {
                        Label(model.isScanningForProjects ? "Scanning…" : "Refresh", systemImage: "arrow.clockwise")
                    }
                    .disabled(model.isScanningForProjects)
                }

                if model.discoveredProjects.isEmpty {
                    Text("No unconfigured projects found.")
                        .font(TraceType.body)
                        .foregroundStyle(TraceColor.textSecondary)
                        .padding(.vertical, 4)
                } else {
                    ForEach(model.discoveredProjects) { project in
                        DiscoveredProjectSettingsRow(project: project, model: model)
                    }
                }
            } header: {
                Text("Unconfigured projects (\(model.discoveredProjects.count))")
            }

            if !model.dismissedDiscoveries.isEmpty {
                Section("Dismissed discoveries") {
                    ForEach(model.dismissedDiscoveries, id: \.self) { path in
                        HStack {
                            Text(path).font(.caption.monospaced()).lineLimit(1).truncationMode(.middle)
                            Spacer()
                            Button("Restore") {
                                Task { await model.restoreDiscovery(path: path) }
                            }
                        }
                    }
                }
            }

            Section("Guardrails") {
                Text("Never touch these paths")
                    .font(TraceType.bodyMedium)
                TextEditor(text: Binding(
                    get: { store.settings.neverTouch.joined(separator: "\n") },
                    set: {
                        store.settings.neverTouch = $0.split(separator: "\n").map(String.init).filter { !$0.isEmpty }
                        staged = true
                    }
                ))
                .accessibilityLabel("Never touch paths, one per line")
                .font(.system(.body, design: .monospaced))
                .frame(minHeight: 80)
                .scrollIndicators(.never)
            }

            Section("Privacy") {
                Text("Trace never scrapes credential files. Invoking Cursor or Codex may send minimized scope to that provider. Local memory stays on this Mac.")
                    .font(.caption)
                    .foregroundStyle(TraceColor.textSecondary)
            }

        }
        .formStyle(.grouped)
        .disabled(isApplying)
        .scrollIndicators(.never)
        .preferredColorScheme(model.appearanceMode.colorScheme)
        .scrollContentBackground(.hidden)
        .tint(TraceColor.brand)
        .background(TraceAmbientBackground())
        .safeAreaInset(edge: .bottom, spacing: 0) {
            if staged {
                HStack {
                    Text("Unapplied changes")
                        .font(TraceType.meta)
                        .foregroundStyle(TraceColor.textSecondary)
                    Spacer()
                    Button(isApplying ? "Applying…" : "Apply") {
                        Task { await applyStaged() }
                    }
                        .buttonStyle(.borderedProminent)
                        .disabled(isApplying)
                }
                .padding(TraceSpace.md)
                .background(TraceColor.surface)
            }
        }
        .task {
            await model.scanForProjects()
            await refreshProbe(enableNew: false)
        }
    }

    @ViewBuilder
    private func agentSkillsBlock(_ kind: AgentKind) -> some View {
        let status: AgentAuthStatus = switch kind {
        case .cursor: cursorStatus
        case .codex: codexStatus
        case .claude: claudeStatus
        default: .unsupported
        }
        let version: String? = switch kind {
        case .cursor: cursorVersion
        case .codex: codexVersion
        case .claude: claudeVersion
        default: nil
        }
        VStack(alignment: .leading, spacing: 8) {
            HStack {
                Text(kind.title).fontWeight(.semibold)
                Spacer()
                Text(statusLabel(status))
                    .font(.caption.weight(.medium))
                    .foregroundStyle(statusColor(status))
            }
            Text(version.map { "CLI \($0) · \(kind == .cursor ? "ACP" : "app-server")" } ?? "\(kind == .cursor ? "ACP" : "app-server")")
                .font(.caption)
                .foregroundStyle(TraceColor.textSecondary)
            Toggle("Hygienic setup", isOn: skillBinding(kind, \.hygienicSetup))
            Toggle("Session-end cleanup", isOn: skillBinding(kind, \.sessionEnd))
            Toggle("Memory writer", isOn: skillBinding(kind, \.memoryWriter))
        }
        .padding(.vertical, 4)
    }

    private struct DiscoveredProjectSettingsRow: View {
        let project: DiscoveredProject
        @ObservedObject var model: AppModel

        var body: some View {
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) {
                    Text(project.displayName)
                        .font(TraceType.bodyMedium)
                        .lineLimit(1)
                    Text(project.stack)
                        .font(TraceType.meta)
                        .foregroundStyle(TraceColor.brand)
                    AgentLogosRow(agents: project.detectedAgents, size: 14)
                    Spacer(minLength: 0)
                }
                Text(project.path)
                    .font(TraceType.meta.monospaced())
                    .foregroundStyle(TraceColor.textSecondary)
                    .lineLimit(1)
                    .truncationMode(.middle)
                HStack {
                    Button("Dismiss") {
                        Task { await model.dismissDiscoveredProject(project) }
                    }
                    .buttonStyle(.plain)
                    .foregroundStyle(TraceColor.textSecondary)
                    Spacer()
                    Button {
                        Task { _ = await model.configureDiscoveredProject(project) }
                    } label: {
                        Label(project.isConfiguring ? "Configuring…" : "Configure Trace…", systemImage: "plus.circle")
                    }
                    .disabled(project.isConfiguring)
                }
            }
            .padding(.vertical, 6)
        }
    }

    private func skillBinding(_ kind: AgentKind, _ keyPath: WritableKeyPath<AgentSkillsOptIn, Bool>) -> Binding<Bool> {
        Binding(
            get: { store.skillsOptIn[kind][keyPath: keyPath] },
            set: { newValue in
                var opt = store.skillsOptIn
                var agent = opt[kind]
                agent[keyPath: keyPath] = newValue
                opt[kind] = agent
                store.skillsOptIn = opt
                staged = true
            }
        )
    }

    private func statusLabel(_ status: AgentAuthStatus) -> String {
        switch status {
        case .ready: return "App session ready"
        case .unknown: return "Sign-in unknown"
        case .unsupported: return "CLI not found"
        case .termsUnmet: return "Terms unmet"
        }
    }

    private func statusColor(_ status: AgentAuthStatus) -> Color {
        switch status {
        case .ready: return TraceColor.safe
        case .unknown: return TraceColor.review
        case .unsupported, .termsUnmet: return TraceColor.critical
        }
    }

    private func addAgent() async {
        await refreshProbe(enableNew: true)
    }

    private func refreshProbe(enableNew: Bool) async {
        detecting = true
        defer { detecting = false }
        let result = await AgentProbe.probeAll()
        cursorVersion = result.cursor.0
        cursorStatus = result.cursor.1
        codexVersion = result.codex.0
        codexStatus = result.codex.1
        claudeVersion = result.claude.0
        claudeStatus = result.claude.1

        guard enableNew else { return }

        var enabled = Set(store.settings.enabledAgents.compactMap(AgentKind.init(rawValue:)))
        if enabled.isEmpty { enabled = [] }
        var added: [String] = []
        if result.cursor.1 != .unsupported, enabled.insert(.cursor).inserted {
            added.append("Cursor")
        }
        if result.codex.1 != .unsupported, enabled.insert(.codex).inserted {
            added.append("Codex")
        }
        if result.claude.1 != .unsupported, enabled.insert(.claude).inserted {
            added.append("Claude Code")
        }
        // Keep agents that are already enabled even if temporarily unsupported.
        store.settings.enabledAgents = enabled.map(\.rawValue).sorted()
        if added.isEmpty {
            let found = [result.cursor.1 != .unsupported ? "Cursor" : nil,
                         result.codex.1 != .unsupported ? "Codex" : nil,
                         result.claude.1 != .unsupported ? "Claude Code" : nil]
                .compactMap { $0 }
            probeMessage = found.isEmpty
                ? "No supported coding agent found. Install Codex, Cursor, or Claude Code, then try again."
                : "Already added: \(found.joined(separator: ", "))."
        } else {
            probeMessage = "Added \(added.joined(separator: ", ")). Opt in skills above, then Apply."
            staged = true
        }
    }

    private func applyStaged() async {
        isApplying = true
        defer { isApplying = false }
        // Normalize opt-out paths so discovery matching stays stable across relaunch.
        store.settings.optedOutProjects = Array(Set(store.settings.optedOutProjects.map {
            URL(fileURLWithPath: $0).standardizedFileURL.resolvingSymlinksInPath().path
        })).sorted()
        do {
            let cli = TraceCLIClient()
            _ = try await cli.appPreference("project_roots", value: store.settings.selectedRoots)
            _ = try await cli.appPreference("opted_out_projects", value: store.settings.optedOutProjects)
            _ = try await cli.appPreference("preferred_agent", value: store.settings.preferredAgent)
            _ = try await cli.appPreference("enabled_agents", value: store.settings.enabledAgents)
            _ = try await cli.appPreference("never_touch", value: store.settings.neverTouch)
            _ = try await cli.appPreference("skills_by_agent", value: store.skillsOptIn.agents)
            for agent in enabledAgents {
                    let skills = ["trace"] + store.skillsOptIn[agent].skillDirectoryNames
                _ = try await cli.runJSON(["init", "--host", agent.rawValue, "--skills", skills.joined(separator: ","), "--json"], timeout: 120)
            }
        } catch {
            probeMessage = error.localizedDescription
            return
        }
        staged = false
        await store.refresh()
        Task { await model.scanForProjects() }
    }
}
