import SwiftUI

/// Native sheet for choosing which installed coding agents Trace configures for a project.
struct ConfigureProjectModal: View {
    let project: DiscoveredProject
    @ObservedObject var model: AppModel
    @Environment(\.dismiss) private var dismiss
    @State private var selectedAgents: Set<AgentKind>
    @State private var isSubmitting = false
    @State private var errorMessage: String?

    init(project: DiscoveredProject, model: AppModel) {
        self.project = project
        self.model = model
        let initialAgents = project.detectedAgents.isEmpty
            ? [AgentKind(rawValue: model.store.settings.preferredAgent) ?? .cursor]
            : project.detectedAgents
        _selectedAgents = State(initialValue: Set(initialAgents))
    }

    var body: some View {
        VStack(spacing: 0) {
            ScrollView {
                VStack(alignment: .leading, spacing: 18) {
                    VStack(alignment: .leading, spacing: 5) {
                        Text("Configure Trace for \(project.displayName)")
                            .font(TraceType.screen)
                        Text(project.path)
                            .font(TraceType.path)
                            .foregroundStyle(TraceColor.textSecondary)
                            .textSelection(.enabled)
                            .lineLimit(2)
                            .truncationMode(.middle)
                    }

                    Text("Coding agents for this project")
                        .font(TraceType.bodyMedium)

                    Text("Trace installs rules, skills, and hooks only for the agents you select. At session end, eligible session-owned processes stop unless you ask to keep them. Record only previews complete, explicitly requested pre-existing changes without acting. Trace reviews resources created or changed by the task; baseline resources require your exact direction. Clean up still asks for your explicit yes before removing anything; research explains the exact action and its risks.")
                        .font(TraceType.body)
                        .foregroundStyle(TraceColor.textSecondary)
                        .fixedSize(horizontal: false, vertical: true)

                    if let errorMessage {
                        Label(errorMessage, systemImage: "exclamationmark.triangle")
                            .font(TraceType.body)
                            .foregroundStyle(TraceColor.critical)
                            .fixedSize(horizontal: false, vertical: true)
                    }

                    VStack(spacing: 0) {
                        ForEach(AgentKind.allCases) { agent in
                            AgentChecklistRow(
                                agent: agent,
                                isSelected: selectedAgents.contains(agent),
                                isDetected: project.detectedAgents.contains(agent)
                            ) {
                                if selectedAgents.contains(agent) {
                                    selectedAgents.remove(agent)
                                } else {
                                    selectedAgents.insert(agent)
                                }
                            }
                            if agent.id != AgentKind.allCases.last?.id {
                                Divider().padding(.leading, 42)
                            }
                        }
                    }
                    .background(TraceColor.surface, in: RoundedRectangle(cornerRadius: 0))
                    .overlay(RoundedRectangle(cornerRadius: 0).stroke(TraceColor.line, lineWidth: 1))
                }
                .padding(20)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .scrollIndicators(.automatic)

            Divider()

            HStack(spacing: 12) {
                if selectedAgents.isEmpty {
                    Label("Select at least one agent", systemImage: "exclamationmark.circle")
                        .font(TraceType.caption)
                        .foregroundStyle(TraceColor.review)
                }
                Spacer()
                Button("Cancel") { dismiss() }
                    .keyboardShortcut(.cancelAction)
                    .disabled(isSubmitting)
                Button {
                    configure()
                } label: {
                    Label(isSubmitting ? "Configuring…" : "Configure Trace", systemImage: "checkmark")
                        .foregroundStyle(TraceColor.primaryButtonFg)
                }
                .buttonStyle(.borderedProminent)
                .tint(TraceColor.primaryButtonBg)
                .keyboardShortcut(.defaultAction)
                .disabled(selectedAgents.isEmpty || isSubmitting)
            }
            .padding(16)
        }
        .frame(minWidth: 520, idealWidth: 580, minHeight: 420, idealHeight: 480)
        .background(TraceColor.canvas)
        .interactiveDismissDisabled(isSubmitting)
    }

    private func configure() {
        guard !selectedAgents.isEmpty, !isSubmitting else { return }
        isSubmitting = true
        errorMessage = nil
        Task { @MainActor in
            let succeeded = await model.configureDiscoveredProject(project, agents: Array(selectedAgents))
            isSubmitting = false
            if succeeded {
                dismiss()
            } else {
                errorMessage = model.store.loadError ?? "Trace could not configure this project. Try again."
            }
        }
    }
}

private struct AgentChecklistRow: View {
    let agent: AgentKind
    let isSelected: Bool
    let isDetected: Bool
    let onToggle: () -> Void

    var body: some View {
        Button(action: onToggle) {
            HStack(spacing: 12) {
                Image(systemName: isSelected ? "checkmark.square.fill" : "square")
                    .font(.system(size: 15, weight: .regular))
                    .foregroundStyle(isSelected ? TraceColor.brand : TraceColor.textSecondary)
                    .accessibilityHidden(true)
                CodingAgentLogoView(agent: agent, size: 20)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 2) {
                    Text(agent.title)
                        .font(TraceType.bodyMedium)
                        .foregroundStyle(TraceColor.textPrimary)
                    if isDetected {
                        Text("Detected in project")
                            .font(TraceType.caption)
                            .foregroundStyle(TraceColor.textSecondary)
                    }
                }
                Spacer()
            }
            .contentShape(Rectangle())
            .padding(.horizontal, 12)
            .padding(.vertical, 10)
        }
        .buttonStyle(.plain)
        .accessibilityLabel(agent.title)
        .accessibilityValue(isSelected ? "Selected" : "Not selected")
        .accessibilityHint(isDetected ? "Detected in this project" : "Toggle project configuration")
    }
}
