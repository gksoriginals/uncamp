import SwiftUI

/// S14 Settings — Agents, project scope and privacy. No budget fields.
struct SettingsView: View {
    @ObservedObject var model: AppModel
    @State private var staged = false
    @State private var detecting = false
    @State private var probeMessage = ""
    @State private var cursorStatus: AgentAuthStatus = .unknown
    @State private var codexStatus: AgentAuthStatus = .unknown
    @State private var cursorVersion: String?
    @State private var codexVersion: String?

    private var store: TraceStore { model.store }

    private var enabledAgents: [AgentKind] {
        let saved = store.settings.enabledAgents.compactMap(AgentKind.init(rawValue:))
        let set = Set(saved.isEmpty ? AgentKind.allCases : saved)
        return set.sorted { $0.rawValue < $1.rawValue }
    }

    /// Opt-outs that are not selected roots — typically Home "Dismiss" on unconfigured cards.
    private var dismissedDiscoveries: [String] {
        let response = try? TraceCLIClient().scanProjects()
        return (response?.object["dismissed"] as? [String] ?? []).sorted()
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

                VStack(alignment: .leading, spacing: 6) {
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
                    Text("Used for Trace-initiated agent sessions and optional background review. Project wiring follows each project's selected agents.")
                        .font(.caption)
                        .foregroundStyle(TraceColor.textSecondary)
                }
            } header: {
                Text("Agents & skills")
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
                                model.setProjectOptOut(root, optedOut: on)
                            }
                        ))
                        .toggleStyle(.checkbox)
                        Button("Remove") {
                            model.removeProjectRoot(root)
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
                    Text(model.discoveredProjects.isEmpty
                        ? "Discover projects not configured in Trace."
                        : "Choose which discovered projects Trace should manage.")
                        .font(.caption)
                        .foregroundStyle(TraceColor.textSecondary)
                    Spacer(minLength: 8)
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

            if !dismissedDiscoveries.isEmpty {
                Section("Dismissed discoveries") {
                    Text("Hidden from Unconfigured until restored or configured.")
                        .font(.caption)
                        .foregroundStyle(TraceColor.textSecondary)
                    ForEach(dismissedDiscoveries, id: \.self) { path in
                        HStack {
                            Text(path).font(.caption.monospaced()).lineLimit(1).truncationMode(.middle)
                            Spacer()
                            Button("Restore") {
                                model.restoreDiscovery(path: path)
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

            Section("Background review") {
                Toggle("Hourly review while Trace is open", isOn: Binding(
                    get: { store.settings.backgroundReviewEnabled },
                    set: { store.settings.backgroundReviewEnabled = $0; staged = true }
                ))
            }

            Section("Privacy") {
                Text("Trace never scrapes credential files. Invoking Cursor or Codex may send minimized scope to that provider. Local memory stays on this Mac.")
                    .font(.caption)
                    .foregroundStyle(TraceColor.textSecondary)
            }

        }
        .formStyle(.grouped)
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
                    Button("Apply") { applyStaged() }
                        .buttonStyle(.borderedProminent)
                }
                .padding(TraceSpace.md)
                .background(TraceColor.surface)
            }
        }
        .task { await refreshProbe(enableNew: false) }
    }

    @ViewBuilder
    private func agentSkillsBlock(_ kind: AgentKind) -> some View {
        let status = kind == .cursor ? cursorStatus : codexStatus
        let version = kind == .cursor ? cursorVersion : codexVersion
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
                        model.dismissDiscoveredProject(project)
                    }
                    .buttonStyle(.plain)
                    .foregroundStyle(TraceColor.textSecondary)
                    Spacer()
                    Button {
                        withAnimation(.spring(response: 0.28, dampingFraction: 0.85)) {
                            model.configuringProject = project
                        }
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

        guard enableNew else { return }

        var enabled = Set(store.settings.enabledAgents.compactMap(AgentKind.init(rawValue:)))
        if enabled.isEmpty { enabled = Set(AgentKind.allCases) }
        var added: [String] = []
        if result.cursor.1 != .unsupported, enabled.insert(.cursor).inserted {
            added.append("Cursor")
        }
        if result.codex.1 != .unsupported, enabled.insert(.codex).inserted {
            added.append("Codex")
        }
        // Keep agents that are already enabled even if temporarily unsupported.
        store.settings.enabledAgents = enabled.map(\.rawValue).sorted()
        if added.isEmpty {
            let found = [result.cursor.1 != .unsupported ? "Cursor" : nil, result.codex.1 != .unsupported ? "Codex" : nil]
                .compactMap { $0 }
            probeMessage = found.isEmpty
                ? "No new CLI found. Install Cursor or Codex, then try again."
                : "Already added: \(found.joined(separator: ", "))."
        } else {
            probeMessage = "Added \(added.joined(separator: ", ")). Opt in skills above, then Apply."
            staged = true
        }
    }

    private func applyStaged() {
        // Normalize opt-out paths so discovery matching stays stable across relaunch.
        store.settings.optedOutProjects = Array(Set(store.settings.optedOutProjects.map {
            URL(fileURLWithPath: $0).standardizedFileURL.resolvingSymlinksInPath().path
        })).sorted()
        do {
            let cli = TraceCLIClient()
            _ = try cli.appPreference("project_roots", value: store.settings.selectedRoots)
            _ = try cli.appPreference("opted_out_projects", value: store.settings.optedOutProjects)
            _ = try cli.appPreference("preferred_agent", value: store.settings.preferredAgent)
            _ = try cli.appPreference("enabled_agents", value: store.settings.enabledAgents)
            _ = try cli.appPreference("never_touch", value: store.settings.neverTouch)
            _ = try cli.appPreference("background_review_enabled", value: store.settings.backgroundReviewEnabled)
            _ = try cli.appPreference("skills_by_agent", value: store.skillsOptIn.agents)
            for agent in enabledAgents {
                let skills = store.skillsOptIn[agent].skillDirectoryNames
                _ = try cli.runJSON(["init", "--host", agent.rawValue, "--skills", skills.joined(separator: ","), "--json"], timeout: 120)
            }
        } catch {
            probeMessage = error.localizedDescription
        }
        model.background.restart()
        staged = false
        store.refresh()
        Task { await model.scanForProjects() }
    }
}
