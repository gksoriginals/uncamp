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
        let selected = Set(store.settings.selectedRoots.map { ProjectDiscovery.canonicalPath($0).lowercased() })
        return store.settings.optedOutProjects
            .map(ProjectDiscovery.canonicalPath)
            .filter { !selected.contains($0.lowercased()) }
            .sorted()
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
                    Text("Used for discovery and basic Trace tasks only. Projects are managed by their own detected coding agents.")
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
                                let key = ProjectDiscovery.canonicalPath(root)
                                return store.settings.optedOutProjects.contains {
                                    ProjectDiscovery.canonicalPath($0).compare(key, options: [.caseInsensitive, .literal]) == .orderedSame
                                }
                            },
                            set: { on in
                                // Persist immediately — same store as Home "Dismiss" on discoveries.
                                _ = store.setOptedOut(root, optedOut: on)
                            }
                        ))
                        .toggleStyle(.checkbox)
                        Button("Remove") {
                            store.removeSelectedRoot(root)
                        }
                        .foregroundStyle(TraceColor.critical)
                    }
                }
                Button {
                    model.addProjectFolders()
                } label: {
                    Label("Add folder…", systemImage: "folder.badge.plus")
                }
                Text("Categories: \(store.settings.categories.joined(separator: ", "))")
                    .font(.caption)
                    .foregroundStyle(TraceColor.textSecondary)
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
                                _ = store.setOptedOut(path, optedOut: false)
                                Task { await model.scanForProjects() }
                            }
                        }
                    }
                }
            }

            Section("Guardrails & retention") {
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
                Stepper(
                    "Memory retention: \(store.settings.memoryRetentionDays) days",
                    value: Binding(
                        get: { store.settings.memoryRetentionDays },
                        set: { store.settings.memoryRetentionDays = $0; staged = true }
                    ),
                    in: 7...365
                )
            }

            Section("Notifications") {
                Toggle("Decide-later notifications", isOn: Binding(
                    get: { store.settings.notificationsDecideLater },
                    set: { store.settings.notificationsDecideLater = $0; staged = true }
                ))
                Toggle("Background review while app running", isOn: Binding(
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
        store.skillsOptIn.save()
        // Normalize opt-out paths so discovery matching stays stable across relaunch.
        store.settings.optedOutProjects = Array(Set(store.settings.optedOutProjects.map(ProjectDiscovery.canonicalPath))).sorted()
        try? store.database.saveSettings(store.settings)
        do {
            let firstRoot = store.settings.selectedRoots.first
            let opted = firstRoot.map { ProjectDiscovery.canonicalPath($0) }
            let project: String?
            if let opted, store.settings.optedOutProjects.contains(where: {
                ProjectDiscovery.canonicalPath($0).compare(opted, options: [.caseInsensitive, .literal]) == .orderedSame
            }) {
                project = nil
            } else {
                project = firstRoot
            }
            let enabled = store.settings.enabledAgents.compactMap(AgentKind.init(rawValue:))
            _ = try SkillInstaller.install(optIn: store.skillsOptIn, enabledAgents: enabled, projectPath: project)
        } catch {
            probeMessage = error.localizedDescription
        }
        model.background.restart()
        staged = false
        store.refresh()
        Task { await model.scanForProjects() }
    }
}
