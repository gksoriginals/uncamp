import SwiftUI

/// Modal window overlay that presents a checklist of coding agents for a candidate project.
/// Ensures Trace is only wired for the coding agents the user explicitly chooses.
struct ConfigureProjectModal: View {
    let project: DiscoveredProject
    @ObservedObject var model: AppModel

    @State private var selectedAgents: Set<AgentKind>
    @State private var isSubmitting = false

    init(project: DiscoveredProject, model: AppModel) {
        self.project = project
        self.model = model
        let initialAgents = project.detectedAgents.isEmpty ? [AgentKind(rawValue: model.store.settings.preferredAgent) ?? .cursor] : project.detectedAgents
        _selectedAgents = State(initialValue: Set(initialAgents))
    }

    var body: some View {
        ZStack {
            Color.black.opacity(0.52)
                .ignoresSafeArea()
                .onTapGesture {
                    withAnimation(.spring(response: 0.28, dampingFraction: 0.85)) {
                        model.configuringProject = nil
                    }
                }

            VStack(spacing: 0) {
                // Window title bar
                titleBar

                Divider().overlay(TraceColor.line.opacity(0.25))

                ScrollView {
                    VStack(alignment: .leading, spacing: 20) {
                        agentChecklistSection
                    }
                    .padding(20)
                }
                .scrollIndicators(.never)

                Divider().overlay(TraceColor.line.opacity(0.25))

                // Bottom actions bar
                bottomActionBar
            }
            .frame(width: 520, height: 440)
            .background(TraceColor.surface)
            .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
            .overlay(
                RoundedRectangle(cornerRadius: 12, style: .continuous)
                    .stroke(TraceColor.brandFlowStart.opacity(0.4), lineWidth: 1.2)
            )
            .shadow(color: Color.black.opacity(0.55), radius: 24, y: 12)
            .transition(.scale(scale: 0.95).combined(with: .opacity))
        }
        .zIndex(110)
    }

    private var titleBar: some View {
        HStack(alignment: .top) {
            VStack(alignment: .leading, spacing: 3) {
                Text("Configure Trace for \(project.displayName)")
                    .font(TraceType.section)
                    .foregroundStyle(TraceColor.textPrimary)
                Text(project.path)
                    .font(.system(size: 11, design: .monospaced))
                    .foregroundStyle(TraceColor.textSecondary)
                    .lineLimit(1)
                    .truncationMode(.middle)
            }
            Spacer()
            Button {
                withAnimation(.spring(response: 0.28, dampingFraction: 0.85)) {
                    model.configuringProject = nil
                }
            } label: {
                Image(systemName: "xmark")
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundStyle(TraceColor.textSecondary)
                    .frame(width: 24, height: 24)
            }
            .buttonStyle(.plain)
            .keyboardShortcut(.cancelAction)
        }
        .padding(.horizontal, 20)
        .padding(.top, 16)
        .padding(.bottom, 12)
    }

    private var agentChecklistSection: some View {
        VStack(alignment: .leading, spacing: 10) {
            Text("Coding agents for this project")
                .font(TraceType.bodyMedium)
                .foregroundStyle(TraceColor.textPrimary)
            Text("Trace will only install rules, skills, and hooks for the coding agents you check below. Trace keeps your Mac at its idle baseline while agents work. Disk cleanup still waits for approval. Session-owned workloads stop when the session ends. Switch a project to Record only anytime from its Home card.")
                .font(TraceType.caption)
                .foregroundStyle(TraceColor.textSecondary)

            VStack(spacing: 7) {
                ForEach(AgentKind.allCases) { agent in
                    AgentChecklistRow(
                        agent: agent,
                        isSelected: selectedAgents.contains(agent),
                        isDetected: project.detectedAgents.contains(agent),
                        onToggle: {
                            if selectedAgents.contains(agent) {
                                selectedAgents.remove(agent)
                            } else {
                                selectedAgents.insert(agent)
                            }
                        }
                    )
                }
            }
        }
    }

    private var bottomActionBar: some View {
        HStack {
            if selectedAgents.isEmpty {
                Text("Select at least one coding agent to enable Trace")
                    .font(TraceType.caption)
                    .foregroundStyle(TraceColor.critical)
            }
            Spacer()
            Button("Cancel") {
                withAnimation(.spring(response: 0.28, dampingFraction: 0.85)) {
                    model.configuringProject = nil
                }
            }
            .buttonStyle(.plain)
            .foregroundStyle(TraceColor.textSecondary)
            .padding(.trailing, 10)

            Button(action: handleConfigure) {
                HStack(spacing: 6) {
                    if isSubmitting {
                        ProgressView().controlSize(.small)
                        Text("Configuring…")
                    } else {
                        TraceInitializeGlyph(size: 13, color: TraceColor.onBrand)
                        Text("Configure Trace")
                    }
                }
            }
            .buttonStyle(.traceGlowing)
            .disabled(selectedAgents.isEmpty || isSubmitting)
        }
        .padding(.horizontal, 20)
        .padding(.vertical, 14)
        .background(TraceColor.surface)
    }

    private func handleConfigure() {
        isSubmitting = true
        let chosenAgents = Array(selectedAgents)
        Task { @MainActor in
            await model.configureDiscoveredProject(
                project,
                agents: chosenAgents
            )
            isSubmitting = false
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
                    .font(.system(size: 14, weight: .medium))
                    .foregroundStyle(isSelected ? TraceColor.brand : TraceColor.textSecondary)

                CodingAgentLogoView(agent: agent, size: 20)

                VStack(alignment: .leading, spacing: 1) {
                    HStack(spacing: 6) {
                        Text(agent.title)
                            .font(TraceType.bodyMedium)
                            .foregroundStyle(TraceColor.textPrimary)
                        if isDetected {
                            Text("Detected in project")
                                .font(.system(size: 9, weight: .semibold))
                                .padding(.horizontal, 6)
                                .padding(.vertical, 1.5)
                                .background(TraceColor.brand.opacity(0.18), in: Capsule())
                                .foregroundStyle(TraceColor.brand)
                        }
                    }
                    Text(agent.subtitle)
                        .font(TraceType.caption)
                        .foregroundStyle(TraceColor.textSecondary)
                }

                Spacer()
            }
            .padding(.horizontal, 12)
            .padding(.vertical, 8)
            .background(rowBg)
            .overlay(rowStroke)
        }
        .buttonStyle(.plain)
    }

    private var rowBg: some View {
        let color = isSelected ? TraceColor.brand.opacity(0.08) : TraceColor.elevated.opacity(0.5)
        return RoundedRectangle(cornerRadius: 8, style: .continuous).fill(color)
    }

    private var rowStroke: some View {
        let strokeColor = isSelected ? TraceColor.brand.opacity(0.40) : TraceColor.line.opacity(0.15)
        return RoundedRectangle(cornerRadius: 8, style: .continuous).stroke(strokeColor, lineWidth: 1)
    }
}
