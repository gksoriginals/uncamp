import SwiftUI
import AppKit

/// Full PRD/design Setup S1–S4.
struct SetupView: View {
    @ObservedObject var model: AppModel
    @State private var detecting = false
    @State private var copiedProjectPrompt = false

    private var draft: Binding<SetupDraft> { $model.setupDraft }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: TraceSpace.xl) {
                header
                stepRail
                stepBody
                navButtons
            }
            .tracePageColumn(maxWidth: .infinity)
        }
        .disabled(model.isFinishingSetup)
        .safeAreaInset(edge: .top, spacing: 0) {
            // Match AppChrome: room for traffic lights in the unified title bar.
            Color.clear.frame(height: TraceSpace.md)
        }
        .scrollIndicators(.never)
        .background(TraceAmbientBackground())
        .task { await redetect() }
    }

    private var header: some View {
        TraceScreenHeader(
            title: "Setup Trace"
        )
    }

    private static let checklistTitles = ["Agents & skills", "Projects & scope", "Guardrails", "Save & Start"]

    /// Vertical checklist instead of a horizontal numbered strip.
    private var stepRail: some View {
        VStack(alignment: .leading, spacing: 6) {
            ForEach(Array(Self.checklistTitles.enumerated()), id: \.offset) { i, title in
                Button {
                    draft.wrappedValue.step = i
                } label: {
                    HStack(spacing: 10) {
                        Image(systemName: checklistSymbol(for: i))
                            .font(.system(size: 14, weight: .semibold))
                            .foregroundStyle(checklistTint(for: i))
                            .frame(width: 18, alignment: .center)
                        Text(title)
                            .font(.system(size: 13, weight: i == draft.wrappedValue.step ? .semibold : .regular))
                            .foregroundStyle(i == draft.wrappedValue.step ? TraceColor.textPrimary : TraceColor.textSecondary)
                        Spacer(minLength: 0)
                    }
                    .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(title)
                .accessibilityValue(i < draft.wrappedValue.step ? "Done" : i == draft.wrappedValue.step ? "Current" : "Upcoming")
            }
        }
        .padding(.vertical, TraceSpace.sm)
        .padding(.horizontal, TraceSpace.md)
        .background(TraceGlassCard(radius: 10))
    }

    private func checklistSymbol(for index: Int) -> String {
        if index < draft.wrappedValue.step { return "checkmark.circle.fill" }
        if index == draft.wrappedValue.step { return "circle.inset.filled" }
        return "circle"
    }

    private func checklistTint(for index: Int) -> Color {
        if index < draft.wrappedValue.step { return TraceColor.brand }
        if index == draft.wrappedValue.step { return TraceColor.brand.opacity(0.85) }
        return TraceColor.textSecondary.opacity(0.55)
    }

    @ViewBuilder
    private var stepBody: some View {
        switch draft.wrappedValue.step {
        case 0: stepAgents
        case 1: stepProjects
        case 2: stepGuardrails
        default: stepSave
        }
    }

    private var stepAgents: some View {
        VStack(alignment: .leading, spacing: 16) {
            HStack(alignment: .center) {
                Text("Agents & skills")
                    .font(.system(size: 20, weight: .semibold))
                    .foregroundStyle(TraceColor.textPrimary)
                Spacer()
                Button {
                    Task { await redetect() }
                } label: {
                    Label(detecting ? "Detecting…" : "Re-detect", systemImage: "arrow.clockwise")
                }
                .buttonStyle(.bordered)
                .disabled(detecting)
            }

            HStack(spacing: TraceSpace.md) {
                VStack(alignment: .leading, spacing: 3) {
                    Text("Trace for your coding agents")
                        .font(TraceType.bodyMedium)
                        .foregroundStyle(TraceColor.textPrimary)
                    Text("Trace includes its installer. This connects MCP and installs `/trace` plus the workflows you select.")
                        .font(TraceType.caption)
                        .foregroundStyle(TraceColor.textSecondary)
                }
                Text(model.tracectlStatusMessage ?? (model.isTracectlInstalled ? "Installer ready" : "Setup needed"))
                    .font(TraceType.caption)
                    .foregroundStyle(model.isTracectlInstalled ? TraceColor.safe : TraceColor.review)
                Spacer()
                Button(model.isInstallingTracectl ? "Installing…" : "Install / repair selected agents") {
                    Task {
                        await model.installTracectl()
                        await redetect()
                    }
                }
                .buttonStyle(.bordered)
                .disabled(model.isInstallingTracectl)
            }
            .traceCard()

            Text("Select the agents you use, install Trace once, then restart those agents. In an agent session, use `/trace` to set up, review, or remove Trace for the current project. This app remains the place to view insights and manage your project list.")
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textSecondary)
                .fixedSize(horizontal: false, vertical: true)
                .traceCard(elevated: true)

            let agents = draft.wrappedValue.enabledAgents.sorted { $0.rawValue < $1.rawValue }
            if agents.isEmpty {
                Text("No supported coding agent detected. Install and sign in to Codex, Cursor, or Claude Code, then choose Re-detect.")
                    .font(.caption)
                    .foregroundStyle(TraceColor.textSecondary)
                    .traceCard(elevated: true)
            } else {
                HStack(alignment: .top, spacing: 16) {
                    ForEach(agents) { kind in
                        agentCard(kind)
                    }
                }
            }

            if !agents.isEmpty {
                VStack(alignment: .leading, spacing: 6) {
                    Text("Agent for Trace sessions")
                        .font(TraceType.caption)
                        .foregroundStyle(TraceColor.textSecondary)
                    Picker("", selection: draft.preferredAgent) {
                        ForEach(agents) { Text($0.title).tag($0) }
                    }
                    .pickerStyle(.segmented)
                    .labelsHidden()
                }
            }
        }
    }

    private func agentCard(_ kind: AgentKind) -> some View {
        let skills = Binding(
            get: { draft.wrappedValue.skillsByAgent[kind] ?? AgentSkillsOptIn() },
            set: { draft.wrappedValue.skillsByAgent[kind] = $0 }
        )
        return VStack(alignment: .leading, spacing: 10) {
            Button {
                draft.wrappedValue.preferredAgent = kind
            } label: {
                HStack {
                    AgentBadge(kind: kind)
                    Spacer(minLength: TraceSpace.sm)
                    if draft.wrappedValue.preferredAgent == kind {
                        Image(systemName: "checkmark.circle.fill")
                            .foregroundStyle(TraceColor.brand)
                    }
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("\(kind.title), app run agent")
            .accessibilityValue(draft.wrappedValue.preferredAgent == kind ? "Selected" : "Not selected")

            statusPill(draft.wrappedValue.status(for: kind))
            Text(draft.wrappedValue.version(for: kind).map { "CLI \($0)" } ?? "Version unknown")
                .font(.caption.monospaced())
                .foregroundStyle(TraceColor.textSecondary)
            Text("Session adapter: \(kind == .cursor ? "ACP" : "app-server")")
                .font(.caption)
                .foregroundStyle(TraceColor.textSecondary)

            Toggle("Hygienic setup", isOn: skills.hygienicSetup)
            Toggle("Session-end cleanup", isOn: skills.sessionEnd)
            Toggle("Memory writer", isOn: skills.memoryWriter)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .traceCard(selected: draft.wrappedValue.preferredAgent == kind)
    }

    private func statusPill(_ status: AgentAuthStatus) -> some View {
        let (text, color): (String, Color) = {
            switch status {
            case .ready: return ("App session ready", TraceColor.safe)
            case .unknown: return ("Sign-in unknown — use vendor login", TraceColor.review)
            case .unsupported: return ("CLI not found", TraceColor.critical)
            case .termsUnmet: return ("Terms unmet", TraceColor.critical)
            }
        }()
        return Text(text)
            .font(.caption.weight(.medium))
            .foregroundStyle(color)
    }

    private var stepProjects: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Projects & scope")
                .font(.system(size: 20, weight: .semibold))
                .foregroundStyle(TraceColor.textPrimary)

            Text("Choose the projects you want to connect. Trace configures each selected project for the agents you chose and keeps its records with that project.")
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textSecondary)
                .fixedSize(horizontal: false, vertical: true)

            HStack(spacing: TraceSpace.sm) {
                Button {
                    Task { draft.wrappedValue.suggestedPaths = await AgentProbe.suggestProjectRoots() }
                } label: {
                    Label("Suggest directories", systemImage: "sparkle.magnifyingglass")
                }
                .buttonStyle(.bordered)

                Button {
                    pickFolder()
                } label: {
                    Label("Add folder…", systemImage: "folder.badge.plus")
                }
                .buttonStyle(.bordered)
            }

            if !draft.wrappedValue.suggestedPaths.isEmpty {
                Text("Suggestions")
                    .font(.system(size: 15, weight: .semibold))
                ForEach(draft.wrappedValue.suggestedPaths, id: \.self) { path in
                    Toggle(isOn: Binding(
                        get: { draft.wrappedValue.projectPaths.contains(path) },
                        set: { on in
                            if on { draft.wrappedValue.projectPaths.append(path) }
                            else { draft.wrappedValue.projectPaths.removeAll { $0 == path } }
                        }
                    )) {
                        VStack(alignment: .leading) {
                            Text(URL(fileURLWithPath: path).lastPathComponent).fontWeight(.medium)
                            Text(path).font(.caption.monospaced()).foregroundStyle(TraceColor.textSecondary)
                        }
                    }
                    .traceCard()
                }
            }

            if !draft.wrappedValue.projectPaths.isEmpty {
                HStack {
                    Text("Selected roots")
                        .font(.system(size: 15, weight: .semibold))
                    Spacer()
                    if draft.wrappedValue.projectPaths.count == 1, let path = draft.wrappedValue.projectPaths.first {
                        Button {
                            let prompt = "Set up Trace for this project at \(path). Use the Trace MCP tool `trace_setup_project` for the current coding agent. If Trace MCP is unavailable, stop and direct me to Trace.app Setup; do not use tracectl or another memory store."
                            NSPasteboard.general.clearContents()
                            NSPasteboard.general.setString(prompt, forType: .string)
                            copiedProjectPrompt = true
                        } label: {
                            Label(copiedProjectPrompt ? "Copied" : "Copy agent prompt",
                                  systemImage: copiedProjectPrompt ? "checkmark" : "doc.on.doc")
                        }
                        .buttonStyle(.bordered)
                    }
                }
                ForEach(draft.wrappedValue.projectPaths, id: \.self) { path in
                    HStack {
                        Image(systemName: "folder")
                        Text(path).font(.caption.monospaced())
                        Spacer()
                        Toggle("Opt out of Trace", isOn: Binding(
                            get: { draft.wrappedValue.optedOutProjects.contains(path) },
                            set: { on in
                                if on { draft.wrappedValue.optedOutProjects.append(path) }
                                else { draft.wrappedValue.optedOutProjects.removeAll { $0 == path } }
                            }
                        ))
                        .toggleStyle(.checkbox)
                        Button(role: .destructive) {
                            draft.wrappedValue.projectPaths.removeAll { $0 == path }
                        } label: { Image(systemName: "xmark.circle") }
                        .buttonStyle(.plain)
                    }
                    .traceCard()
                }
            }

        }
    }

    private var stepGuardrails: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Guardrails")
                .font(.system(size: 20, weight: .semibold))
                .foregroundStyle(TraceColor.textPrimary)

            VStack(alignment: .leading, spacing: 8) {
                Text("Never-touch folders")
                    .font(.system(size: 13, weight: .semibold))
                    .foregroundStyle(TraceColor.textPrimary)
                TextEditor(text: Binding(
                    get: { draft.wrappedValue.neverTouch.joined(separator: "\n") },
                    set: { draft.wrappedValue.neverTouch = $0.split(separator: "\n").map(String.init).filter { !$0.isEmpty } }
                ))
                .font(.system(.body, design: .monospaced))
                .scrollContentBackground(.hidden)
                .scrollIndicators(.never)
                .padding(8)
                .background(TraceColor.elevated, in: RoundedRectangle(cornerRadius: 6))
                .frame(minHeight: 100)
            }
            .traceCard()

            DisclosureGroup("Advanced") {
                Text("Full Disk Access is requested only for a specific blocked surface — never as a mandatory gate. Trace's app does not enact cleanup. Record only reports complete retirement decisions for review without acting; Clean up still requires your explicit yes before removal, after the agent explains its evidence and safety checks.")
                    .font(.caption)
                    .foregroundStyle(TraceColor.textSecondary)
                    .padding(.top, 8)
            }
        }
    }

    private var stepSave: some View {
        VStack(alignment: .leading, spacing: 16) {
            Text("Save & Start")
                .font(.system(size: 20, weight: .semibold))
                .foregroundStyle(TraceColor.textPrimary)

            VStack(alignment: .leading, spacing: 8) {
                ForEach(draft.wrappedValue.enabledAgents.sorted { $0.rawValue < $1.rawValue }) { kind in
                    let skills = draft.wrappedValue.skillsByAgent[kind] ?? AgentSkillsOptIn()
                    summaryRow("Skills · \(kind.title)", skills.summaryLabel)
                }
                summaryRow("Agent", draft.wrappedValue.preferredAgent.title)
                summaryRow("Roots", draft.wrappedValue.projectPaths.isEmpty ? "None yet" : draft.wrappedValue.projectPaths.joined(separator: "\n"))
                summaryRow("Opt-outs", draft.wrappedValue.optedOutProjects.isEmpty ? "None" : draft.wrappedValue.optedOutProjects.joined(separator: "\n"))
                summaryRow("Provider boundary", "Invoking Cursor/Codex may send minimized scope to that provider. Local memory stays on this Mac.")
            }
            .traceCard()

            if !draft.wrappedValue.lastMessage.isEmpty {
                Text(draft.wrappedValue.lastMessage)
                    .font(.caption.monospaced())
                    .foregroundStyle(TraceColor.textSecondary)
            }
        }
    }

    private func summaryRow(_ title: String, _ value: String) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(title).font(.caption).foregroundStyle(TraceColor.textSecondary)
            Text(value).font(.system(size: 13, design: .monospaced)).foregroundStyle(TraceColor.textPrimary)
        }
    }

    private var navButtons: some View {
        HStack {
            if draft.wrappedValue.step > 0 {
                Button("Back") {
                    withAnimation(.easeInOut(duration: 0.18)) {
                        draft.wrappedValue.step -= 1
                    }
                }
                .buttonStyle(.bordered)
            }
            Spacer()
            if draft.wrappedValue.step < 3 {
                Button {
                    withAnimation(.easeInOut(duration: 0.18)) {
                        draft.wrappedValue.step += 1
                    }
                } label: {
                    HStack(spacing: 6) {
                        Text("Continue")
                        Image(systemName: "arrow.right")
                            .font(.system(size: 11, weight: .semibold))
                    }
                }
                .buttonStyle(.borderedProminent)
                .tint(TraceColor.brand)
                .keyboardShortcut(.defaultAction)
            } else {
                Button {
                    Task { await model.finishSetup() }
                } label: {
                    HStack(spacing: 6) {
                        TraceBeaconGlyph(size: 13)
                        Text(model.isFinishingSetup ? "Saving…" : "Save & Start")
                    }
                }
                .buttonStyle(.borderedProminent)
                .tint(TraceColor.brand)
                .keyboardShortcut(.defaultAction)
                .disabled(model.isFinishingSetup)
            }
        }
    }

    private func redetect() async {
        detecting = true
        defer { detecting = false }
        let result = await AgentProbe.probeAll()
        draft.wrappedValue.applyProbe(cursor: result.cursor, codex: result.codex)
        if draft.wrappedValue.suggestedPaths.isEmpty {
            draft.wrappedValue.suggestedPaths = await AgentProbe.suggestProjectRoots()
        }
    }

    private func pickFolder() {
        let panel = NSOpenPanel()
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = true
        panel.begin { response in
            guard response == .OK else { return }
            for url in panel.urls {
                if !draft.wrappedValue.projectPaths.contains(url.path) {
                    draft.wrappedValue.projectPaths.append(url.path)
                }
            }
        }
    }
}
